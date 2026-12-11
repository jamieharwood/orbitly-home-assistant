"""Parse Orbitly GET /api/data and GET /api/sky-events payloads."""

from bridge.models import SkyEvent, Snapshot


class ParseError(ValueError):
    """The payload was not the JSON shape Orbitly publishes."""


def parse_snapshot(payload: object) -> Snapshot:
    if not isinstance(payload, dict):
        raise ParseError("snapshot payload must be an object")
    return Snapshot(
        moon_phase_name=_text(payload.get("moonPhaseName")),
        moon_illumination_percent=_non_negative_int(payload.get("moonIlluminationPercent")),
        moon_age_days=_non_negative_int(payload.get("moonAgeDays")),
        days_until_full_moon=_non_negative_int(payload.get("daysUntilFullMoon")),
        next_full_moon=_text(payload.get("nextFullMoon")),
        next_new_moon=_text(payload.get("nextNewMoon")),
        aurora_kp_index=_non_negative_float(payload.get("auroraKpIndex")),
        total_people_in_space=_non_negative_int(payload.get("totalPeopleInSpace")),
        iss_crew=_non_negative_int(payload.get("issCrew")),
        iss_altitude_km=_non_negative_float(payload.get("issAltitudeKm")),
        tiangong_altitude_km=_non_negative_float(payload.get("tiangongAltitudeKm")),
        hubble_altitude_km=_non_negative_float(payload.get("hubbleAltitudeKm")),
        starlink_satellite_count=_non_negative_int(payload.get("starlinkSatelliteCount")),
        total_satellites_in_orbit=_non_negative_int(payload.get("totalSatellitesInOrbit")),
        last_updated=_text(payload.get("lastUpdated")),
    )


def parse_sky_events(payload: object) -> list[SkyEvent]:
    if not isinstance(payload, list):
        raise ParseError("sky-events payload must be a list")
    events: list[SkyEvent] = []
    for item in payload:
        parsed = _parse_event(item)
        if parsed is not None:
            events.append(parsed)
    return events


def _parse_event(item: object) -> SkyEvent | None:
    if not isinstance(item, dict):
        return None
    kind = _text(item.get("kind"))
    name = _text(item.get("name"))
    date = _text(item.get("date"))
    days = _int_allow_negative(item.get("daysFromToday"))
    if kind is None or name is None or date is None or days is None:
        return None
    return SkyEvent(
        kind=kind,
        key=_text(item.get("key")) or "",
        name=name,
        date=date,
        days_from_today=days,
        detail=_text(item.get("detail")) or "",
        zhr=_non_negative_int(item.get("zhr")),
        moon_lit_percent=_non_negative_int(item.get("moonLitPercent")),
    )


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _non_negative_int(value: object) -> int | None:
    number = _int_allow_negative(value)
    if number is None or number < 0:
        return None
    return number


def _int_allow_negative(value: object) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
        if number.is_integer():
            return int(number)
    return None


def _non_negative_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    if number < 0:
        return None
    return number
