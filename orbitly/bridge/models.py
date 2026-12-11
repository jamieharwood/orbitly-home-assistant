"""Parsed Orbitly API values and MQTT messages."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    """Fields the bridge publishes from GET /api/data.

    Sunrise and sunset values are intentionally not parsed. Orbitly reports those
    as UTC clock times for the server location, and this App does not expose them.
    """

    moon_phase_name: str | None
    moon_illumination_percent: int | None
    moon_age_days: int | None
    days_until_full_moon: int | None
    next_full_moon: str | None
    next_new_moon: str | None
    aurora_kp_index: float | None
    total_people_in_space: int | None
    iss_crew: int | None
    iss_altitude_km: float | None
    tiangong_altitude_km: float | None
    hubble_altitude_km: float | None
    starlink_satellite_count: int | None
    total_satellites_in_orbit: int | None
    last_updated: str | None


@dataclass(frozen=True)
class SkyEvent:
    kind: str
    key: str
    name: str
    date: str
    days_from_today: int
    detail: str
    zhr: int | None
    moon_lit_percent: int | None


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int
    username: str | None
    password: str | None
    ssl: bool
    source: str


@dataclass(frozen=True)
class MqttMessage:
    topic: str
    payload: str
    retain: bool
    qos: int = 1


@dataclass
class DedupState:
    """Remembers which occurrences have already fired.

    Calendar events fire once per date window. The geomagnetic storm event fires
    on a crossing of Kp 5, not on the first baseline reading and not on later polls
    that stay at or above 5.
    """

    full_moon_key: str | None = None
    meteor_key: str | None = None
    solar_eclipse_key: str | None = None
    lunar_eclipse_key: str | None = None
    last_kp: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "full_moon_key": self.full_moon_key,
            "meteor_key": self.meteor_key,
            "solar_eclipse_key": self.solar_eclipse_key,
            "lunar_eclipse_key": self.lunar_eclipse_key,
            "last_kp": self.last_kp,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "DedupState":
        last = data.get("last_kp")
        last_kp = float(last) if isinstance(last, (int, float)) and not isinstance(last, bool) else None
        return cls(
            full_moon_key=_optional_str(data.get("full_moon_key")),
            meteor_key=_optional_str(data.get("meteor_key")),
            solar_eclipse_key=_optional_str(data.get("solar_eclipse_key")),
            lunar_eclipse_key=_optional_str(data.get("lunar_eclipse_key")),
            last_kp=last_kp,
        )


@dataclass(frozen=True)
class FiredEvent:
    event_type: str
    payload: dict[str, object]


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None
