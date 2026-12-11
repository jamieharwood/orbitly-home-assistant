"""Load five years of Orbitly history once, inside this Home Assistant App.

The upstream server stores history only after ``POST /api/history/populate``,
and that route is refused until an admin key exists. This module creates a
key on the device, calls the App's own server on ``127.0.0.1:8080``, and
records completion under ``/data`` so a later restart does not load the same
years again. It never calls the public Orbitly server.
"""

import hashlib
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from bridge.const import ORBITLY_BASE_URL

HISTORIC_YEARS = 5
# Orbitly's daily schedule treats ten years as 3,650 points, so one year is 365 days.
HISTORIC_DAYS = HISTORIC_YEARS * 365
LOCAL_MONGODB_URI = "mongodb://127.0.0.1:27017/orbitly"
LOCAL_MONGODB_DATABASE = "orbitly"
ADMIN_KEY_FILENAME = "orbitly-admin.key"
MARKER_FILENAME = "orbitly-historic-backfill.json"
_HISTORY_METRIC = "moonIlluminationPercent"
_ADMIN_KEY = re.compile(r"^[0-9a-f]{64}$")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})

Transport = Callable[[str, str, dict[str, str]], tuple[int, bytes]]
Log = Callable[[str], None]
Clock = Callable[[], float]
Sleeper = Callable[[float], None]


class TransportError(RuntimeError):
    """The local Orbitly server could not be reached."""


class HistoricError(RuntimeError):
    """Historic backfill was refused before any request was sent."""


def admin_key_fingerprint(key: str) -> str:
    """First 8 hex digits of SHA-256, matching Orbitly's admin-key log line."""

    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return digest[:8]


def ensure_admin_key(path: Path) -> str:
    """Return the device-local admin key, creating it mode 0600 when needed."""

    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        existing = path.read_text(encoding="utf-8").strip()
        if _ADMIN_KEY.fullmatch(existing):
            os.chmod(path, 0o600)
            return existing
    key = secrets.token_hex(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    descriptor = os.open(path, flags, 0o600)
    try:
        os.write(descriptor, (key + "\n").encode("utf-8"))
    finally:
        os.close(descriptor)
    os.chmod(path, 0o600)
    return key


def history_target(mongodb_uri: str) -> str:
    """Stable id for the database a completed backfill belongs to.

    The local database is ``local``. Any other URI is stored as a SHA-256
    digest so a password in the URI is not written into ``/data``.
    """

    if mongodb_uri == LOCAL_MONGODB_URI:
        return "local"
    return hashlib.sha256(mongodb_uri.encode("utf-8")).hexdigest()


def marker_satisfies(marker: object, *, days: int, target: str) -> bool:
    """True when ``/data`` already records a finished load for this database."""

    if not isinstance(marker, dict):
        return False
    if marker.get("status") != "complete":
        return False
    if marker.get("target") != target:
        return False
    recorded = marker.get("days", 0)
    if isinstance(recorded, bool) or not isinstance(recorded, int):
        return False
    return recorded >= days


def urllib_transport(method: str, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    """Perform one HTTP call to the local Orbitly server."""

    payload = b"" if method.upper() == "POST" else None
    request = urllib.request.Request(url, data=payload, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status = getattr(response, "status", 200)
            return int(status), response.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read()
    except urllib.error.URLError as exc:
        raise TransportError(str(exc.reason)) from exc


def run_historic_backfill(
    *,
    base_url: str,
    admin_key: str,
    marker_path: Path,
    mongodb_uri: str,
    days: int = HISTORIC_DAYS,
    transport: Transport = urllib_transport,
    monotonic: Clock = time.monotonic,
    sleep: Sleeper = time.sleep,
    log: Log = lambda message: print(message, flush=True),
    ready_timeout: float = 180,
    run_timeout: float = 3 * 60 * 60,
    poll_seconds: float = 15,
) -> int:
    """Load history once the local server is up. Return 0 on success or skip."""

    target = history_target(mongodb_uri)
    if marker_satisfies(_read_marker(marker_path), days=days, target=target):
        log(
            "orbitly: historic data already recorded in "
            f"{marker_path.parent} ({days} day(s)); skipping backfill"
        )
        return 0
    try:
        base_url = _require_loopback(base_url)
    except HistoricError as exc:
        log(f"orbitly: historic backfill failed: {exc}")
        return 1
    if not admin_key:
        log("orbitly: historic backfill failed: no local admin key is set")
        return 1

    log(f"orbitly: waiting for Orbitly at {base_url} before historic backfill")
    ready_deadline = monotonic() + ready_timeout
    ready = False
    while monotonic() <= ready_deadline:
        try:
            status, body = transport("GET", f"{base_url}/api/health", {"Accept": "application/json"})
        except TransportError as exc:
            log(f"orbitly: Orbitly is not ready yet ({exc})")
            sleep(poll_seconds)
            continue
        if _history_enabled(status, body):
            ready = True
            break
        log(f"orbitly: Orbitly is not ready yet (HTTP {status})")
        sleep(poll_seconds)
    if not ready:
        log(f"orbitly: historic backfill failed: Orbitly at {base_url} was not ready")
        return 1

    log(f"orbitly: Orbitly is ready; loading {days} day(s) of historic data")
    count = _history_count(transport, base_url, days)
    if count is not None and count >= days:
        _write_marker(marker_path, days=days, target=target)
        log(
            f"orbitly: historic data already stored ({count} day(s)); "
            f"recording that in {marker_path.parent} and skipping backfill"
        )
        return 0

    populate_url = f"{base_url}/api/history/populate?days={days}"
    headers = {"Accept": "application/json", "Authorization": f"Bearer {admin_key}"}
    try:
        status, _body = transport("POST", populate_url, headers)
    except TransportError as exc:
        log(f"orbitly: historic backfill failed: {exc}")
        return 1
    if status not in (202, 429):
        log(f"orbitly: historic backfill failed: populate returned HTTP {status}")
        return 1
    log(f"orbitly: historic backfill started (HTTP {status}, {days} day(s))")

    work_deadline = monotonic() + run_timeout
    last_count = -1
    last_log = monotonic() - 60
    while monotonic() <= work_deadline:
        count = _history_count(transport, base_url, days)
        if count is not None and count >= days:
            _write_marker(marker_path, days=days, target=target)
            log(f"orbitly: historic backfill finished, {count} day(s) stored")
            return 0
        if count is not None and (count != last_count or monotonic() - last_log >= 60):
            log(f"orbitly: historic backfill progress, {count} of {days} day(s) stored")
            last_count = count
            last_log = monotonic()
        sleep(poll_seconds)
    log(f"orbitly: historic backfill failed: timed out before {days} day(s) were stored")
    return 1


def main() -> None:
    data = Path(os.environ.get("ORBITLY_DATA", "/data"))
    base_url = os.environ.get("ORBITLY_BASE_URL", ORBITLY_BASE_URL)
    admin_key = os.environ.get("ADMIN_API_KEY", "").strip()
    if not admin_key:
        key_path = data / ADMIN_KEY_FILENAME
        try:
            admin_key = key_path.read_text(encoding="utf-8").strip()
        except OSError:
            admin_key = ""
    mongodb_uri = os.environ.get("SPRING_DATA_MONGODB_URI", LOCAL_MONGODB_URI).strip()
    if not mongodb_uri:
        mongodb_uri = LOCAL_MONGODB_URI
    code = run_historic_backfill(
        base_url=base_url,
        admin_key=admin_key,
        marker_path=data / MARKER_FILENAME,
        mongodb_uri=mongodb_uri,
    )
    raise SystemExit(code)


def _require_loopback(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    host = parsed.hostname
    if (
        parsed.scheme != "http"
        or host not in _LOOPBACK_HOSTS
        or parsed.port != 8080
        or parsed.path not in ("", "/")
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise HistoricError(f"refusing historic backfill against {cleaned}")
    return cleaned


def _history_enabled(status: int, body: bytes) -> bool:
    if status != 200:
        return False
    payload = _decode_json(body)
    return isinstance(payload, dict) and payload.get("historyEnabled") is True


def _history_count(transport: Transport, base_url: str, days: int) -> int | None:
    url = f"{base_url}/api/history?metric={_HISTORY_METRIC}&limit={days}"
    try:
        status, body = transport("GET", url, {"Accept": "application/json"})
    except TransportError:
        return None
    if status != 200:
        return None
    payload = _decode_json(body)
    if not isinstance(payload, list):
        return None
    return len(payload)


def _decode_json(body: bytes) -> object:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None


def _read_marker(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def _write_marker(path: Path, *, days: int, target: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": "complete",
        "days": days,
        "years": HISTORIC_YEARS if days == HISTORIC_DAYS else days // 365,
        "target": target,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


if __name__ == "__main__":
    main()
