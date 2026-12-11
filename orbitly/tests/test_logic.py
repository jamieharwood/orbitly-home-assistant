import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.logic import (
    evaluate_events,
    is_eclipse_today,
    is_full_moon,
    is_geomagnetic_storm,
    is_meteor_peak_today,
    soonest,
)
from bridge.models import DedupState
from bridge.parse import parse_sky_events, parse_snapshot
from bridge.state_store import load_state, save_state
from tests.samples import METEOR_TODAY, SKY_EVENTS, SNAPSHOT


TODAY = date(2026, 12, 12)


def snapshot(**overrides: object):
    payload = dict(SNAPSHOT)
    payload.update(overrides)
    return parse_snapshot(payload)


class BinarySensorTests(unittest.TestCase):
    def test_full_moon_from_day_count_or_phase_name(self) -> None:
        self.assertFalse(is_full_moon(snapshot()))
        self.assertTrue(is_full_moon(snapshot(daysUntilFullMoon=0, moonPhaseName="Waning Gibbous")))
        self.assertTrue(is_full_moon(snapshot(daysUntilFullMoon=2, moonPhaseName="Full Moon")))

    def test_meteor_and_eclipse_today(self) -> None:
        events = parse_sky_events(SKY_EVENTS)
        self.assertFalse(is_meteor_peak_today(events))
        self.assertTrue(is_eclipse_today(events))
        with_meteor = parse_sky_events([*SKY_EVENTS, METEOR_TODAY])
        self.assertTrue(is_meteor_peak_today(with_meteor))

    def test_geomagnetic_storm_threshold(self) -> None:
        self.assertFalse(is_geomagnetic_storm(snapshot(auroraKpIndex=4.99)))
        self.assertTrue(is_geomagnetic_storm(snapshot(auroraKpIndex=5)))
        self.assertTrue(is_geomagnetic_storm(snapshot(auroraKpIndex=9)))
        self.assertIsNone(is_geomagnetic_storm(snapshot(auroraKpIndex=-1)))

    def test_soonest_prefers_the_nearest_upcoming_event(self) -> None:
        events = parse_sky_events(SKY_EVENTS)
        eclipse = soonest(events, frozenset({"solar_eclipse", "lunar_eclipse"}))
        self.assertIsNotNone(eclipse)
        assert eclipse is not None
        self.assertEqual(eclipse.name, "Total lunar eclipse")
        meteor = soonest(events, frozenset({"meteor_shower"}))
        self.assertIsNotNone(meteor)
        assert meteor is not None
        self.assertEqual(meteor.name, "Geminids")


class DedupTests(unittest.TestCase):
    def test_full_moon_fires_once_per_window(self) -> None:
        state = DedupState()
        active = snapshot(daysUntilFullMoon=0, moonPhaseName="Full Moon")
        first = evaluate_events(active, [], state, TODAY)
        second = evaluate_events(active, [], state, TODAY)
        later = evaluate_events(active, [], state, date(2026, 12, 13))
        self.assertEqual([item.event_type for item in first], ["full_moon"])
        self.assertEqual(second, [])
        self.assertEqual(later, [])
        self.assertEqual(state.full_moon_key, "2026-12-12")
        quiet = evaluate_events(snapshot(), [], state, date(2026, 12, 14))
        self.assertEqual(quiet, [])
        self.assertIsNone(state.full_moon_key)
        again = evaluate_events(active, [], state, date(2027, 1, 13))
        self.assertEqual([item.event_type for item in again], ["full_moon"])
        self.assertEqual(again[0].payload["date"], "2027-01-13")

    def test_meteor_and_eclipses_fire_once_per_date(self) -> None:
        state = DedupState()
        events = parse_sky_events([*SKY_EVENTS, METEOR_TODAY])
        # The sample lunar eclipse is today, and the added shower is today.
        # Make the lunar eclipse not today so each kind can be checked alone.
        events = [event for event in events if event.kind != "lunar_eclipse"]
        lunar = parse_sky_events(
            [
                {
                    "kind": "lunar_eclipse",
                    "key": "lunar_partial",
                    "name": "Partial lunar eclipse",
                    "date": "2026-12-12",
                    "daysFromToday": 0,
                    "detail": "Americas",
                }
            ]
        )
        solar = parse_sky_events(
            [
                {
                    "kind": "solar_eclipse",
                    "key": "solar_partial",
                    "name": "Partial solar eclipse",
                    "date": "2026-12-12",
                    "daysFromToday": 0,
                    "detail": "Antarctica",
                }
            ]
        )
        meteor_events = [event for event in events if event.kind == "meteor_shower" and event.days_from_today == 0]
        first = evaluate_events(snapshot(), meteor_events + lunar + solar, state, TODAY)
        second = evaluate_events(snapshot(), meteor_events + lunar + solar, state, TODAY)
        kinds = sorted(item.event_type for item in first)
        self.assertEqual(kinds, ["lunar_eclipse", "meteor_shower_peak", "solar_eclipse"])
        self.assertEqual(second, [])
        meteor = next(item for item in first if item.event_type == "meteor_shower_peak")
        self.assertEqual(meteor.payload["name"], "Perseids")
        self.assertEqual(meteor.payload["date"], "2026-08-12")
        cleared = evaluate_events(snapshot(), [], state, TODAY)
        self.assertEqual(cleared, [])
        self.assertIsNone(state.meteor_key)
        self.assertIsNone(state.solar_eclipse_key)
        self.assertIsNone(state.lunar_eclipse_key)

    def test_storm_fires_on_threshold_crossings_only(self) -> None:
        state = DedupState()
        baseline = evaluate_events(snapshot(auroraKpIndex=6), [], state, TODAY)
        self.assertEqual(baseline, [])
        self.assertEqual(state.last_kp, 6)
        still = evaluate_events(snapshot(auroraKpIndex=7), [], state, TODAY)
        self.assertEqual(still, [])
        below = evaluate_events(snapshot(auroraKpIndex=4.5), [], state, TODAY)
        self.assertEqual(below, [])
        crossing = evaluate_events(snapshot(auroraKpIndex=5), [], state, TODAY)
        self.assertEqual(len(crossing), 1)
        self.assertEqual(crossing[0].event_type, "geomagnetic_storm")
        self.assertEqual(crossing[0].payload["kp"], 5)
        held = evaluate_events(snapshot(auroraKpIndex=5.2), [], state, TODAY)
        self.assertEqual(held, [])
        missing = evaluate_events(snapshot(auroraKpIndex=-1), [], state, TODAY)
        self.assertEqual(missing, [])
        self.assertEqual(state.last_kp, 5.2)
        again = evaluate_events(snapshot(auroraKpIndex=8), [], state, TODAY)
        self.assertEqual(again, [])

    def test_state_round_trip(self) -> None:
        path = Path("/tmp/orbitly-dedup-state.json")
        try:
            original = DedupState(full_moon_key="2026-12-12", meteor_key="perseids:2026-08-12", last_kp=4.5)
            save_state(path, original)
            loaded = load_state(path)
            self.assertEqual(loaded.full_moon_key, "2026-12-12")
            self.assertEqual(loaded.meteor_key, "perseids:2026-08-12")
            self.assertEqual(loaded.last_kp, 4.5)
            self.assertEqual(load_state(path.with_name("missing-state.json")), DedupState())
        finally:
            path.unlink(missing_ok=True)
            Path(str(path) + ".tmp").unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
