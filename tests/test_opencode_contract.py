from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.build_opencode_package import BuildError, build_opencode_package
from scripts.render_opencode import (
    OPENCODE_DESCRIPTION_MAX_LENGTH,
    skill_inventory,
)
from scripts.validate import _parse_frontmatter, _parse_overlay_frontmatter, validate_repository


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "expskill"


class OpencodeContractTests(unittest.TestCase):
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

    def build_artifact(self, root: Path) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        temporary = tempfile.TemporaryDirectory()
        artifact = Path(temporary.name) / "artifact"
        build_opencode_package(root, artifact)
        self.addCleanup(temporary.cleanup)
        return temporary, artifact

    def test_default_validation_rejects_missing_whole_source_surfaces(self) -> None:
        for surface, expected_error in (
            ("plugins", "plugin directory is missing"),
            ("plugins/expskill/opencode", "opencode package directory is missing"),
        ):
            with self.subTest(surface=surface):
                root = self.copy_repository()
                shutil.rmtree(root / surface)
                errors = validate_repository(root)
                self.assertTrue(
                    any(expected_error in error for error in errors),
                    errors,
                )

    def test_default_validation_rejects_missing_opencode_in_non_git_export(self) -> None:
        root = self.copy_repository(include_git=False)
        shutil.rmtree(root / "plugins" / "expskill" / "opencode")
        errors = validate_repository(root)
        self.assertTrue(
            any("opencode package directory is missing" in error for error in errors),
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

    def test_every_command_routes_to_its_skill_and_catalog_description_is_bounded(self) -> None:
        _temporary, artifact = self.build_artifact(ROOT)
        catalog = json.loads((artifact / "catalog.json").read_text(encoding="utf-8"))
        for name in skill_inventory(ROOT):
            with self.subTest(command=name):
                contents = (artifact / "commands" / f"{name}.md").read_text(encoding="utf-8")
                errors: list[str] = []
                scalars = _parse_overlay_frontmatter(contents, f"command {name}", errors)
                self.assertEqual(errors, [])
                assert scalars is not None
                self.assertEqual(set(scalars), {"description"})
                description = scalars["description"]
                self.assertGreaterEqual(len(description), 1)
                self.assertLessEqual(len(description), OPENCODE_DESCRIPTION_MAX_LENGTH)
                self.assertEqual(description, catalog["commands"][name]["description"])
                for marker in (f"`{name}`", "skill tool", "$ARGUMENTS"):
                    self.assertIn(marker, contents)

    def test_new_skill_without_neutral_policy_is_rejected(self) -> None:
        root = self.copy_repository()
        skill = root / "plugins" / "expskill" / "content" / "skills" / "future-skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: future-skill\ndescription: Future skill.\n---\n\nFuture.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(BuildError, "policy inventory diverges"):
            self.build_artifact(root)

    def test_package_version_matches_codex_base_version(self) -> None:
        package = json.loads((PLUGIN_ROOT / "opencode" / "package.json").read_text(encoding="utf-8"))
        manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(package["name"], "opencode-expskill")
        self.assertEqual(package["version"], str(manifest["version"]).split("+")[0])

    def test_validation_does_not_require_checked_in_generated_mirrors(self) -> None:
        self.assertEqual(validate_repository(ROOT), ())
        self.assertFalse((PLUGIN_ROOT / "opencode" / "commands").exists())

    def test_source_mutation_changes_fresh_artifact_only(self) -> None:
        root = self.copy_repository()
        skill = root / "plugins" / "expskill" / "content" / "skills" / "unslop" / "SKILL.md"
        skill.write_text(
            skill.read_text(encoding="utf-8").replace("\ndescription: ", "\ndescription: Changed skill marker. ", 1),
            encoding="utf-8",
        )
        _temporary, artifact = self.build_artifact(root)
        self.assertIn("Changed skill marker", (artifact / "commands" / "unslop.md").read_text(encoding="utf-8"))
        self.assertIn("Changed skill marker", (artifact / "catalog.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
