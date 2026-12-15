from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.build_hermes_package import build_hermes_package
from scripts.render_opencode import skill_inventory
from scripts.validate import _parse_frontmatter, validate_repository
from tests.build_cache import shared_artifact


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "expskill"


class HermesContractTests(unittest.TestCase):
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
            return None, shared_artifact("hermes")
        temporary = tempfile.TemporaryDirectory()
        artifact = Path(temporary.name) / "artifact"
        build_hermes_package(root, artifact)
        self.addCleanup(temporary.cleanup)
        return temporary, artifact

    def test_no_hermes_contract_error_on_valid_repository(self) -> None:
        errors = validate_repository(ROOT)
        self.assertFalse([error for error in errors if "hermes" in error], errors)

    def test_default_validation_rejects_missing_whole_source_surface(self) -> None:
        for surface, expected_error in (
            ("plugins/expskill/hermes", "hermes package directory is missing"),
        ):
            with self.subTest(surface=surface):
                root = self.copy_repository()
                shutil.rmtree(root / surface)
                errors = validate_repository(root)
                self.assertTrue(
                    any(expected_error in error for error in errors),
                    errors,
                )

    def test_artifact_contains_regular_dynamic_shared_skill_inventory(self) -> None:
        _temporary, artifact = self.build_artifact(ROOT)
        names = skill_inventory(ROOT)
        self.assertEqual(sorted(path.name for path in (artifact / "skills").iterdir()), list(names))
        for name in names:
            source = PLUGIN_ROOT / "content" / "skills" / name / "SKILL.md"
            exposed = artifact / "skills" / name / "SKILL.md"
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

    def test_manifest_matches_agent_plugins_v1_and_base_version(self) -> None:
        manifest = json.loads((PLUGIN_ROOT / "hermes" / "plugin.json").read_text(encoding="utf-8"))
        codex_manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            manifest["$schema"],
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        )
        self.assertEqual(manifest["name"], "expskill")
        self.assertEqual(manifest["version"], str(codex_manifest["version"]).split("+")[0])
        self.assertEqual(manifest["license"], "MIT")

    def test_validation_does_not_require_checked_in_generated_mirrors(self) -> None:
        self.assertEqual(validate_repository(ROOT), ())
        self.assertFalse((PLUGIN_ROOT / "hermes" / "skills").exists())

    def test_source_mutation_changes_fresh_artifact_only(self) -> None:
        root = self.copy_repository()
        skill = root / "plugins" / "expskill" / "content" / "skills" / "unslop" / "SKILL.md"
        skill.write_text(
            skill.read_text(encoding="utf-8") + "\nChanged skill marker\n",
            encoding="utf-8",
        )
        _temporary, artifact = self.build_artifact(root)
        self.assertIn("Changed skill marker", (artifact / "skills" / "unslop" / "SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
