"""App options: Orbitly's scheduler and the container environment."""

import json
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bridge.const import DEFAULT_REFRESH_MINUTES
from bridge.historic import LOCAL_MONGODB_DATABASE, LOCAL_MONGODB_URI


class OptionsError(ValueError):
    """An App option could not be applied."""


def load_options(path: str | Path) -> dict[str, object]:
    file_path = Path(path)
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(payload, dict):
        raise OptionsError("options file must contain an object")
    return payload


def refresh_minutes(options: dict[str, object]) -> int:
    value = options.get("refresh_interval_minutes", DEFAULT_REFRESH_MINUTES)
    if isinstance(value, bool) or value in (None, ""):
        return DEFAULT_REFRESH_MINUTES
    if isinstance(value, int):
        minutes = value
    elif isinstance(value, float) and value.is_integer():
        minutes = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        minutes = int(value.strip())
    else:
        raise OptionsError("refresh_interval_minutes must be a whole number of minutes")
    if minutes < 1 or minutes > 1440:
        raise OptionsError("refresh_interval_minutes must be between 1 and 1440")
    return minutes


def effective_refresh_minutes(options: dict[str, object]) -> int:
    """Minutes actually used for Orbitly's cron and the MQTT poll.

    Values under 60 minutes are kept. Longer values are rounded down to a whole
    number of hours because that is what Orbitly's scheduler can express, except
    24 hours which is a daily run at 00:00 UTC.
    """

    minutes = refresh_minutes(options)
    if minutes < 60:
        return minutes
    if minutes >= 1440:
        return 1440
    hours = minutes // 60
    return hours * 60


def refresh_to_cron(options: dict[str, object]) -> str:
    minutes = effective_refresh_minutes(options)
    if minutes >= 1440:
        return "0 0 0 * * *"
    if minutes < 60:
        return f"0 */{minutes} * * * *"
    hours = minutes // 60
    return f"0 0 */{hours} * * *"


def java_environment(options: dict[str, object], *, admin_key: str | None = None) -> dict[str, str]:
    cron = refresh_to_cron(options)
    environment = {
        "APP_CRON": cron,
        "CRON_SCHEDULE": cron,
        "TZ": _timezone(options.get("timezone")),
        "MCP_ENABLED": "false",
    }
    latitude = _coordinate(options.get("latitude"), -90.0, 90.0)
    longitude = _coordinate(options.get("longitude"), -180.0, 180.0)
    if latitude is not None:
        environment["LATITUDE"] = _format_coordinate(latitude)
        environment["APP_LATITUDE"] = environment["LATITUDE"]
    if longitude is not None:
        environment["LONGITUDE"] = _format_coordinate(longitude)
        environment["APP_LONGITUDE"] = environment["LONGITUDE"]
    environment["APP_HISTORY_ENABLED"] = "true"
    mongodb_uri = options.get("mongodb_uri")
    if isinstance(mongodb_uri, str) and mongodb_uri.strip():
        environment["SPRING_DATA_MONGODB_URI"] = mongodb_uri.strip()
    else:
        environment["SPRING_DATA_MONGODB_URI"] = LOCAL_MONGODB_URI
        environment["SPRING_DATA_MONGODB_DATABASE"] = LOCAL_MONGODB_DATABASE
    if admin_key:
        if not admin_key.isalnum() or len(admin_key) < 32:
            raise OptionsError("admin key must be a long token without punctuation")
        environment["ADMIN_API_KEY"] = admin_key
    return environment


def render_env_file(environment: dict[str, str]) -> str:
    lines = []
    for key in sorted(environment):
        if not key.replace("_", "").isalnum() or key[:1].isdigit():
            raise OptionsError(f"refusing environment key {key}")
        escaped = environment[key].replace("'", "'\"'\"'")
        lines.append(f"{key}='{escaped}'")
    return "\n".join(lines) + "\n"


def _timezone(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        return "UTC"
    name = value.strip()
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return "UTC"
    return name


def _coordinate(value: object, low: float, high: float) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    if number < low or number > high:
        return None
    return number


def _format_coordinate(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return format(value, "f").rstrip("0").rstrip(".")
