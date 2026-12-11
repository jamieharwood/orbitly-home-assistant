"""Binary sensor decisions and once-per-occurrence event deduplication."""

from datetime import date

from bridge.const import (
    ECLIPSE_KINDS,
    EVENT_FULL_MOON,
    EVENT_LUNAR,
    EVENT_METEOR,
    EVENT_SOLAR,
    EVENT_STORM,
    LUNAR_ECLIPSE,
    METEOR_SHOWER,
    SOLAR_ECLIPSE,
    STORM_KP,
)
from bridge.models import DedupState, FiredEvent, SkyEvent, Snapshot


def is_full_moon(snapshot: Snapshot) -> bool:
    """True when Orbitly says the full moon is today.

    ``daysUntilFullMoon == 0`` means the full moon is within half a day.
    The phase name is also accepted when Orbitly labels the current phase
    "Full Moon".
    """

    if snapshot.days_until_full_moon == 0:
        return True
    return snapshot.moon_phase_name == "Full Moon"


def is_meteor_peak_today(events: list[SkyEvent]) -> bool:
    return any(event.kind == METEOR_SHOWER and event.days_from_today == 0 for event in events)


def is_eclipse_today(events: list[SkyEvent]) -> bool:
    return any(event.kind in ECLIPSE_KINDS and event.days_from_today == 0 for event in events)


def is_geomagnetic_storm(snapshot: Snapshot) -> bool | None:
    """True at Kp >= 5, false below that, None when Kp is unavailable."""

    kp = snapshot.aurora_kp_index
    if kp is None:
        return None
    return kp >= STORM_KP


def soonest(events: list[SkyEvent], kinds: frozenset[str]) -> SkyEvent | None:
    chosen = [event for event in events if event.kind in kinds]
    upcoming = [event for event in chosen if event.days_from_today >= 0]
    pool = upcoming or chosen
    if not pool:
        return None
    return min(pool, key=lambda event: (event.days_from_today, event.date, event.name))


def evaluate_events(
    snapshot: Snapshot,
    events: list[SkyEvent],
    state: DedupState,
    today: date,
) -> list[FiredEvent]:
    """Update ``state`` and return events that should fire on this poll."""

    fired: list[FiredEvent] = []
    fired.extend(_calendar_edge(snapshot, events, state, today))
    storm = _storm_edge(snapshot, state)
    if storm is not None:
        fired.append(storm)
    return fired


def _calendar_edge(
    snapshot: Snapshot,
    events: list[SkyEvent],
    state: DedupState,
    today: date,
) -> list[FiredEvent]:
    fired: list[FiredEvent] = []
    if is_full_moon(snapshot):
        if state.full_moon_key is None:
            state.full_moon_key = today.isoformat()
            fired.append(
                FiredEvent(
                    EVENT_FULL_MOON,
                    {
                        "event_type": EVENT_FULL_MOON,
                        "date": state.full_moon_key,
                        "moon_phase": snapshot.moon_phase_name or "Full Moon",
                    },
                )
            )
    else:
        state.full_moon_key = None

    fired.extend(
        _sky_edge(
            events,
            METEOR_SHOWER,
            "meteor_key",
            EVENT_METEOR,
            state,
        )
    )
    fired.extend(
        _sky_edge(
            events,
            SOLAR_ECLIPSE,
            "solar_eclipse_key",
            EVENT_SOLAR,
            state,
        )
    )
    fired.extend(
        _sky_edge(
            events,
            LUNAR_ECLIPSE,
            "lunar_eclipse_key",
            EVENT_LUNAR,
            state,
        )
    )
    return fired


def _sky_edge(
    events: list[SkyEvent],
    kind: str,
    state_attr: str,
    event_type: str,
    state: DedupState,
) -> list[FiredEvent]:
    hits = sorted(
        (event for event in events if event.kind == kind and event.days_from_today == 0),
        key=lambda event: (event.date, event.key, event.name),
    )
    new_key = "|".join(f"{event.key}:{event.date}" for event in hits) or None
    previous = getattr(state, state_attr)
    if new_key is None:
        setattr(state, state_attr, None)
        return []
    if previous == new_key:
        return []
    setattr(state, state_attr, new_key)
    names = ", ".join(event.name for event in hits)
    first = hits[0]
    return [
        FiredEvent(
            event_type,
            {
                "event_type": event_type,
                "name": names,
                "date": first.date,
                "detail": first.detail,
            },
        )
    ]


def _storm_edge(snapshot: Snapshot, state: DedupState) -> FiredEvent | None:
    kp = snapshot.aurora_kp_index
    if kp is None:
        return None
    previous = state.last_kp
    state.last_kp = kp
    if previous is None:
        return None
    if previous < STORM_KP <= kp:
        return FiredEvent(EVENT_STORM, {"event_type": EVENT_STORM, "kp": kp})
    return None
