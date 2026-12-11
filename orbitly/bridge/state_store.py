"""Persist event deduplication across App restarts."""

import json
from pathlib import Path

from bridge.models import DedupState


def load_state(path: str | Path) -> DedupState:
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return DedupState()
    except (OSError, json.JSONDecodeError, UnicodeError):
        return DedupState()
    if not isinstance(raw, dict):
        return DedupState()
    return DedupState.from_dict(raw)


def save_state(path: str | Path, state: DedupState) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = file_path.with_suffix(file_path.suffix + ".tmp")
    temporary.write_text(json.dumps(state.to_dict(), indent=2) + "\n", encoding="utf-8")
    temporary.replace(file_path)
