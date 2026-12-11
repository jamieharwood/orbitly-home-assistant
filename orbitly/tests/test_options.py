import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.options import (
    OptionsError,
    effective_refresh_minutes,
    java_environment,
    load_options,
    refresh_to_cron,
    render_env_file,
)


class OptionsTests(unittest.TestCase):
    def test_cron_mapping(self) -> None:
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 15}), "0 */15 * * * *")
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 1}), "0 */1 * * * *")
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 60}), "0 0 */1 * * *")
        self.assertEqual(effective_refresh_minutes({"refresh_interval_minutes": 90}), 60)
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 90}), "0 0 */1 * * *")
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 120}), "0 0 */2 * * *")
        self.assertEqual(refresh_to_cron({"refresh_interval_minutes": 1440}), "0 0 0 * * *")
        self.assertEqual(refresh_to_cron({}), "0 */15 * * * *")
        with self.assertRaises(OptionsError):
            refresh_to_cron({"refresh_interval_minutes": 0})
        with self.assertRaises(OptionsError):
            refresh_to_cron({"refresh_interval_minutes": 1441})

    def test_java_environment(self) -> None:
        environment = java_environment(
            {
                "refresh_interval_minutes": 15,
                "latitude": 51.5,
                "longitude": 0,
                "timezone": "Europe/London",
                "mongodb_uri": "",
            }
        )
        self.assertEqual(environment["APP_CRON"], environment["CRON_SCHEDULE"])
        self.assertEqual(environment["TZ"], "Europe/London")
        self.assertEqual(environment["LATITUDE"], "51.5")
        self.assertEqual(environment["LONGITUDE"], "0")
        self.assertEqual(environment["APP_LATITUDE"], "51.5")
        self.assertEqual(environment["APP_HISTORY_ENABLED"], "true")
        self.assertEqual(environment["SPRING_DATA_MONGODB_URI"], "mongodb://127.0.0.1:27017/orbitly")
        self.assertEqual(environment["SPRING_DATA_MONGODB_DATABASE"], "orbitly")
        self.assertNotIn("ADMIN_API_KEY", environment)
        self.assertEqual(environment["MCP_ENABLED"], "false")

        enabled = java_environment({"mongodb_uri": " mongodb://db/orbitly ", "timezone": "Not/AZone"})
        self.assertEqual(enabled["APP_HISTORY_ENABLED"], "true")
        self.assertEqual(enabled["SPRING_DATA_MONGODB_URI"], "mongodb://db/orbitly")
        self.assertNotIn("SPRING_DATA_MONGODB_DATABASE", enabled)
        self.assertEqual(enabled["TZ"], "UTC")

        omitted = java_environment({"latitude": 120, "longitude": None})
        self.assertNotIn("LATITUDE", omitted)
        self.assertNotIn("LONGITUDE", omitted)

    def test_env_file_round_trip_in_bash(self) -> None:
        uri = "mongodb://user:p'a@host/orbitly"
        script = render_env_file(java_environment({"mongodb_uri": uri, "refresh_interval_minutes": 15}))
        completed = subprocess.run(
            [
                "bash",
                "-c",
                'set -a; source /dev/stdin; set +a; printf %s "$SPRING_DATA_MONGODB_URI"',
            ],
            input=script,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(completed.stdout, uri)

    def test_load_options(self) -> None:
        path = Path("/tmp/orbitly-options-test.json")
        path.write_text('{"refresh_interval_minutes": 30}\n', encoding="utf-8")
        try:
            self.assertEqual(load_options(path)["refresh_interval_minutes"], 30)
            self.assertEqual(load_options("/tmp/orbitly-options-missing.json"), {})
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
