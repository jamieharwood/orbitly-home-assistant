"""One publish cycle: discovery, sensor state, and deduplicated events."""

from collections.abc import Callable
from datetime import date

from bridge.discovery import discovery_messages, event_messages, online_message, state_messages
from bridge.logic import evaluate_events
from bridge.models import DedupState, MqttMessage, SkyEvent, Snapshot

Publish = Callable[[MqttMessage], None]


def publish_cycle(
    publish: Publish,
    snapshot: Snapshot,
    events: list[SkyEvent],
    state: DedupState,
    today: date,
    *,
    include_discovery: bool,
) -> None:
    if include_discovery:
        for message in discovery_messages():
            publish(message)
        publish(online_message())
    for message in state_messages(snapshot, events):
        publish(message)
    fired = evaluate_events(snapshot, events, state, today)
    for message in event_messages(fired):
        publish(message)
