import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge import __version__
from bridge.const import VERSION

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "orbitly" / "config.yaml"
PUBLISH_WORKFLOW = ROOT / ".github" / "workflows" / "publish-image.yaml"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
IMAGE = "ghcr.io/jamieharwood/orbitly-ha-{arch}"  # // pragma: allowlist secret
SOURCE = "https://github.com/jamieharwood/orbitly-home-assistant"  # // pragma: allowlist secret
REDIRECT = (
    "https://my.home-assistant.io/redirect/supervisor_add_addon_repository/"
    "?repository_url=https%3A%2F%2Fgithub.com%2Fjamieharwood%2Forbitly-home-assistant"  # // pragma: allowlist secret
)
BADGE = "https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg"
PLATFORMS = {"amd64": "linux/amd64", "aarch64": "linux/aarch64"}


class PublishImageTests(unittest.TestCase):
    def test_config_image_and_version(self) -> None:
        config = _load(CONFIG_PATH)
        self.assertEqual(config["image"], IMAGE)
        self.assertEqual(str(config["version"]), "1.0.2")
        self.assertEqual(set(config["arch"]), set(PLATFORMS))
        self.assertEqual(VERSION, "1.0.2")
        self.assertEqual(__version__, "1.0.2")

    def test_publish_workflow_yaml_matches_config_image(self) -> None:
        text = PUBLISH_WORKFLOW.read_text(encoding="utf-8")
        workflow = _load(PUBLISH_WORKFLOW)
        self.assertIsInstance(workflow, dict)
        triggers = _triggers(workflow)
        self.assertEqual(triggers["push"]["branches"], ["main"])
        self.assertEqual(
            triggers["push"]["paths"],
            ["orbitly/**", ".github/workflows/publish-image.yaml"],
        )
        self.assertEqual(triggers["release"]["types"], ["published"])
        self.assertIn("workflow_dispatch", triggers)
        self.assertNotIn("pull_request", triggers)
        self.assertEqual(workflow["permissions"]["contents"], "read")
        self.assertEqual(workflow["permissions"]["packages"], "write")

        publish = workflow["jobs"]["publish"]
        rows = publish["strategy"]["matrix"]["include"]
        self.assertEqual({row["arch"]: row["platform"] for row in rows}, PLATFORMS)
        steps = publish["steps"]
        self.assertIn(f'expected = "{IMAGE}"', text)
        self.assertIn(f'source = "{SOURCE}"', text)
        self.assertIn("orbitly/config.yaml", text)
        self.assertIn('concrete = expected.replace("{arch}", arch)', text)
        self.assertIn('version_tag = f"{concrete}:{version}"', text)
        self.assertIn('latest_tag = f"{concrete}:latest"', text)
        self.assertIn('f"org.opencontainers.image.source={source}"', text)
        version_step = next(step for step in steps if step.get("id") == "version")
        self.assertEqual(version_step["env"]["ARCH"], "${{ matrix.arch }}")

        login = _step(steps, "docker/login-action")
        self.assertEqual(login["with"]["registry"], "ghcr.io")
        self.assertEqual(login["with"]["password"], "${{ secrets.GITHUB_TOKEN }}")
        build = _step(steps, "docker/build-push-action")
        self.assertIs(build["with"]["push"], True)
        self.assertEqual(build["with"]["platforms"], "${{ matrix.platform }}")
        self.assertEqual(build["with"]["tags"], "${{ steps.version.outputs.tags }}")
        self.assertEqual(build["with"]["labels"], "${{ steps.version.outputs.labels }}")
        self.assertIs(build["with"]["provenance"], False)
        uses = [str(step.get("uses", "")) for step in steps]
        self.assertTrue(any(item.startswith("docker/setup-qemu-action@") for item in uses))
        self.assertTrue(any(item.startswith("docker/setup-buildx-action@") for item in uses))
        self.assertTrue(any(item.startswith("docker/login-action@") for item in uses))
        self.assertTrue(any(item.startswith("docker/build-push-action@") for item in uses))

    def test_pull_request_workflow_does_not_push(self) -> None:
        workflow = _load(CI_WORKFLOW)
        triggers = _triggers(workflow)
        self.assertIn("pull_request", triggers)
        self.assertIn("push", triggers)
        image_job = workflow["jobs"]["image"]
        build = _step(image_job["steps"], "docker/build-push-action")
        self.assertIs(build["with"]["push"], False)
        self.assertNotIn("tags", build["with"])
        self.assertNotIn("ghcr.io", yaml.dump(image_job))
        self.assertNotIn("docker/login-action", CI_WORKFLOW.read_text(encoding="utf-8"))

    def test_workflow_files_are_valid_yaml(self) -> None:
        paths = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
        self.assertIn(PUBLISH_WORKFLOW, paths)
        self.assertIn(CI_WORKFLOW, paths)
        for path in paths:
            with self.subTest(path=path.name):
                self.assertIsInstance(_load(path), dict)

    def test_changelog_records_prebuilt_images(self) -> None:
        text = (ROOT / "orbitly" / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(text.index("## 1.0.2"), text.index("## 1.0.1"))
        self.assertLess(text.index("## 1.0.1"), text.index("## 1.0.0"))
        self.assertIn("5 years", text.split("## 1.0.1", 1)[0])
        section = text.split("## 1.0.0", 1)[0]
        self.assertIn(IMAGE.replace("{arch}", "amd64"), section)
        self.assertIn(IMAGE.replace("{arch}", "aarch64"), section)
        self.assertIn("near-instant", section)

    def test_readme_has_my_home_assistant_badge_and_public_package_note(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        docs = (ROOT / "orbitly" / "DOCS.md").read_text(encoding="utf-8")
        for text in (readme, docs):
            self.assertIn(BADGE, text)
            self.assertIn(REDIRECT, text)
            self.assertIn("orbitly-ha-amd64", text)
            self.assertIn("orbitly-ha-aarch64", text)
            self.assertIn("Public visibility", text)
            self.assertIn("GitHub Packages", text)
            self.assertIn(IMAGE, text)


def _load(path: Path) -> dict:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise AssertionError(f"{path} did not parse as a YAML mapping")
    return loaded


def _triggers(workflow: dict) -> dict:
    if "on" in workflow:
        triggers = workflow["on"]
    elif True in workflow:
        triggers = workflow[True]
    else:
        raise AssertionError("workflow is missing an on: trigger")
    if not isinstance(triggers, dict):
        raise AssertionError("workflow on: trigger is not a mapping")
    return triggers


def _step(steps: list, action: str) -> dict:
    for step in steps:
        if action in str(step.get("uses", "")):
            return step
    raise AssertionError(f"missing step {action}")


if __name__ == "__main__":
    unittest.main()
