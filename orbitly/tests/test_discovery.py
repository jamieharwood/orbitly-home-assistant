import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.const import CONFIGURATION_URL, DEVICE_IDENTIFIER
from bridge.discovery import (
    attribute_keys,
    discovery_messages,
    entity_id,
    event_messages,
    published_entity_ids,
    state_messages,
)
from bridge.logic import evaluate_events
from bridge.models import DedupState, FiredEvent
from bridge.parse import parse_sky_events, parse_snapshot
from bridge.runner import publish_cycle
from tests.samples import METEOR_TODAY, SKY_EVENTS, SNAPSHOT


def configs() -> list[dict[str, object]]:
    parsed = []
    for message in discovery_messages():
        parsed.append(json.loads(message.payload))
    return parsed


class DiscoveryConfigTests(unittest.TestCase):
    def test_entity_ids_match_the_object_ids(self) -> None:
        ids = published_entity_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 28)
        self.assertIn("sensor.orbitly_moon_phase", ids)
        self.assertIn("sensor.orbitly_total_satellites", ids)
        self.assertIn("binary_sensor.orbitly_geomagnetic_storm", ids)
        self.assertIn("event.orbitly_meteor_shower_peak", ids)
        self.assertNotIn("sensor.orbitly_total_satellites_in_orbit", ids)

    def test_every_config_uses_one_orbitly_device(self) -> None:
        messages = discovery_messages()
        self.assertTrue(all(message.retain for message in messages))
        for payload in configs():
            device = payload["device"]
            self.assertIsInstance(device, dict)
            assert isinstance(device, dict)
            self.assertEqual(device["identifiers"], [DEVICE_IDENTIFIER])
            self.assertEqual(device["name"], "Orbitly")
            self.assertEqual(device["manufacturer"], "Orbitly")
            self.assertEqual(device["configuration_url"], CONFIGURATION_URL)
            self.assertEqual(payload["availability_topic"], "orbitly/status")
            self.assertEqual(payload["payload_available"], "online")
            self.assertEqual(payload["payload_not_available"], "offline")
            origin = payload["origin"]
            self.assertIsInstance(origin, dict)
            assert isinstance(origin, dict)
            self.assertEqual(origin["support_url"], CONFIGURATION_URL)
            blob = json.dumps(payload).lower()
            self.assertNotIn("sunrise", blob)
            self.assertNotIn("sunset", blob)

    def test_sensor_classes_and_attribute_topics(self) -> None:
        by_id = {payload["object_id"]: payload for payload in configs()}
        illumination = by_id["orbitly_moon_illumination"]
        self.assertEqual(illumination["unit_of_measurement"], "%")
        self.assertEqual(illumination["state_class"], "measurement")
        full_moon = by_id["orbitly_next_full_moon"]
        new_moon = by_id["orbitly_next_new_moon"]
        self.assertEqual(full_moon["device_class"], "timestamp")
        self.assertEqual(new_moon["device_class"], "timestamp")
        self.assertEqual(by_id["orbitly_iss_altitude"]["unit_of_measurement"], "km")
        meteor = by_id["orbitly_next_meteor_shower"]
        self.assertEqual(
            meteor["json_attributes_topic"],
            "orbitly/sensor/next_meteor_shower/attributes",
        )
        self.assertEqual(
            attribute_keys("next_meteor_shower"),
            frozenset({"date", "days_from_today", "zhr", "moon_lit_percent", "detail"}),
        )
        storm = by_id["orbitly_geomagnetic_storm"]
        # The binary sensor and the event share an object id suffix but not a domain.
        binary = next(
            payload
            for payload in configs()
            if payload["object_id"] == "orbitly_geomagnetic_storm" and "payload_on" in payload
        )
        event = next(
            payload
            for payload in configs()
            if payload["object_id"] == "orbitly_geomagnetic_storm" and "event_types" in payload
        )
        self.assertEqual(binary["payload_on"], "on")
        self.assertEqual(binary["payload_off"], "off")
        self.assertEqual(event["event_types"], ["geomagnetic_storm"])
        self.assertNotEqual(binary["unique_id"], event["unique_id"])
        self.assertEqual(storm["object_id"], "orbitly_geomagnetic_storm")
        topics = {message.topic for message in discovery_messages()}
        self.assertIn("homeassistant/sensor/orbitly_moon_phase/config", topics)
        self.assertIn("homeassistant/binary_sensor/orbitly_full_moon_today/config", topics)
        self.assertIn("homeassistant/event/orbitly_solar_eclipse/config", topics)

    def test_unique_ids_do_not_collide(self) -> None:
        unique_ids = [payload["unique_id"] for payload in configs()]
        self.assertEqual(len(unique_ids), len(set(unique_ids)))


class StatePublishTests(unittest.TestCase):
    def test_states_and_attributes(self) -> None:
        snapshot = parse_snapshot(SNAPSHOT)
        events = parse_sky_events(SKY_EVENTS)
        messages = {message.topic: message for message in state_messages(snapshot, events)}
        self.assertEqual(messages["orbitly/sensor/moon_phase/state"].payload, "Waxing Gibbous")
        self.assertEqual(messages["orbitly/sensor/moon_illumination/state"].payload, "78")
        self.assertEqual(messages["orbitly/sensor/moon_age/state"].payload, "12")
        self.assertEqual(messages["orbitly/sensor/days_until_full_moon/state"].payload, "3")
        self.assertEqual(messages["orbitly/sensor/next_full_moon/state"].payload, "2026-12-15T08:12:00Z")
        self.assertEqual(messages["orbitly/sensor/aurora_kp_index/state"].payload, "3.33")
        self.assertEqual(messages["orbitly/sensor/people_in_space/state"].payload, "12")
        self.assertEqual(messages["orbitly/sensor/iss_crew/state"].payload, "7")
        self.assertEqual(messages["orbitly/sensor/iss_altitude/state"].payload, "418.2")
        self.assertEqual(messages["orbitly/sensor/hubble_altitude/state"].payload, "520.0")
        self.assertEqual(messages["orbitly/sensor/starlink_satellites/state"].payload, "6500")
        self.assertEqual(messages["orbitly/sensor/total_satellites/state"].payload, "12000")
        self.assertEqual(messages["orbitly/sensor/next_sky_event/state"].payload, "Total lunar eclipse")
        self.assertEqual(messages["orbitly/sensor/next_meteor_shower/state"].payload, "Geminids")
        self.assertEqual(messages["orbitly/sensor/days_until_next_meteor_shower/state"].payload, "3")
        self.assertEqual(messages["orbitly/sensor/next_eclipse/state"].payload, "Total lunar eclipse")
        self.assertEqual(messages["orbitly/sensor/days_until_next_eclipse/state"].payload, "0")
        meteor_attributes = json.loads(messages["orbitly/sensor/next_meteor_shower/attributes"].payload)
        self.assertEqual(
            meteor_attributes,
            {
                "date": "2026-12-14",
                "days_from_today": 3,
                "detail": "up to ~150/hr · Moon 20% lit (dark skies)",
                "zhr": 150,
                "moon_lit_percent": 20,
            },
        )
        eclipse_attributes = json.loads(messages["orbitly/sensor/next_eclipse/attributes"].payload)
        self.assertEqual(
            set(eclipse_attributes),
            {"kind", "date", "days_from_today", "detail"},
        )
        self.assertEqual(eclipse_attributes["kind"], "lunar_eclipse")
        self.assertEqual(messages["orbitly/binary_sensor/full_moon_today/state"].payload, "off")
        self.assertEqual(messages["orbitly/binary_sensor/meteor_shower_peak_today/state"].payload, "off")
        self.assertEqual(messages["orbitly/binary_sensor/eclipse_today/state"].payload, "on")
        self.assertEqual(messages["orbitly/binary_sensor/geomagnetic_storm/state"].payload, "off")
        self.assertTrue(all(message.retain for message in messages.values()))
        joined = " ".join(message.payload for message in messages.values())
        self.assertNotIn("06:32", joined)
        self.assertNotIn("18:04", joined)

    def test_missing_kp_and_crew_are_omitted(self) -> None:
        payload = dict(SNAPSHOT)
        payload["auroraKpIndex"] = -1
        payload["totalPeopleInSpace"] = -1
        payload["issCrew"] = -1
        topics = {message.topic for message in state_messages(parse_snapshot(payload), [])}
        self.assertNotIn("orbitly/sensor/aurora_kp_index/state", topics)
        self.assertNotIn("orbitly/sensor/people_in_space/state", topics)
        self.assertNotIn("orbitly/sensor/iss_crew/state", topics)
        self.assertNotIn("orbitly/binary_sensor/geomagnetic_storm/state", topics)
        self.assertIn("orbitly/binary_sensor/full_moon_today/state", topics)

    def test_full_moon_and_storm_binaries(self) -> None:
        payload = dict(SNAPSHOT)
        payload["daysUntilFullMoon"] = 0
        payload["moonPhaseName"] = "Full Moon"
        payload["auroraKpIndex"] = 5
        messages = {
            message.topic: message.payload
            for message in state_messages(parse_snapshot(payload), parse_sky_events([METEOR_TODAY]))
        }
        self.assertEqual(messages["orbitly/binary_sensor/full_moon_today/state"], "on")
        self.assertEqual(messages["orbitly/binary_sensor/meteor_shower_peak_today/state"], "on")
        self.assertEqual(messages["orbitly/binary_sensor/geomagnetic_storm/state"], "on")

    def test_events_are_not_retained(self) -> None:
        fired = [
            FiredEvent("meteor_shower_peak", {"event_type": "meteor_shower_peak", "name": "Perseids"})
        ]
        messages = event_messages(fired)
        self.assertEqual(len(messages), 1)
        self.assertFalse(messages[0].retain)
        self.assertEqual(messages[0].topic, "orbitly/event/meteor_shower_peak/state")
        self.assertEqual(json.loads(messages[0].payload)["event_type"], "meteor_shower_peak")

    def test_publish_cycle_deduplicates_across_polls(self) -> None:
        snapshot = parse_snapshot({**SNAPSHOT, "daysUntilFullMoon": 0, "moonPhaseName": "Full Moon"})
        events = parse_sky_events(SKY_EVENTS)
        state = DedupState()
        sent: list[str] = []

        def publish(message: object) -> None:
            sent.append(getattr(message, "topic"))

        publish_cycle(publish, snapshot, events, state, date(2026, 12, 12), include_discovery=True)
        self.assertIn("homeassistant/event/orbitly_full_moon/config", sent)
        self.assertIn("orbitly/status", sent)
        self.assertEqual(sent.count("orbitly/event/full_moon/state"), 1)
        sent.clear()
        publish_cycle(publish, snapshot, events, state, date(2026, 12, 12), include_discovery=False)
        self.assertNotIn("orbitly/event/full_moon/state", sent)
        self.assertIn("orbitly/sensor/moon_phase/state", sent)
        # The lunar eclipse in the sample is also today, so it fires once too.
        self.assertTrue(any(item.event_type == "lunar_eclipse" for item in evaluate_events(
            snapshot, events, DedupState(), date(2026, 12, 12)
        )))


if __name__ == "__main__":
    unittest.main()
