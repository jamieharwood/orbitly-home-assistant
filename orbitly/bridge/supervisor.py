"""Resolve MQTT settings from the Supervisor or from manual App options."""

import json
import urllib.error
import urllib.request

from bridge.const import SUPERVISOR_MQTT_URL
from bridge.models import MqttConfig


class SupervisorMqttError(RuntimeError):
    """The Supervisor did not return a usable Mosquitto configuration."""


def manual_mqtt(options: dict[str, object]) -> MqttConfig | None:
    """Return manual broker settings when a host override is set."""

    host = _text(options.get("mqtt_host"))
    if host is None:
        return None
    port_value = options.get("mqtt_port")
    port = 1883 if port_value in (None, "") else int(port_value)  # type: ignore[arg-type]
    if port < 1 or port > 65535:
        raise SupervisorMqttError(f"MQTT port {port} is outside 1-65535")
    return MqttConfig(
        host=host,
        port=port,
        username=_text(options.get("mqtt_username")),
        password=_secret(options.get("mqtt_password")),
        ssl=False,
        source="manual",
    )


def parse_supervisor_mqtt(payload: object) -> MqttConfig:
    if not isinstance(payload, dict):
        raise SupervisorMqttError("supervisor response was not an object")
    if payload.get("result") != "ok":
        message = payload.get("message")
        detail = message if isinstance(message, str) and message else "mqtt service unavailable"
        raise SupervisorMqttError(detail)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise SupervisorMqttError("supervisor response did not include mqtt data")
    host = _text(data.get("host"))
    port = data.get("port")
    if host is None or isinstance(port, bool) or not isinstance(port, int):
        raise SupervisorMqttError("supervisor mqtt data is missing host or port")
    return MqttConfig(
        host=host,
        port=port,
        username=_text(data.get("username")),
        password=_secret(data.get("password")),
        ssl=bool(data.get("ssl")),
        source="supervisor",
    )


def fetch_supervisor_mqtt(
    token: str | None,
    url: str = SUPERVISOR_MQTT_URL,
    urlopen: object | None = None,
) -> MqttConfig:
    if not token:
        raise SupervisorMqttError("SUPERVISOR_TOKEN is not set")
    opener = urlopen or urllib.request.urlopen
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with opener(request, timeout=10) as response:  # type: ignore[operator]
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise SupervisorMqttError(f"supervisor mqtt lookup returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise SupervisorMqttError(f"supervisor mqtt lookup failed: {exc.reason}") from exc
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise SupervisorMqttError("supervisor mqtt lookup returned invalid JSON") from exc
    return parse_supervisor_mqtt(payload)


def resolve_mqtt(
    options: dict[str, object],
    fetch_supervisor: object,
) -> MqttConfig | None:
    """Prefer an explicit host override, otherwise ask the Supervisor.

    ``fetch_supervisor`` is called only when no manual host is set. Any failure
    there returns None so the Orbitly dashboard can keep running without MQTT.
    """

    manual = manual_mqtt(options)
    if manual is not None:
        return manual
    try:
        config = fetch_supervisor()  # type: ignore[operator]
    except SupervisorMqttError:
        return None
    if not isinstance(config, MqttConfig):
        return None
    return config


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _secret(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    return value if value != "" else None
