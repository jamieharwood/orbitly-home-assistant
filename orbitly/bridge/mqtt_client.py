"""Paho MQTT connection used by the Orbitly bridge."""

import time
from collections.abc import Iterator
from contextlib import contextmanager

import paho.mqtt.client as mqtt

from bridge.const import AVAILABILITY_TOPIC, DEVICE_IDENTIFIER, PAYLOAD_OFFLINE
from bridge.models import MqttConfig, MqttMessage


class MqttConnection:
    """A connected client that republishes discovery after every reconnect."""

    def __init__(self, client: mqtt.Client, userdata: dict[str, object]) -> None:
        self._client = client
        self._userdata = userdata

    def is_connected(self) -> bool:
        return bool(self._client.is_connected())

    def wait_until_connected(self, timeout: float = 15) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._userdata.get("error"):
                raise ConnectionError(f"MQTT broker rejected the connection ({self._userdata['error']})")
            if self.is_connected():
                return
            time.sleep(0.1)
        raise ConnectionError("timed out waiting for the MQTT broker")

    def take_discovery(self) -> bool:
        if self._userdata.get("needs_discovery"):
            self._userdata["needs_discovery"] = False
            return True
        return False

    def publish(self, message: MqttMessage) -> None:
        if self._userdata.get("error"):
            raise ConnectionError(f"MQTT connect rejected with code {self._userdata['error']}")
        info = self._client.publish(
            message.topic,
            message.payload,
            qos=message.qos,
            retain=message.retain,
        )
        info.wait_for_publish(timeout=15)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(f"MQTT publish failed with code {info.rc}")


@contextmanager
def connect(config: MqttConfig) -> Iterator[MqttConnection]:
    userdata: dict[str, object] = {"needs_discovery": False, "error": None}
    client = _create_client(userdata)
    if config.username:
        client.username_pw_set(config.username, config.password)
    if config.ssl:
        client.tls_set()
    client.will_set(AVAILABILITY_TOPIC, PAYLOAD_OFFLINE, qos=1, retain=True)
    client.reconnect_delay_set(min_delay=2, max_delay=60)
    client.on_connect = _on_connect
    client.connect(config.host, config.port, keepalive=60)
    client.loop_start()
    connection = MqttConnection(client, userdata)
    try:
        yield connection
    finally:
        client.loop_stop()
        client.disconnect()


def _create_client(userdata: dict[str, object]) -> mqtt.Client:
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            client_id=DEVICE_IDENTIFIER,
            protocol=mqtt.MQTTv311,
            userdata=userdata,
        )
    return mqtt.Client(client_id=DEVICE_IDENTIFIER, protocol=mqtt.MQTTv311, userdata=userdata)


def _on_connect(client: mqtt.Client, userdata: dict[str, object], flags: dict[str, object], rc: int) -> None:
    del client, flags
    if rc == 0:
        userdata["error"] = None
        userdata["needs_discovery"] = True
        return
    userdata["error"] = rc
    userdata["needs_discovery"] = False
