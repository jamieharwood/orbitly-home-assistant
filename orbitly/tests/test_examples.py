import re
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.discovery import attribute_keys, published_entity_ids

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = (
    ROOT / "examples" / "dashboard-cards.yaml",
    ROOT / "examples" / "example-automations.yaml",
    ROOT / "dashboards" / "orbitly-sections-card.yaml",
)
DOCS = (
    ROOT / "README.md",
    ROOT / "orbitly" / "DOCS.md",
)
ENTITY_RE = re.compile(r"\b((?:sensor|binary_sensor|event)\.orbitly_[a-z0-9_]+)\b")
ATTR_RE = re.compile(
    r"state_attr\(\s*'((?:sensor|binary_sensor|event)\.orbitly_[a-z0-9_]+)'\s*,\s*'([A-Za-z0-9_]+)'\s*\)"
)
BUILTIN_EVENT_ATTRIBUTES = frozenset({"event_type"})


class ExampleSyncTests(unittest.TestCase):
    def test_example_entities_are_published(self) -> None:
        published = set(published_entity_ids())
        referenced = set()
        for path in EXAMPLES:
            referenced.update(ENTITY_RE.findall(path.read_text(encoding="utf-8")))
        unknown = referenced - published
        self.assertEqual(unknown, set(), f"examples mention entities the bridge does not publish: {sorted(unknown)}")
        self.assertIn("sensor.orbitly_next_meteor_shower", referenced)
        self.assertIn("event.orbitly_geomagnetic_storm", referenced)
        self.assertIn("binary_sensor.orbitly_full_moon_today", referenced)

    def test_example_attributes_are_published(self) -> None:
        for path in EXAMPLES:
            text = path.read_text(encoding="utf-8")
            for entity, attr in ATTR_RE.findall(text):
                self.assertTrue(
                    _attribute_allowed(entity, attr),
                    f"{path.name} uses {entity}.{attr}, which the bridge does not publish",
                )
            for entity, attr in _state_content_attributes(text):
                self.assertTrue(
                    _attribute_allowed(entity, attr),
                    f"{path.name} state_content uses {entity}.{attr}",
                )

    def test_readme_and_docs_link_the_packs_and_list_entities(self) -> None:
        published = set(published_entity_ids())
        for path in DOCS:
            text = path.read_text(encoding="utf-8")
            self.assertIn("examples/dashboard-cards.yaml", text)
            self.assertIn("examples/example-automations.yaml", text)
            self.assertIn("dashboards/orbitly-sections-card.yaml", text)
            self.assertIn("Sections", text)
            self.assertIn("HACS", text)
            mentioned = set(ENTITY_RE.findall(text))
            missing = published - mentioned
            self.assertEqual(missing, set(), f"{path} is missing entity ids: {sorted(missing)}")

    def test_sections_card_is_valid_yaml(self) -> None:
        path = ROOT / "dashboards" / "orbitly-sections-card.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("type"), "grid")
        cards = data.get("cards")
        self.assertIsInstance(cards, list)
        self.assertGreaterEqual(len(cards), 10)
        self.assertEqual(cards[0].get("type"), "heading")


def _attribute_allowed(entity: str, attr: str) -> bool:
    if entity.startswith("event.") and attr in BUILTIN_EVENT_ATTRIBUTES:
        return True
    suffix = entity.split(".", 1)[1].removeprefix("orbitly_")
    return attr in attribute_keys(suffix)


def _state_content_attributes(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    current = None
    found: list[tuple[str, str]] = []
    index = 0
    while index < len(lines):
        entity_match = re.search(
            r"entity:\s*((?:sensor|binary_sensor|event)\.orbitly_[a-z0-9_]+)",
            lines[index],
        )
        if entity_match:
            current = entity_match.group(1)
        if current and re.search(r"state_content:\s*$", lines[index]):
            index += 1
            while index < len(lines) and re.match(r"\s+-\s+[A-Za-z0-9_]+\s*$", lines[index]):
                attr = lines[index].strip()[1:].strip()
                if attr != "state":
                    found.append((current, attr))
                index += 1
            continue
        index += 1
    return found


if __name__ == "__main__":
    unittest.main()
