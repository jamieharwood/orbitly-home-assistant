"""Shared constants for the Orbitly Home Assistant App."""

VERSION = "1.0.1"
DEVICE_IDENTIFIER = "orbitly_ha_app"
DEVICE_NAME = "Orbitly"
MANUFACTURER = "Orbitly"
MODEL = "Orbitly Home Assistant App"
CONFIGURATION_URL = "https://getorbitly.app"
AVAILABILITY_TOPIC = "orbitly/status"
PAYLOAD_ONLINE = "online"
PAYLOAD_OFFLINE = "offline"
STORM_KP = 5.0
DEFAULT_REFRESH_MINUTES = 15
DEFAULT_LATITUDE = 51.4769
DEFAULT_LONGITUDE = 0.0
ORBITLY_REF = "9639957f8b956622ece9f8b631981dcc87c64db4"
UPSTREAM_REPOSITORY = "https://github.com/jamieharwood/MoonPhase"  # // pragma: allowlist secret
PUBLISHED_IMAGE = "jamieharwood/moonphase:latest"  # // pragma: allowlist secret

METEOR_SHOWER = "meteor_shower"
SOLAR_ECLIPSE = "solar_eclipse"
LUNAR_ECLIPSE = "lunar_eclipse"
ECLIPSE_KINDS = frozenset({SOLAR_ECLIPSE, LUNAR_ECLIPSE})
SKY_KINDS = frozenset({METEOR_SHOWER, SOLAR_ECLIPSE, LUNAR_ECLIPSE})

EVENT_FULL_MOON = "full_moon"
EVENT_METEOR = "meteor_shower_peak"
EVENT_SOLAR = "solar_eclipse"
EVENT_LUNAR = "lunar_eclipse"
EVENT_STORM = "geomagnetic_storm"

SUPERVISOR_MQTT_URL = "http://supervisor/services/mqtt"
ORBITLY_BASE_URL = "http://127.0.0.1:8080"
OPTIONS_PATH = "/data/options.json"
STATE_PATH = "/data/orbitly-event-state.json"
INGRESS_PORT = 8099
