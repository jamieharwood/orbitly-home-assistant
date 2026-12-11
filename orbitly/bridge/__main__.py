"""Poll Orbitly and publish MQTT Discovery. Keep running even if MQTT is absent."""

import logging
import os
import time
from datetime import datetime, timezone

from bridge.const import OPTIONS_PATH, ORBITLY_BASE_URL, STATE_PATH
from bridge.httpapi import ApiError, fetch_json
from bridge.models import DedupState, SkyEvent, Snapshot
from bridge.mqtt_client import MqttConnection, connect
from bridge.options import effective_refresh_minutes, load_options
from bridge.parse import parse_sky_events, parse_snapshot
from bridge.runner import publish_cycle
from bridge.state_store import load_state, save_state
from bridge.supervisor import fetch_supervisor_mqtt, resolve_mqtt

logger = logging.getLogger("orbitly.bridge")
STARTUP_RETRY_SECONDS = 5
MQTT_RETRY_SECONDS = 30


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    options_path = os.environ.get("ORBITLY_OPTIONS", OPTIONS_PATH)
    state_path = os.environ.get("ORBITLY_STATE", STATE_PATH)
    base_url = os.environ.get("ORBITLY_BASE_URL", ORBITLY_BASE_URL).rstrip("/")
    options = load_options(options_path)
    interval = effective_refresh_minutes(options) * 60
    state = load_state(state_path)
    mqtt_warned = False
    while True:
        config = resolve_mqtt(options, _fetch_supervisor)
        if config is None:
            if mqtt_warned:
                logger.info("MQTT is still unavailable. Retrying in %ss.", MQTT_RETRY_SECONDS)
            else:
                logger.warning(
                    "MQTT is not available. The Orbitly dashboard still runs. "
                    "Install the Mosquitto app or set an MQTT host override. Retrying in %ss.",
                    MQTT_RETRY_SECONDS,
                )
                mqtt_warned = True
            time.sleep(MQTT_RETRY_SECONDS)
            options = load_options(options_path)
            interval = effective_refresh_minutes(options) * 60
            continue
        mqtt_warned = False
        logger.info("Using MQTT broker from %s at %s:%s", config.source, config.host, config.port)
        try:
            with connect(config) as client:
                _session(client, base_url, interval, state, state_path)
        except Exception as exc:
            logger.warning("MQTT session ended (%s). Retrying in %ss.", type(exc).__name__, MQTT_RETRY_SECONDS)
            time.sleep(MQTT_RETRY_SECONDS)


def _fetch_supervisor() -> object:
    return fetch_supervisor_mqtt(os.environ.get("SUPERVISOR_TOKEN"))


def _session(
    client: MqttConnection,
    base_url: str,
    interval: int,
    state: DedupState,
    state_path: str,
) -> None:
    client.wait_until_connected()
    waiting_for_first = True
    announced = False
    while client.is_connected():
        try:
            snapshot, events = _poll(base_url)
        except ApiError as exc:
            delay = STARTUP_RETRY_SECONDS if waiting_for_first else interval
            logger.info("Orbitly API is not ready yet (%s). Retrying in %ss.", exc, delay)
            time.sleep(delay)
            continue
        waiting_for_first = False
        include_discovery = client.take_discovery() or not announced
        publish_cycle(
            client.publish,
            snapshot,
            events,
            state,
            datetime.now(timezone.utc).date(),
            include_discovery=include_discovery,
        )
        announced = announced or include_discovery
        save_state(state_path, state)
        time.sleep(interval)
    raise ConnectionError("MQTT connection closed")


def _poll(base_url: str) -> tuple[Snapshot, list[SkyEvent]]:
    snapshot = parse_snapshot(fetch_json(f"{base_url}/api/data"))
    events = parse_sky_events(fetch_json(f"{base_url}/api/sky-events?count=40"))
    return snapshot, events


if __name__ == "__main__":
    main()
