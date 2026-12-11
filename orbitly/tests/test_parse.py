import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.parse import ParseError, parse_sky_events, parse_snapshot
from tests.samples import SKY_EVENTS, SNAPSHOT


class ParseSnapshotTests(unittest.TestCase):
    def test_reads_published_fields(self) -> None:
        snapshot = parse_snapshot(SNAPSHOT)
        self.assertEqual(snapshot.moon_phase_name, "Waxing Gibbous")
        self.assertEqual(snapshot.moon_illumination_percent, 78)
        self.assertEqual(snapshot.moon_age_days, 12)
        self.assertEqual(snapshot.days_until_full_moon, 3)
        self.assertEqual(snapshot.next_full_moon, "2026-12-15T08:12:00Z")
        self.assertEqual(snapshot.next_new_moon, "2026-12-20T01:43:00Z")
        self.assertAlmostEqual(snapshot.aurora_kp_index or 0, 3.33)
        self.assertEqual(snapshot.total_people_in_space, 12)
        self.assertEqual(snapshot.iss_crew, 7)
        self.assertAlmostEqual(snapshot.iss_altitude_km or 0, 418.2)
        self.assertAlmostEqual(snapshot.tiangong_altitude_km or 0, 390.5)
        self.assertAlmostEqual(snapshot.hubble_altitude_km or 0, 520.0)
        self.assertEqual(snapshot.starlink_satellite_count, 6500)
        self.assertEqual(snapshot.total_satellites_in_orbit, 12000)
        self.assertEqual(snapshot.last_updated, "2026-12-12T12:00:00Z")

    def test_ignores_server_clock_fields(self) -> None:
        snapshot = parse_snapshot(SNAPSHOT)
        fields = snapshot.__dataclass_fields__
        self.assertNotIn("sunriseTime", fields)
        self.assertNotIn("sunsetTime", fields)
        self.assertNotIn("sunrise_time", fields)
        self.assertNotIn("sunset_time", fields)

    def test_negative_sentinels_are_missing(self) -> None:
        payload = dict(SNAPSHOT)
        payload["auroraKpIndex"] = -1
        payload["totalPeopleInSpace"] = -1
        payload["issCrew"] = -1
        snapshot = parse_snapshot(payload)
        self.assertIsNone(snapshot.aurora_kp_index)
        self.assertIsNone(snapshot.total_people_in_space)
        self.assertIsNone(snapshot.iss_crew)

    def test_zero_kp_is_a_real_reading(self) -> None:
        payload = dict(SNAPSHOT)
        payload["auroraKpIndex"] = 0
        self.assertEqual(parse_snapshot(payload).aurora_kp_index, 0.0)

    def test_rejects_a_list(self) -> None:
        with self.assertRaises(ParseError):
            parse_snapshot([])


class ParseSkyEventsTests(unittest.TestCase):
    def test_reads_showers_and_eclipses(self) -> None:
        events = parse_sky_events(SKY_EVENTS)
        self.assertEqual([event.kind for event in events], ["lunar_eclipse", "meteor_shower", "solar_eclipse"])
        meteor = events[1]
        self.assertEqual(meteor.name, "Geminids")
        self.assertEqual(meteor.key, "geminids")
        self.assertEqual(meteor.date, "2026-12-14")
        self.assertEqual(meteor.days_from_today, 3)
        self.assertEqual(meteor.zhr, 150)
        self.assertEqual(meteor.moon_lit_percent, 20)
        self.assertIn("dark skies", meteor.detail)
        eclipse = events[0]
        self.assertIsNone(eclipse.zhr)
        self.assertIsNone(eclipse.moon_lit_percent)
        self.assertEqual(eclipse.days_from_today, 0)

    def test_skips_incomplete_rows(self) -> None:
        events = parse_sky_events([{"kind": "meteor_shower", "name": "Orionids"}, "nope", SKY_EVENTS[1]])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].name, "Geminids")

    def test_rejects_an_object(self) -> None:
        with self.assertRaises(ParseError):
            parse_sky_events({"kind": "meteor_shower"})


if __name__ == "__main__":
    unittest.main()
