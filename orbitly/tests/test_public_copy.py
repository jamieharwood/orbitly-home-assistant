import re
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_FILES = (
    ROOT / "README.md",
    ROOT / "repository.yaml",
    ROOT / "orbitly" / "DOCS.md",
    ROOT / "orbitly" / "CHANGELOG.md",
    ROOT / "orbitly" / "config.yaml",
    ROOT / "orbitly" / "translations" / "en.yaml",
    ROOT / "orbitly" / "Dockerfile",
    ROOT / "examples" / "dashboard-cards.yaml",
    ROOT / "examples" / "example-automations.yaml",
    ROOT / "dashboards" / "orbitly-sections-card.yaml",
)
ALLOWED_UPSTREAM = (
    "github.com/jamieharwood/MoonPhase",  # // pragma: allowlist secret
    "jamieharwood/moonphase",  # // pragma: allowlist secret
)
REALTIME = re.compile(r"real[\s-]?time", re.IGNORECASE)
BARE_LIVE = re.compile(r"\blive\b", re.IGNORECASE)
ALMOST_LIVE = re.compile(r"almost live", re.IGNORECASE)
MOONPHASE = re.compile(r"moonphase", re.IGNORECASE)
SUN_CLOCK = re.compile(r"\b(sunrise|sunset)\b", re.IGNORECASE)


class PublicCopyTests(unittest.TestCase):
    def test_brand_rules(self) -> None:
        for path in PUBLIC_FILES:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(REALTIME.search(text), f"{path} says real-time")
            self.assertIsNone(re.search(r"greenlarma", text, re.IGNORECASE), path)
            self.assertIsNone(re.search(r"google play", text, re.IGNORECASE), path)
            self.assertIsNone(re.search(r"no tracking|without tracking|not tracking", text, re.IGNORECASE), path)
            self.assertIsNone(SUN_CLOCK.search(text), f"{path} mentions sunrise or sunset")
            stripped = ALMOST_LIVE.sub("", text)
            self.assertIsNone(BARE_LIVE.search(stripped), f"{path} says live outside 'almost live'")
            for line_number, line in enumerate(text.splitlines(), start=1):
                if not MOONPHASE.search(line):
                    continue
                self.assertTrue(
                    any(token in line for token in ALLOWED_UPSTREAM),
                    f"{path}:{line_number} mentions MoonPhase outside a technical reference",
                )

    def test_readme_and_docs_state_what_orbitly_is(self) -> None:
        for relative in ("README.md", "orbitly/DOCS.md"):
            text = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("https://getorbitly.app", text)
            self.assertIn("almost live", text.lower())
            self.assertIn("ad-free", text.lower())
            self.assertRegex(text.lower(), r"no account")
            self.assertIn("examples/dashboard-cards.yaml", text)
            self.assertIn("examples/example-automations.yaml", text)
            self.assertIn("https://my.home-assistant.io/redirect/supervisor_add_addon_repository/", text)

    def test_artwork_dimensions(self) -> None:
        self.assertEqual(_png_size(ROOT / "orbitly" / "icon.png"), (512, 512))
        self.assertEqual(_png_size(ROOT / "orbitly" / "logo.png"), (1200, 400))


def _png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        signature = handle.read(8)
        self_check = signature == b"\x89PNG\r\n\x1a\n"
        if not self_check:
            raise AssertionError(f"{path} is not a PNG")
        handle.read(4)
        chunk = handle.read(4)
        if chunk != b"IHDR":
            raise AssertionError(f"{path} is missing IHDR")
        width, height = struct.unpack(">II", handle.read(8))
    return width, height


if __name__ == "__main__":
    unittest.main()
