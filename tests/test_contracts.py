from __future__ import annotations

import ast
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.build_codex_marketplace import build_codex_marketplace
from scripts.validate import validate_repository


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "expskill"
EXPECTED_SKILLS = {
    "autonomous-run",
    "book-to-vault",
    "grill-me",
    "proposals",
    "roast",
    "roast-loop",
    "unslop",
}
PLUGIN_INTERFACE_FIELDS = {
    "displayName",
    "shortDescription",
    "longDescription",
    "developerName",
    "category",
    "capabilities",
    "defaultPrompt",
}
PUBLIC_SKILL_TOKENS = {f"${name}" for name in EXPECTED_SKILLS}


def _parse_yaml_scalar(raw_value: str) -> object:
    if raw_value == "true":
        return True
    if raw_value == "false":
        return False
    if len(raw_value) >= 2 and raw_value[0] == raw_value[-1] and raw_value[0] in {'"', "'"}:
        return ast.literal_eval(raw_value)
    return raw_value


def _parse_yaml_mapping(contents: str) -> dict[str, object]:
    result: dict[str, object] = {}
    stack: list[tuple[int, dict[str, object]]] = [(-1, result)]
    for line in contents.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indentation = len(line) - len(line.lstrip(" "))
        key, separator, raw_value = line.strip().partition(":")
        if not separator or not key:
            raise ValueError(f"unsupported YAML line: {line!r}")
        while stack[-1][0] >= indentation:
            stack.pop()
        parent = stack[-1][1]
        if raw_value.strip():
            parent[key] = _parse_yaml_scalar(raw_value.strip())
            continue
        child: dict[str, object] = {}
        parent[key] = child
        stack.append((indentation, child))
    return result


class ContractTests(unittest.TestCase):
    def copy_repository(self) -> Path:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        temporary = Path(temporary_directory.name)
        if (ROOT / ".agents").is_dir():
            shutil.copytree(ROOT / ".agents", temporary / ".agents")
        shutil.copytree(ROOT / "plugins", temporary / "plugins")
        shutil.copytree(ROOT / "scripts", temporary / "scripts")
        shutil.copy2(ROOT / "README.md", temporary / "README.md")
        return temporary

    def load_manifest(self, root: Path) -> dict[str, object]:
        return json.loads(
            (root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json").read_text(
                encoding="utf-8"
            )
        )

    def load_marketplace(self, root: Path) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as temporary:
            output = build_codex_marketplace(root, Path(temporary) / "marketplace")
            return json.loads(
                (output / ".agents" / "plugins" / "marketplace.json").read_text(
                    encoding="utf-8"
                )
            )

    def test_repository_contract_is_valid(self) -> None:
        self.assertEqual(validate_repository(ROOT), ())

    def test_legacy_project_identity_is_rejected(self) -> None:
        legacy_markers = (
            "-".join(("codex", "dev", "flow")),
            "$use-" + "expand",
            "dev" + "flow-review",
        )
        for marker in legacy_markers:
            with self.subTest(marker=marker):
                root = self.copy_repository()
                readme = root / "README.md"
                readme.write_text(
                    readme.read_text(encoding="utf-8") + f"\nLegacy marker: {marker}\n",
                    encoding="utf-8",
                )
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(
                    any("legacy project identity" in error.lower() for error in errors),
                    errors,
                )

    def test_missing_skills_directory_is_rejected(self) -> None:
        root = self.copy_repository()
        skills_path = root / "plugins" / "expskill" / "content" / "skills"
        shutil.rmtree(skills_path)
        errors = validate_repository(root, include_opencode=False)
        self.assertIn(f"skills directory is missing: {skills_path}", errors)

    def test_skills_file_is_rejected(self) -> None:
        root = self.copy_repository()
        skills_path = root / "plugins" / "expskill" / "content" / "skills"
        shutil.rmtree(skills_path, ignore_errors=True)
        skills_path.write_text("not a directory\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertIn(f"skills path must be a directory: {skills_path}", errors)

    def test_missing_required_skill_is_rejected(self) -> None:
        root = self.copy_repository()
        missing = root / "plugins" / "expskill" / "content" / "skills" / "grill-me"
        self.assertTrue(missing.is_dir(), missing)
        if not missing.is_dir():
            return
        shutil.rmtree(missing)
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("grill-me" in error and "missing" in error for error in errors))

    def test_unexpected_skill_is_rejected(self) -> None:
        root = self.copy_repository()
        unexpected = root / "plugins" / "expskill" / "content" / "skills" / "surprise"
        unexpected.mkdir()
        (unexpected / "SKILL.md").write_text(
            "---\nname: surprise\ndescription: Unexpected skill\n---\n\nBody.\n",
            encoding="utf-8",
        )
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("surprise" in error and "unexpected" in error for error in errors))

    def test_required_skill_file_is_rejected(self) -> None:
        root = self.copy_repository()
        skill_path = root / "plugins" / "expskill" / "content" / "skills" / "grill-me"
        self.assertTrue(skill_path.is_dir(), skill_path)
        if not skill_path.is_dir():
            return
        shutil.rmtree(skill_path)
        skill_path.write_text("not a directory\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("grill-me" in error and "directory" in error for error in errors))

    def test_required_skill_without_skill_markdown_is_rejected(self) -> None:
        root = self.copy_repository()
        skill_path = root / "plugins" / "expskill" / "content" / "skills" / "grill-me"
        self.assertTrue(skill_path.is_dir(), skill_path)
        if not skill_path.is_dir():
            return
        (skill_path / "SKILL.md").unlink()
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("grill-me" in error and "SKILL.md" in error for error in errors))

    def test_plugin_and_marketplace_identities_are_exact(self) -> None:
        manifest = self.load_manifest(ROOT)
        marketplace = self.load_marketplace(ROOT)
        self.assertEqual(manifest["name"], "expskill")
        self.assertEqual(manifest["version"].split("+", 1)[0], "0.1.17")
        self.assertEqual(manifest["repository"], "https://github.com/g-imhoff/expskill")
        self.assertEqual(manifest["skills"], "./content/skills/")
        self.assertEqual(manifest["interface"]["category"], "Developer Tools")
        self.assertEqual(marketplace["name"], "expskill")
        self.assertEqual(marketplace["plugins"][0]["name"], "expskill")
        self.assertEqual(marketplace["plugins"][0]["source"]["path"], "./plugins/expskill")
        self.assertEqual(marketplace["plugins"][0]["category"], "Developer Tools")

    def test_plugin_metadata_describes_the_actual_standalone_skill_surface(self) -> None:
        manifest = self.load_manifest(ROOT)
        description = manifest.get("description")
        self.assertIsInstance(description, str)
        self.assertLessEqual(len(str(description)), 120)
        self.assertEqual(manifest.get("author"), {"name": "g-imhoff"})

        interface = manifest.get("interface")
        self.assertIsInstance(interface, dict)
        if not isinstance(interface, dict):
            return
        self.assertEqual(set(interface), PLUGIN_INTERFACE_FIELDS)
        self.assertEqual(interface.get("displayName"), "ExpSkill")
        self.assertEqual(interface.get("developerName"), "g-imhoff")
        self.assertEqual(interface.get("category"), "Developer Tools")
        self.assertEqual(interface.get("capabilities"), [])
        self.assertLessEqual(len(str(interface.get("shortDescription"))), 80)
        long_description = str(interface.get("longDescription"))
        self.assertLessEqual(len(long_description), 320)
        for token in PUBLIC_SKILL_TOKENS:
            self.assertIn(token, long_description)
        self.assertLessEqual(len(str(interface.get("defaultPrompt"))), 160)

        mutations = (
            ("description", None, " "),
            ("description", None, "x" * 121),
            ("author", None, {"name": "Local developer"}),
            ("interface", "displayName", "Other Flow"),
            ("interface", "shortDescription", " "),
            ("interface", "shortDescription", "x" * 81),
            ("interface", "longDescription", " "),
            ("interface", "longDescription", "x" * 321),
            ("interface", "developerName", "Local developer"),
            ("interface", "category", "Other"),
            ("interface", "capabilities", ["undeclared"]),
            ("interface", "defaultPrompt", " "),
            ("interface", "defaultPrompt", "x" * 161),
        )
        for section, field, replacement in mutations:
            with self.subTest(section=section, field=field):
                root = self.copy_repository()
                path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                if field is None:
                    payload[section] = replacement
                else:
                    payload[section][field] = replacement
                path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(
                    any(section in error and (field is None or field in error) for error in errors),
                    errors,
                )

        for field in sorted(PLUGIN_INTERFACE_FIELDS):
            with self.subTest(missing_field=field):
                root = self.copy_repository()
                path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                payload["interface"].pop(field)
                path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(any("interface" in error and field in error for error in errors), errors)

        wrong_types = {
            "displayName": [],
            "shortDescription": [],
            "longDescription": [],
            "developerName": [],
            "category": [],
            "capabilities": {},
            "defaultPrompt": [],
        }
        for field, replacement in wrong_types.items():
            with self.subTest(wrong_type=field):
                root = self.copy_repository()
                path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                payload["interface"][field] = replacement
                path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(any("interface" in error and field in error for error in errors), errors)

        for token in sorted(PUBLIC_SKILL_TOKENS):
            with self.subTest(missing_token=token):
                root = self.copy_repository()
                path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                payload["interface"]["longDescription"] = payload["interface"]["longDescription"].replace(
                    token, token.removeprefix("$"),
                )
                path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(
                    any("longDescription" in error and token in error for error in errors),
                    errors,
                )

        root = self.copy_repository()
        path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["interface"]["unexpected"] = True
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("interface" in error and "unexpected" in error for error in errors), errors)

    def test_root_readme_is_a_required_nonempty_regular_file(self) -> None:
        """Regression: validation cannot silently skip the repository's public contract."""

        expected_fragments = {
            "missing": ("readme", "missing"),
            "empty": ("readme", "non-empty regular file"),
            "directory": ("readme", "regular file"),
            "symlink": ("readme", "symlink"),
            "invalid-utf8": ("readme", "utf-8 text"),
        }
        for mutation, fragments in expected_fragments.items():
            with self.subTest(mutation=mutation):
                root = self.copy_repository()
                readme = root / "README.md"
                if mutation == "missing":
                    readme.unlink()
                elif mutation == "empty":
                    readme.write_bytes(b"")
                elif mutation == "directory":
                    readme.unlink()
                    readme.mkdir()
                elif mutation == "symlink":
                    outside = root / "outside-readme.md"
                    outside.write_text("outside\n", encoding="utf-8")
                    readme.unlink()
                    readme.symlink_to(outside)
                else:
                    readme.write_bytes(b"\xff\xfe")
                try:
                    errors = tuple(error.lower() for error in validate_repository(root, include_opencode=False))
                except UnicodeError as error:
                    self.fail(f"README mutation {mutation} leaked a decode exception: {error}")
                self.assertTrue(
                    any(all(fragment in error for fragment in fragments) for error in errors),
                    f"README mutation {mutation} escaped its required-file check: {errors}",
                )

    def test_codex_cachebuster_versions_are_valid(self) -> None:
        for version in ("0.1.17", "0.1.17+codex.cache-1", "0.1.17+codex.a.b-2"):
            with self.subTest(version=version):
                root = self.copy_repository()
                manifest_path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["version"] = version
                manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
                self.assertEqual(validate_repository(root, include_opencode=False), ())

    def test_invalid_codex_cachebuster_versions_are_rejected(self) -> None:
        invalid_versions = (
            "0.1.3",
            "0.1.17+other.cache",
            "0.1.17+codex.",
            "0.1.17+codex.a..b",
            "0.1.17+codex.a b",
            "0.1.17+codex.a/b",
            "0.1.17+codex.a_b",
        )
        for version in invalid_versions:
            with self.subTest(version=version):
                root = self.copy_repository()
                manifest_path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["version"] = version
                manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(any("version" in error for error in errors))

    def test_manifest_has_no_unsupported_runtime_dependencies(self) -> None:
        manifest = self.load_manifest(ROOT)
        self.assertEqual(manifest.get("hooks"), "./codex/hooks/hooks.json")
        self.assertNotIn("mcpServers", manifest)
        self.assertNotIn("apps", manifest)
        self.assertNotIn("icons", manifest)
        self.assertNotIn("authentication", manifest)

    def test_validator_rejects_banned_punctuation_in_any_skill_owned_text(self) -> None:
        for character, label in (("\N{EM DASH}", "em dash"), (";", "semicolon")):
            for surface in ("public", "repository-local"):
                with self.subTest(character=label, surface=surface):
                    root = self.copy_repository()
                    if surface == "public":
                        path = (
                            root
                            / "plugins"
                            / "expskill"
                            / "content"
                            / "skills"
                            / "unslop"
                            / "SKILL.md"
                        )
                        contents = path.read_text(encoding="utf-8")
                    else:
                        path = root / ".agents" / "skills" / "punctuation-probe" / "SKILL.md"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        contents = (
                            "---\n"
                            "name: punctuation-probe\n"
                            "description: Exercise repository-local punctuation validation\n"
                            "---\n"
                        )
                    path.write_text(
                        contents + f"\nBanned {character} mark.\n",
                        encoding="utf-8",
                    )
                    errors = validate_repository(root, include_opencode=False)
                    relative = path.relative_to(root).as_posix()
                    self.assertTrue(
                        any(label in error.lower() and relative in error for error in errors),
                        errors,
                    )

    def test_validator_rejects_missing_or_tampered_unslop_hook(self) -> None:
        for mutation in (
            "missing-config",
            "tampered-command",
            "missing-script",
            "tampered-script",
            "extra-source",
        ):
            with self.subTest(mutation=mutation):
                root = self.copy_repository()
                hook_root = root / "plugins" / "expskill" / "codex" / "hooks"
                if mutation == "missing-config":
                    (hook_root / "hooks.json").unlink()
                elif mutation == "tampered-command":
                    path = hook_root / "hooks.json"
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    payload["hooks"]["SessionStart"][0]["hooks"][0]["command"] = "true"
                    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                elif mutation == "missing-script":
                    (hook_root / "inject_unslop.py").unlink()
                elif mutation == "tampered-script":
                    path = hook_root / "inject_unslop.py"
                    path.write_text(
                        path.read_text(encoding="utf-8").replace(
                            '"additionalContext"',
                            '"wrongContext"',
                            1,
                        ),
                        encoding="utf-8",
                    )
                else:
                    (hook_root / "surprise.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
                errors = validate_repository(root, include_opencode=False)
                self.assertTrue(any("hook" in error.lower() for error in errors), errors)

    def test_validator_rejects_tampered_pinned_upstream_source(self) -> None:
        root = self.copy_repository()
        path = (
            root
            / "plugins"
            / "expskill"
            / "content"
            / "third-party"
            / "sources"
            / "pstack"
            / "unslop"
            / "SKILL.md"
        )
        path.write_text(path.read_text(encoding="utf-8") + "\nTampered.\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("upstream" in error.lower() and "digest" in error.lower() for error in errors), errors)

    def test_duplicate_skill_name_is_rejected(self) -> None:
        root = self.copy_repository()
        skills_root = root / "plugins" / "expskill" / "content" / "skills"
        for directory in (skills_root / "first", skills_root / "second"):
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_text(
                "---\nname: duplicate-skill\ndescription: A test skill\n---\n\nBody.\n",
                encoding="utf-8",
            )
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("duplicate-skill" in error and "duplicate" in error for error in errors))

    def test_invalid_manifest_path_is_rejected(self) -> None:
        root = self.copy_repository()
        manifest_path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["skills"] = "./missing-skills/"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("skills" in error and "path" in error for error in errors))

    def test_placeholder_text_is_rejected(self) -> None:
        root = self.copy_repository()
        path = root / "plugins" / "expskill" / "content" / "skills" / "roast" / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n# [TODO: remove this]\n", encoding="utf-8")
        errors = validate_repository(root, include_opencode=False)
        self.assertTrue(any("placeholder" in error.lower() or "todo" in error.lower() for error in errors))

    def test_validation_aggregates_independent_errors(self) -> None:
        root = self.copy_repository()
        manifest_path = root / "plugins" / "expskill" / ".codex-plugin" / "plugin.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["interface"]["category"] = "Other"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(root / "plugins" / "expskill" / "content" / "skills" / "grill-me")
        errors = validate_repository(root, include_opencode=False)
        self.assertGreaterEqual(len(errors), 2)
        self.assertTrue(any("category" in error for error in errors))
        self.assertTrue(any("grill-me" in error for error in errors))

    def test_public_skill_metadata_has_exact_invocation_contract(self) -> None:
        for name in sorted(EXPECTED_SKILLS):
            with self.subTest(skill=name):
                metadata_path = (
                    PLUGIN_ROOT
                    / "codex"
                    / "skill-adapters"
                    / name
                    / "agents"
                    / "openai.yaml"
                )
                self.assertTrue(metadata_path.is_file(), metadata_path)
                if not metadata_path.is_file():
                    continue
                metadata = _parse_yaml_mapping(
                    metadata_path.read_text(encoding="utf-8")
                )
                self.assertEqual(set(metadata), {"interface", "policy"})
                self.assertEqual(
                    set(metadata["interface"]),
                    {"display_name", "short_description", "default_prompt"},
                )
                self.assertEqual(set(metadata["policy"]), {"allow_implicit_invocation"})
                self.assertIs(metadata["policy"]["allow_implicit_invocation"], False)
                self.assertIn(f"${name}", str(metadata["interface"]["default_prompt"]))


if __name__ == "__main__":
    unittest.main()
