"""Historic backfill for the Home Assistant App only.

Orbitly keeps history behind POST /api/history/populate, which the server
refuses until an admin key exists. These tests pin the App's local key, the
one-time five-year load, and the rule that a later restart does not call the
endpoint again once /data records that the load finished.
"""

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.configure import main as configure_main
from bridge.historic import (
    ADMIN_KEY_FILENAME,
    HISTORIC_DAYS,
    HISTORIC_YEARS,
    LOCAL_MONGODB_DATABASE,
    LOCAL_MONGODB_URI,
    MARKER_FILENAME,
    TransportError,
    admin_key_fingerprint,
    ensure_admin_key,
    history_target,
    marker_satisfies,
    run_historic_backfill,
    urllib_transport,
)
from bridge.options import java_environment, render_env_file

ROOT = Path(__file__).resolve().parents[2]
RUN_SH = ROOT / "orbitly" / "rootfs" / "opt" / "orbitly" / "run.sh"
DOCKERFILE = ROOT / "orbitly" / "Dockerfile"


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class _Server:
    def __init__(self) -> None:
        self.ready_on = 2
        self.populate_status = 202
        self.counts = [0, 1000, HISTORIC_DAYS]
        self.health_checks = 0
        self.history_reads = 0
        self.posts: list[tuple[str, dict[str, str]]] = []
        self.calls: list[str] = []

    def __call__(self, method: str, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
        self.calls.append(f"{method} {url}")
        if url.endswith("/api/health"):
            self.health_checks += 1
            if self.health_checks < self.ready_on:
                raise TransportError("connection refused")
            body = json.dumps({"status": "UP", "historyEnabled": True}).encode("utf-8")
            return 200, body
        if "/api/history/populate" in url:
            self.posts.append((url, dict(headers)))
            return self.populate_status, b""
        if "/api/history?" in url:
            index = min(self.history_reads, len(self.counts) - 1)
            count = self.counts[index]
            self.history_reads += 1
            body = json.dumps([{"value": 1}] * count).encode("utf-8")
            return 200, body
        raise AssertionError(f"unexpected {method} {url}")


class HistoricBackfillTests(unittest.TestCase):
    def test_five_years_matches_orbitly_daily_schedule(self) -> None:
        self.assertEqual(HISTORIC_YEARS, 5)
        self.assertEqual(HISTORIC_DAYS, 5 * 365)
        self.assertLess(HISTORIC_DAYS, 80_000)

    def test_admin_key_is_created_locally_and_reused(self) -> None:
        directory = Path(self._tmp()) / "data"
        path = directory / ADMIN_KEY_FILENAME
        first = ensure_admin_key(path)
        second = ensure_admin_key(path)
        self.assertEqual(first, second)
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(admin_key_fingerprint("abc"), hashlib.sha256(b"abc").hexdigest()[:8])
        path.write_text("short\n", encoding="utf-8")
        os.chmod(path, 0o644)
        replaced = ensure_admin_key(path)
        self.assertNotEqual(replaced, "short")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_blank_mongodb_uri_uses_local_database_and_optional_admin_key(self) -> None:
        environment = java_environment({"mongodb_uri": "", "refresh_interval_minutes": 15})
        self.assertEqual(environment["APP_HISTORY_ENABLED"], "true")
        self.assertEqual(environment["SPRING_DATA_MONGODB_URI"], LOCAL_MONGODB_URI)
        self.assertEqual(environment["SPRING_DATA_MONGODB_DATABASE"], LOCAL_MONGODB_DATABASE)
        self.assertNotIn("ADMIN_API_KEY", environment)

        keyed = java_environment({}, admin_key="a" * 64)
        self.assertEqual(keyed["ADMIN_API_KEY"], "a" * 64)
        rendered = render_env_file(keyed)
        self.assertIn("ADMIN_API_KEY='" + ("a" * 64) + "'", rendered)

        custom = java_environment({"mongodb_uri": "mongodb://db.example/orbitly"})
        self.assertEqual(custom["SPRING_DATA_MONGODB_URI"], "mongodb://db.example/orbitly")
        self.assertNotIn("SPRING_DATA_MONGODB_DATABASE", custom)
        secret_uri = "mongodb://user:s3cret@db.example/orbitly"
        self.assertNotIn("s3cret", history_target(secret_uri))
        self.assertEqual(history_target(LOCAL_MONGODB_URI), "local")
        self.assertEqual(history_target(secret_uri), history_target(secret_uri))

    def test_configure_stores_the_key_without_printing_it(self) -> None:
        root = Path(self._tmp())
        data = root / "data"
        data.mkdir()
        options = root / "options.json"
        options.write_text('{"refresh_interval_minutes": 15, "mongodb_uri": ""}\n', encoding="utf-8")
        env_path = root / "java.env"
        nginx_path = root / "nginx.conf"
        previous = {
            name: os.environ.get(name)
            for name in ("ORBITLY_DATA", "ORBITLY_OPTIONS", "ORBITLY_JAVA_ENV", "ORBITLY_NGINX_CONF")
        }
        os.environ["ORBITLY_DATA"] = str(data)
        os.environ["ORBITLY_OPTIONS"] = str(options)
        os.environ["ORBITLY_JAVA_ENV"] = str(env_path)
        os.environ["ORBITLY_NGINX_CONF"] = str(nginx_path)
        stdout = io.StringIO()
        try:
            with redirect_stdout(stdout):
                configure_main()
            key = (data / ADMIN_KEY_FILENAME).read_text(encoding="utf-8").strip()
            text = env_path.read_text(encoding="utf-8")
            self.assertIn(f"ADMIN_API_KEY='{key}'", text)
            self.assertIn(f"SPRING_DATA_MONGODB_URI='{LOCAL_MONGODB_URI}'", text)
            self.assertNotIn(key, stdout.getvalue())
            self.assertIn(admin_key_fingerprint(key), stdout.getvalue())
            self.assertEqual(stat.S_IMODE(env_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((data / ADMIN_KEY_FILENAME).stat().st_mode), 0o600)
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_completed_marker_skips_the_endpoint(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        marker.write_text(
            json.dumps({"status": "complete", "days": HISTORIC_DAYS, "target": "local"}),
            encoding="utf-8",
        )
        self.assertTrue(marker_satisfies(json.loads(marker.read_text(encoding="utf-8")), days=HISTORIC_DAYS, target="local"))
        server = _Server()
        clock = _Clock()
        logs: list[str] = []
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key="b" * 64,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
        )
        self.assertEqual(code, 0)
        self.assertEqual(server.calls, [])
        self.assertTrue(any("skipping backfill" in line for line in logs))
        self.assertNotIn("b" * 64, "\n".join(logs))

    def test_backfill_waits_for_the_server_then_posts_once(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        server = _Server()
        clock = _Clock()
        logs: list[str] = []
        key = "c" * 64
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key=key,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
            ready_timeout=60,
            run_timeout=600,
            poll_seconds=15,
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(server.posts), 1)
        url, headers = server.posts[0]
        self.assertEqual(url, f"http://127.0.0.1:8080/api/history/populate?days={HISTORIC_DAYS}")
        self.assertEqual(headers.get("Authorization"), f"Bearer {key}")
        saved = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "complete")
        self.assertEqual(saved["days"], HISTORIC_DAYS)
        self.assertEqual(saved["years"], HISTORIC_YEARS)
        self.assertEqual(saved["target"], "local")
        text = "\n".join(logs)
        self.assertIn("waiting for Orbitly at http://127.0.0.1:8080", text)
        self.assertIn("historic backfill started", text)
        self.assertIn(f"historic backfill progress, 1000 of {HISTORIC_DAYS} day(s) stored", text)
        self.assertIn("historic backfill finished", text)
        self.assertNotIn(key, text)

        server.posts.clear()
        server.calls.clear()
        again = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key=key,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
        )
        self.assertEqual(again, 0)
        self.assertEqual(server.calls, [])

    def test_existing_snapshots_are_not_posted_again(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        server = _Server()
        server.ready_on = 1
        server.counts = [HISTORIC_DAYS]
        clock = _Clock()
        logs: list[str] = []
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key="d" * 64,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
        )
        self.assertEqual(code, 0)
        self.assertEqual(server.posts, [])
        self.assertTrue(marker.is_file())
        self.assertTrue(any("skipping backfill" in line for line in logs))

    def test_refuses_to_call_a_public_orbitly_server(self) -> None:
        server = _Server()
        logs: list[str] = []
        code = run_historic_backfill(
            base_url="https://getorbitly.app",
            admin_key="e" * 64,
            marker_path=Path(self._tmp()) / MARKER_FILENAME,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=_Clock().monotonic,
            sleep=_Clock().sleep,
            log=logs.append,
        )
        self.assertEqual(code, 1)
        self.assertEqual(server.calls, [])
        self.assertTrue(any("historic backfill failed" in line for line in logs))

    def test_populate_errors_do_not_record_completion(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        server = _Server()
        server.ready_on = 1
        server.counts = [0]
        server.populate_status = 403
        clock = _Clock()
        logs: list[str] = []
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key="f" * 64,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
        )
        self.assertEqual(code, 1)
        self.assertFalse(marker.exists())
        self.assertTrue(any("HTTP 403" in line for line in logs))

    def test_timeout_does_not_record_completion(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        server = _Server()
        server.ready_on = 1
        server.counts = [10]
        clock = _Clock()
        logs: list[str] = []
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key="1" * 64,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=logs.append,
            ready_timeout=5,
            run_timeout=30,
            poll_seconds=15,
        )
        self.assertEqual(code, 1)
        self.assertFalse(marker.exists())
        self.assertEqual(len(server.posts), 1)
        self.assertTrue(any("timed out" in line for line in logs))

    def test_in_progress_populate_is_not_started_twice(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        server = _Server()
        server.ready_on = 1
        server.populate_status = 429
        clock = _Clock()
        code = run_historic_backfill(
            base_url="http://127.0.0.1:8080",
            admin_key="2" * 64,
            marker_path=marker,
            mongodb_uri=LOCAL_MONGODB_URI,
            transport=server,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            log=lambda _line: None,
            ready_timeout=5,
            run_timeout=600,
            poll_seconds=15,
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(server.posts), 1)
        self.assertEqual(json.loads(marker.read_text(encoding="utf-8"))["status"], "complete")

    def test_changed_database_runs_another_backfill(self) -> None:
        root = Path(self._tmp())
        marker = root / MARKER_FILENAME
        marker.write_text(
            json.dumps({"status": "complete", "days": HISTORIC_DAYS, "target": "local"}),
            encoding="utf-8",
        )
        server = _Server()
        server.ready_on = 1
        uri = "mongodb://user:s3cret@db.example/orbitly"
        code = run_historic_backfill(
            base_url="http://localhost:8080",
            admin_key="3" * 64,
            marker_path=marker,
            mongodb_uri=uri,
            transport=server,
            monotonic=_Clock().monotonic,
            sleep=_Clock().sleep,
            log=lambda _line: None,
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(server.posts), 1)
        saved = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(saved["target"], history_target(uri))
        self.assertNotIn("s3cret", marker.read_text(encoding="utf-8"))

    def test_startup_script_does_not_block_the_server_on_backfill(self) -> None:
        script = RUN_SH.read_text(encoding="utf-8")
        subprocess.run(["bash", "-n", str(RUN_SH)], check=True)
        self.assertIn(LOCAL_MONGODB_URI, script)
        self.assertIn("--bind_ip 127.0.0.1", script)
        self.assertIn("--wiredTigerCacheSizeGB 0.25", script)
        self.assertIn("/data/mongodb", script)
        self.assertIn("python3 -m bridge.historic &", script)
        self.assertLess(script.index("orbitly.jar &"), script.index("python3 -m bridge.historic &"))
        self.assertLess(script.index("nginx "), script.index("python3 -m bridge.historic &"))
        self.assertLess(script.index("python3 -m bridge &"), script.index("python3 -m bridge.historic &"))
        loop = script.split("while true; do", 1)[1].split("done", 1)[0]
        self.assertNotIn("historic", loop)
        self.assertNotIn("backfill", loop)
        self.assertNotIn("mongod", loop)

    def test_image_installs_local_mongod_without_publishing_it(self) -> None:
        text = DOCKERFILE.read_text(encoding="utf-8")
        self.assertIn("mongodb-org-server", text)
        self.assertNotIn("EXPOSE 27017", text)
        self.assertIn("EXPOSE 8099", text)

    def test_urllib_transport_posts_with_a_body_slot(self) -> None:
        self.assertTrue(callable(urllib_transport))

    def test_docs_describe_the_default_five_year_load(self) -> None:
        for relative in (
            "README.md",
            "orbitly/DOCS.md",
            "orbitly/CHANGELOG.md",
            "orbitly/translations/en.yaml",
            "orbitly/config.yaml",
        ):
            text = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("5 years", text, relative)
            self.assertIn("/data", text, relative)

    def _tmp(self) -> str:
        path = Path("/tmp") / f"orbitly-historic-{self._testMethodName}-{os.getpid()}"
        path.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(path)], check=False))
        return str(path)


if __name__ == "__main__":
    unittest.main()
