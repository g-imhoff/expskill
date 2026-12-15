from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.build_antigravity_package import build_antigravity_package
from scripts.render_opencode import skill_inventory
from scripts.validate import _parse_frontmatter, validate_repository
from tests.build_cache import shared_artifact


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "expskill"
ANTIGRAVITY_ROOT = PLUGIN_ROOT / "antigravity"


class AntigravityContractTests(unittest.TestCase):
    def copy_repository(self, *, include_git: bool = True) -> Path:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        temporary = Path(temporary_directory.name)
        ignored = ["__pycache__", "*.pyc", "*.pyo", ".testbin"]
        if not include_git:
            ignored.append(".git")
        shutil.copytree(
            ROOT,
            temporary / "repo",
            ignore=shutil.ignore_patterns(*ignored),
        )
        return temporary / "repo"

    def build_artifact(self, root: Path) -> tuple[tempfile.TemporaryDirectory[str] | None, Path]:
        if Path(root).resolve() == ROOT.resolve():
            return None, shared_artifact("antigravity")
        temporary = tempfile.TemporaryDirectory()
        artifact = Path(temporary.name) / "artifact"
        build_antigravity_package(root, artifact)
        self.addCleanup(temporary.cleanup)
        return temporary, artifact

    def test_no_antigravity_contract_error_on_valid_repository(self) -> None:
        errors = validate_repository(ROOT)
        self.assertFalse([error for error in errors if "antigravity" in error], errors)

    def test_default_validation_rejects_missing_whole_source_surface(self) -> None:
        root = self.copy_repository()
        shutil.rmtree(root / "plugins" / "expskill" / "antigravity")
        errors = validate_repository(root)
        self.assertTrue(
            any("antigravity package directory is missing" in error for error in errors),
            errors,
        )

    def test_artifact_contains_regular_dynamic_shared_skill_inventory(self) -> None:
        _temporary, artifact = self.build_artifact(ROOT)
        names = skill_inventory(ROOT)
        skills = artifact / "skills"
        self.assertEqual(sorted(path.name for path in skills.iterdir()), list(names))
        for name in names:
            source = PLUGIN_ROOT / "content" / "skills" / name / "SKILL.md"
            exposed = skills / name / "SKILL.md"
            self.assertFalse(exposed.is_symlink())
            self.assertEqual(exposed.read_bytes(), source.read_bytes())

    def test_every_shared_skill_preserves_canonical_frontmatter(self) -> None:
        for name in skill_inventory(ROOT):
            with self.subTest(skill=name):
                contents = (PLUGIN_ROOT / "content" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                errors: list[str] = []
                frontmatter = _parse_frontmatter(contents, name, errors)
                self.assertEqual(errors, [])
                assert frontmatter is not None
                self.assertEqual(frontmatter.get("name"), name)

    def test_manifest_matches_antigravity_plugin_schema_and_base_version(self) -> None:
        manifest = json.loads((ANTIGRAVITY_ROOT / "plugin.json").read_text(encoding="utf-8"))
        codex_manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            manifest["$schema"],
            "https://antigravity.google/schemas/v1/plugin.json",
        )
        self.assertEqual(manifest["name"], "expskill")
        self.assertEqual(manifest["displayName"], "ExpSkill")
        self.assertEqual(manifest["version"], str(codex_manifest["version"]).split("+")[0])
        self.assertEqual(manifest["license"], "MIT")

    def test_hooks_wire_session_start_with_relative_commands(self) -> None:
        hooks = json.loads((ANTIGRAVITY_ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(set(hooks), {"expskill-runtime"})
        group = hooks["expskill-runtime"]
        self.assertEqual(set(group), {"SessionStart"})
        handlers = group["SessionStart"]
        self.assertEqual(len(handlers), 2)
        commands = [handler["command"] for handler in handlers]
        for handler in handlers:
            self.assertEqual(handler.get("type"), "command")
            self.assertIn("./hooks/", handler["command"])
            self.assertNotIn("${PLUGIN_ROOT}", handler["command"])
        self.assertTrue(any("inject_authoring.py" in command for command in commands))
        self.assertTrue(any("inject_unslop.py" in command for command in commands))

    def test_hook_scripts_execute_documented_envelope_behavior(self) -> None:
        unslop_policy = json.loads(
            (PLUGIN_ROOT / "content" / "policies" / "unslop-runtime.json").read_text(encoding="utf-8")
        )
        authoring_policy = json.loads(
            (PLUGIN_ROOT / "content" / "policies" / "authoring-runtime.json").read_text(encoding="utf-8")
        )
        expected = {
            "inject_authoring.py": authoring_policy["instructions"],
            "inject_unslop.py": unslop_policy["scope"],
        }
        environment = dict(os.environ)
        environment["PLUGIN_ROOT"] = str(PLUGIN_ROOT)
        for script, expected_message in expected.items():
            with self.subTest(script=script, event="SessionStart"):
                result = subprocess.run(
                    [sys.executable, str(ANTIGRAVITY_ROOT / "hooks" / script)],
                    input=json.dumps({"hookEventName": "SessionStart", "conversationId": "c1"}),
                    text=True,
                    capture_output=True,
                    env=environment,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertEqual(
                    output,
                    {"injectSteps": [{"systemMessage": {"systemMessage": expected_message}}]},
                )
            with self.subTest(script=script, event="non-matching"):
                result = subprocess.run(
                    [sys.executable, str(ANTIGRAVITY_ROOT / "hooks" / script)],
                    input=json.dumps({"hookEventName": "PreToolUse"}),
                    text=True,
                    capture_output=True,
                    env=environment,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")

        root = self.copy_repository()
        plugin = root / "plugins" / "expskill"
        oversized_environment = dict(os.environ)
        oversized_environment["PLUGIN_ROOT"] = str(plugin)
        cases = (
            (
                "inject_authoring.py",
                plugin / "content" / "policies" / "authoring-runtime.json",
                {"schema_version": "authoring-runtime.v1", "instructions": "x" * 1001},
            ),
            (
                "inject_unslop.py",
                plugin / "content" / "policies" / "unslop-runtime.json",
                {
                    "schema_version": "unslop-runtime.v1",
                    "scope": "x" * 5001,
                    "compaction_reminder": "reminder",
                },
            ),
        )
        for script, policy_path, payload in cases:
            with self.subTest(script=script, event="oversized"):
                policy_path.write_text(json.dumps(payload), encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(root / "plugins" / "expskill" / "antigravity" / "hooks" / script)],
                    input=json.dumps({"hookEventName": "SessionStart"}),
                    text=True,
                    capture_output=True,
                    env=oversized_environment,
                    check=False,
                )
                self.assertEqual(result.returncode, 1, result.stderr)

    def test_validation_does_not_require_checked_in_generated_mirrors(self) -> None:
        self.assertEqual(validate_repository(ROOT), ())
        self.assertFalse((ANTIGRAVITY_ROOT / "skills").exists())

    def test_validation_rejects_hooks_missing_session_start(self) -> None:
        root = self.copy_repository()
        hooks_path = root / "plugins" / "expskill" / "antigravity" / "hooks.json"
        hooks_path.write_text(json.dumps({"expskill-runtime": {}}), encoding="utf-8")
        errors = validate_repository(root)
        self.assertTrue(any("antigravity hooks" in error for error in errors), errors)

    def test_source_mutation_changes_fresh_artifact_only(self) -> None:
        root = self.copy_repository()
        skill = root / "plugins" / "expskill" / "content" / "skills" / "unslop" / "SKILL.md"
        skill.write_text(
            skill.read_text(encoding="utf-8") + "\nChanged skill marker\n",
            encoding="utf-8",
        )
        _temporary, artifact = self.build_artifact(root)
        self.assertIn(
            "Changed skill marker",
            (artifact / "skills" / "unslop" / "SKILL.md").read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
