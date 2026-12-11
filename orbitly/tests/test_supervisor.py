import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.supervisor import (
    SupervisorMqttError,
    fetch_supervisor_mqtt,
    manual_mqtt,
    parse_supervisor_mqtt,
    resolve_mqtt,
)


SUPERVISOR_OK = {
    "result": "ok",
    "data": {
        "host": "core-mosquitto",
        "port": 1883,
        "ssl": False,
        "protocol": "3.1.1",
        "username": "addons",
        "password": "generated-secret",
        "addon": "core_mosquitto",
    },
}


class Response:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class SupervisorTests(unittest.TestCase):
    def test_parse_success(self) -> None:
        config = parse_supervisor_mqtt(SUPERVISOR_OK)
        self.assertEqual(config.host, "core-mosquitto")
        self.assertEqual(config.port, 1883)
        self.assertEqual(config.username, "addons")
        self.assertEqual(config.password, "generated-secret")
        self.assertFalse(config.ssl)
        self.assertEqual(config.source, "supervisor")

    def test_parse_ssl_and_errors(self) -> None:
        payload = json.loads(json.dumps(SUPERVISOR_OK))
        payload["data"]["ssl"] = True
        self.assertTrue(parse_supervisor_mqtt(payload).ssl)
        with self.assertRaises(SupervisorMqttError):
            parse_supervisor_mqtt({"result": "error", "message": "mqtt addon is not available"})
        with self.assertRaises(SupervisorMqttError):
            parse_supervisor_mqtt({"result": "ok", "data": {"host": "broker"}})
        with self.assertRaises(SupervisorMqttError):
            parse_supervisor_mqtt([])

    def test_fetch_sends_the_supervisor_token(self) -> None:
        seen = {}

        def urlopen(request: object, timeout: float) -> Response:
            del timeout
            seen["header"] = request.get_header("Authorization")  # type: ignore[attr-defined]
            seen["url"] = request.full_url  # type: ignore[attr-defined]
            return Response(json.dumps(SUPERVISOR_OK).encode("utf-8"))

        config = fetch_supervisor_mqtt("supervisor-token", urlopen=urlopen)
        self.assertEqual(seen["header"], "Bearer supervisor-token")
        self.assertEqual(seen["url"], "http://supervisor/services/mqtt")
        self.assertEqual(config.username, "addons")

    def test_fetch_http_and_token_errors(self) -> None:
        with self.assertRaises(SupervisorMqttError):
            fetch_supervisor_mqtt(None)

        def explode(request: object, timeout: float) -> Response:
            del request, timeout
            raise urllib.error.HTTPError(
                "http://supervisor/services/mqtt",
                401,
                "unauthorized",
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(b""),
            )

        with self.assertRaises(SupervisorMqttError):
            fetch_supervisor_mqtt("token", urlopen=explode)

        def bad_json(request: object, timeout: float) -> Response:
            del request, timeout
            return Response(b"not-json")

        with self.assertRaises(SupervisorMqttError):
            fetch_supervisor_mqtt("token", urlopen=bad_json)

    def test_manual_override_wins_and_skips_supervisor(self) -> None:
        called = {"count": 0}

        def fetch() -> object:
            called["count"] += 1
            raise SupervisorMqttError("should not be called")

        config = resolve_mqtt(
            {
                "mqtt_host": " mqtt.example ",
                "mqtt_port": 8883,
                "mqtt_username": "orbitly",
                "mqtt_password": "secret",
            },
            fetch,
        )
        self.assertIsNotNone(config)
        assert config is not None
        self.assertEqual(config.host, "mqtt.example")
        self.assertEqual(config.port, 8883)
        self.assertEqual(config.username, "orbitly")
        self.assertEqual(config.password, "secret")
        self.assertEqual(config.source, "manual")
        self.assertEqual(called["count"], 0)

    def test_blank_host_falls_back_and_degrades(self) -> None:
        config = resolve_mqtt({"mqtt_host": "  "}, lambda: parse_supervisor_mqtt(SUPERVISOR_OK))
        self.assertIsNotNone(config)
        assert config is not None
        self.assertEqual(config.source, "supervisor")

        def fail() -> object:
            raise SupervisorMqttError("mqtt addon is not available")

        self.assertIsNone(resolve_mqtt({}, fail))
        self.assertIsNone(resolve_mqtt({"mqtt_host": ""}, fail))

    def test_manual_without_password(self) -> None:
        config = manual_mqtt({"mqtt_host": "localhost", "mqtt_port": "1883", "mqtt_password": ""})
        self.assertIsNotNone(config)
        assert config is not None
        self.assertEqual(config.port, 1883)
        self.assertIsNone(config.password)
        self.assertIsNone(config.username)


if __name__ == "__main__":
    unittest.main()
