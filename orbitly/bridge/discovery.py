"""MQTT Discovery payloads and retained state for the Orbitly device."""

import json

from bridge.const import (
    AVAILABILITY_TOPIC,
    CONFIGURATION_URL,
    DEVICE_IDENTIFIER,
    DEVICE_NAME,
    ECLIPSE_KINDS,
    EVENT_FULL_MOON,
    EVENT_LUNAR,
    EVENT_METEOR,
    EVENT_SOLAR,
    EVENT_STORM,
    MANUFACTURER,
    METEOR_SHOWER,
    MODEL,
    PAYLOAD_OFFLINE,
    PAYLOAD_ONLINE,
    SKY_KINDS,
    VERSION,
)
from bridge.logic import is_eclipse_today, is_full_moon, is_geomagnetic_storm, is_meteor_peak_today, soonest
from bridge.models import FiredEvent, MqttMessage, SkyEvent, Snapshot

SENSOR = "sensor"
BINARY = "binary_sensor"
EVENT = "event"


def device_block() -> dict[str, object]:
    return {
        "identifiers": [DEVICE_IDENTIFIER],
        "name": DEVICE_NAME,
        "manufacturer": MANUFACTURER,
        "model": MODEL,
        "sw_version": VERSION,
        "configuration_url": CONFIGURATION_URL,
    }


def origin_block() -> dict[str, str]:
    return {
        "name": DEVICE_NAME,
        "sw_version": VERSION,
        "support_url": CONFIGURATION_URL,
    }


def availability_block() -> dict[str, str]:
    return {
        "availability_topic": AVAILABILITY_TOPIC,
        "payload_available": PAYLOAD_ONLINE,
        "payload_not_available": PAYLOAD_OFFLINE,
    }


def entity_id(domain: str, object_id: str) -> str:
    return f"{domain}.{object_id}"


def discovery_messages() -> list[MqttMessage]:
    messages = [_sensor_config(spec) for spec in SENSOR_SPECS]
    messages.extend(_binary_config(spec) for spec in BINARY_SPECS)
    messages.extend(_event_config(spec) for spec in EVENT_SPECS)
    return messages


def state_messages(snapshot: Snapshot, events: list[SkyEvent]) -> list[MqttMessage]:
    """Retained sensor and binary sensor values. Missing readings are omitted."""

    messages: list[MqttMessage] = []

    def sensor(suffix: str, value: object, attributes: dict[str, object] | None = None) -> None:
        if value is None:
            return
        messages.append(_retained(f"orbitly/sensor/{suffix}/state", str(value)))
        if attributes:
            messages.append(
                _retained(f"orbitly/sensor/{suffix}/attributes", _dumps(attributes))
            )

    sensor("moon_phase", snapshot.moon_phase_name)
    sensor("moon_illumination", _int_text(snapshot.moon_illumination_percent))
    sensor("moon_age", _int_text(snapshot.moon_age_days))
    sensor("days_until_full_moon", _int_text(snapshot.days_until_full_moon))
    sensor("next_full_moon", snapshot.next_full_moon)
    sensor("next_new_moon", snapshot.next_new_moon)
    sensor("aurora_kp_index", _number_text(snapshot.aurora_kp_index))
    sensor("people_in_space", _int_text(snapshot.total_people_in_space))
    sensor("iss_crew", _int_text(snapshot.iss_crew))
    sensor("iss_altitude", _number_text(snapshot.iss_altitude_km, places=1))
    sensor("tiangong_altitude", _number_text(snapshot.tiangong_altitude_km, places=1))
    sensor("hubble_altitude", _number_text(snapshot.hubble_altitude_km, places=1))
    sensor("starlink_satellites", _int_text(snapshot.starlink_satellite_count))
    sensor("total_satellites", _int_text(snapshot.total_satellites_in_orbit))

    sky = soonest(events, SKY_KINDS)
    if sky is not None:
        sensor("next_sky_event", sky.name, _sky_attributes(sky))
    meteor = soonest(events, frozenset({METEOR_SHOWER}))
    if meteor is not None:
        sensor("next_meteor_shower", meteor.name, _meteor_attributes(meteor))
        sensor("days_until_next_meteor_shower", str(meteor.days_from_today))
    eclipse = soonest(events, ECLIPSE_KINDS)
    if eclipse is not None:
        sensor("next_eclipse", eclipse.name, _sky_attributes(eclipse))
        sensor("days_until_next_eclipse", str(eclipse.days_from_today))

    messages.append(_binary("full_moon_today", is_full_moon(snapshot)))
    messages.append(_binary("meteor_shower_peak_today", is_meteor_peak_today(events)))
    messages.append(_binary("eclipse_today", is_eclipse_today(events)))
    storm = is_geomagnetic_storm(snapshot)
    if storm is not None:
        messages.append(_binary("geomagnetic_storm", storm))
    return messages


def event_messages(fired: list[FiredEvent]) -> list[MqttMessage]:
    """Event payloads are not retained, so Home Assistant does not replay them."""

    return [
        MqttMessage(
            topic=f"orbitly/event/{item.event_type}/state",
            payload=_dumps(item.payload),
            retain=False,
            qos=1,
        )
        for item in fired
    ]


def online_message() -> MqttMessage:
    return _retained(AVAILABILITY_TOPIC, PAYLOAD_ONLINE)


def offline_message() -> MqttMessage:
    return _retained(AVAILABILITY_TOPIC, PAYLOAD_OFFLINE)


def published_entity_ids() -> list[str]:
    ids = [entity_id(SENSOR, spec.object_id) for spec in SENSOR_SPECS]
    ids.extend(entity_id(BINARY, spec.object_id) for spec in BINARY_SPECS)
    ids.extend(entity_id(EVENT, spec.object_id) for spec in EVENT_SPECS)
    return ids


def attribute_keys(object_suffix: str) -> frozenset[str]:
    return ATTRIBUTE_KEYS.get(object_suffix, frozenset())


class _Spec:
    def __init__(
        self,
        suffix: str,
        name: str,
        icon: str,
        *,
        unit: str | None = None,
        device_class: str | None = None,
        state_class: str | None = None,
        precision: int | None = None,
        event_type: str | None = None,
    ) -> None:
        self.suffix = suffix
        self.object_id = f"orbitly_{suffix}"
        self.name = name
        self.icon = icon
        self.unit = unit
        self.device_class = device_class
        self.state_class = state_class
        self.precision = precision
        self.event_type = event_type or suffix


SENSOR_SPECS: tuple[_Spec, ...] = (
    _Spec("moon_phase", "Moon phase", "mdi:moon-waning-crescent"),
    _Spec("moon_illumination", "Moon illumination", "mdi:brightness-6", unit="%", state_class="measurement", precision=0),
    _Spec("moon_age", "Moon age", "mdi:calendar-clock", unit="d", state_class="measurement", precision=0),
    _Spec("days_until_full_moon", "Days until full moon", "mdi:moon-full", unit="d", state_class="measurement", precision=0),
    _Spec("next_full_moon", "Next full moon", "mdi:moon-full", device_class="timestamp"),
    _Spec("next_new_moon", "Next new moon", "mdi:moon-new", device_class="timestamp"),
    _Spec("aurora_kp_index", "Aurora Kp index", "mdi:aurora", state_class="measurement", precision=2),
    _Spec("people_in_space", "People in space", "mdi:account-group", state_class="measurement", precision=0),
    _Spec("iss_crew", "ISS crew", "mdi:account-multiple", state_class="measurement", precision=0),
    _Spec("iss_altitude", "ISS altitude", "mdi:space-station", unit="km", state_class="measurement", precision=1),
    _Spec("tiangong_altitude", "Tiangong altitude", "mdi:space-station", unit="km", state_class="measurement", precision=1),
    _Spec("hubble_altitude", "Hubble altitude", "mdi:telescope", unit="km", state_class="measurement", precision=1),
    _Spec("starlink_satellites", "Starlink satellites", "mdi:satellite-uplink", state_class="measurement", precision=0),
    _Spec("total_satellites", "Total satellites in orbit", "mdi:satellite-variant", state_class="measurement", precision=0),
    _Spec("next_sky_event", "Next sky event", "mdi:calendar-star"),
    _Spec("next_meteor_shower", "Next meteor shower", "mdi:meteor"),
    _Spec("days_until_next_meteor_shower", "Days until next meteor shower", "mdi:meteor", unit="d", state_class="measurement", precision=0),
    _Spec("next_eclipse", "Next eclipse", "mdi:eclipse"),
    _Spec("days_until_next_eclipse", "Days until next eclipse", "mdi:timer-sand", unit="d", state_class="measurement", precision=0),
)

BINARY_SPECS: tuple[_Spec, ...] = (
    _Spec("full_moon_today", "Full moon today", "mdi:moon-full"),
    _Spec("meteor_shower_peak_today", "Meteor shower peak today", "mdi:meteor"),
    _Spec("eclipse_today", "Eclipse today", "mdi:eclipse"),
    _Spec("geomagnetic_storm", "Geomagnetic storm", "mdi:aurora"),
)

EVENT_SPECS: tuple[_Spec, ...] = (
    _Spec("full_moon", "Full moon", "mdi:moon-full", event_type=EVENT_FULL_MOON),
    _Spec("meteor_shower_peak", "Meteor shower peak", "mdi:meteor", event_type=EVENT_METEOR),
    _Spec("solar_eclipse", "Solar eclipse", "mdi:eclipse", event_type=EVENT_SOLAR),
    _Spec("lunar_eclipse", "Lunar eclipse", "mdi:eclipse", event_type=EVENT_LUNAR),
    _Spec("geomagnetic_storm", "Geomagnetic storm", "mdi:aurora", event_type=EVENT_STORM),
)

ATTRIBUTE_KEYS: dict[str, frozenset[str]] = {
    "next_sky_event": frozenset({"kind", "date", "days_from_today", "detail"}),
    "next_meteor_shower": frozenset({"date", "days_from_today", "zhr", "moon_lit_percent", "detail"}),
    "next_eclipse": frozenset({"kind", "date", "days_from_today", "detail"}),
}


def _sensor_config(spec: _Spec) -> MqttMessage:
    payload: dict[str, object] = _common(SENSOR, spec)
    payload["state_topic"] = f"orbitly/sensor/{spec.suffix}/state"
    if spec.suffix in ATTRIBUTE_KEYS:
        payload["json_attributes_topic"] = f"orbitly/sensor/{spec.suffix}/attributes"
    if spec.unit:
        payload["unit_of_measurement"] = spec.unit
    if spec.device_class:
        payload["device_class"] = spec.device_class
    if spec.state_class:
        payload["state_class"] = spec.state_class
    if spec.precision is not None:
        payload["suggested_display_precision"] = spec.precision
    return _config_message(SENSOR, spec.object_id, payload)


def _binary_config(spec: _Spec) -> MqttMessage:
    payload = _common(BINARY, spec)
    payload["state_topic"] = f"orbitly/binary_sensor/{spec.suffix}/state"
    payload["payload_on"] = "on"
    payload["payload_off"] = "off"
    return _config_message(BINARY, spec.object_id, payload)


def _event_config(spec: _Spec) -> MqttMessage:
    payload = _common(EVENT, spec)
    payload["state_topic"] = f"orbitly/event/{spec.event_type}/state"
    payload["event_types"] = [spec.event_type]
    return _config_message(EVENT, spec.object_id, payload)


def _common(domain: str, spec: _Spec) -> dict[str, object]:
    suffix = spec.suffix
    return {
        "name": spec.name,
        "object_id": spec.object_id,
        "unique_id": f"orbitly_ha_app_{domain}_{suffix}",
        "icon": spec.icon,
        "device": device_block(),
        "origin": origin_block(),
        "qos": 1,
        **availability_block(),
    }


def _config_message(domain: str, object_id: str, payload: dict[str, object]) -> MqttMessage:
    return MqttMessage(
        topic=f"homeassistant/{domain}/{object_id}/config",
        payload=_dumps(payload),
        retain=True,
        qos=1,
    )


def _retained(topic: str, payload: str) -> MqttMessage:
    return MqttMessage(topic=topic, payload=payload, retain=True, qos=1)


def _binary(suffix: str, active: bool) -> MqttMessage:
    return _retained(f"orbitly/binary_sensor/{suffix}/state", "on" if active else "off")


def _sky_attributes(event: SkyEvent) -> dict[str, object]:
    return {
        "kind": event.kind,
        "date": event.date,
        "days_from_today": event.days_from_today,
        "detail": event.detail,
    }


def _meteor_attributes(event: SkyEvent) -> dict[str, object]:
    attributes: dict[str, object] = {
        "date": event.date,
        "days_from_today": event.days_from_today,
        "detail": event.detail,
    }
    if event.zhr is not None:
        attributes["zhr"] = event.zhr
    if event.moon_lit_percent is not None:
        attributes["moon_lit_percent"] = event.moon_lit_percent
    return attributes


def _int_text(value: int | None) -> str | None:
    if value is None:
        return None
    return str(value)


def _number_text(value: float | None, places: int | None = None) -> str | None:
    if value is None:
        return None
    if places is None:
        if float(value).is_integer():
            return str(int(value))
        text = f"{value:.2f}".rstrip("0").rstrip(".")
        return text
    return f"{value:.{places}f}"


def _dumps(payload: dict[str, object]) -> str:
    return json.dumps(payload, separators=(",", ":"), allow_nan=False)
