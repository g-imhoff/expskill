from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# Validation is a read-only contract check; do not leave import caches in the
# checkout while exercising the temporary renderer/builder artifact.
sys.dont_write_bytecode = True

try:
    from scripts.build_antigravity_package import BuildError as AntigravityBuildError
    from scripts.build_antigravity_package import build_antigravity_package
    from scripts.build_codex_marketplace import BuildError as CodexBuildError
    from scripts.build_codex_marketplace import build_codex_marketplace
    from scripts.build_claude_package import BuildError as ClaudeBuildError
    from scripts.build_claude_package import build_claude_package
    from scripts.build_claude_package import marketplace_manifest as claude_marketplace_manifest
    from scripts.build_hermes_package import BuildError as HermesBuildError
    from scripts.build_hermes_package import build_hermes_package
    from scripts.build_opencode_package import BuildError as OpencodeBuildError
    from scripts.build_opencode_package import build_opencode_package
    from scripts.artifact_contract import (
        ANTIGRAVITY_HOOK_SCRIPTS,
        ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION,
        ANTIGRAVITY_README_SOURCE,
        ARTIFACT_DIRECTORY_MODE,
        ARTIFACT_FILE_MODE,
        ARTIFACT_MTIME,
        CLAUDE_PROVENANCE_SCHEMA_VERSION,
        CODEX_PROVENANCE_SCHEMA_VERSION,
        COPY_FILES,
        COPY_LICENSES,
        COPY_TREES,
        HERMES_PLATFORM_FILES,
        HERMES_PROVENANCE_SCHEMA_VERSION,
        OPENCODE_README_SOURCE,
        PLATFORM_FILES,
        PLATFORM_PLUGIN_DIRECTORY,
        PLATFORM_PLUGIN_FILES,
        PLATFORM_SOURCE_FILES,
        PROVENANCE_SCHEMA_VERSION,
        antigravity_artifact_output_relative,
        antigravity_provenance,
        artifact_output_relative,
        canonical_provenance,
        claude_artifact_output_relative,
        claude_provenance,
        hermes_provenance,
    )
    from scripts.render_opencode import (
        OPENCODE_DESCRIPTION_MAX_LENGTH,
        RenderError,
        render_all,
        skill_inventory,
    )
except ModuleNotFoundError:
    from build_antigravity_package import BuildError as AntigravityBuildError
    from build_antigravity_package import build_antigravity_package
    from build_codex_marketplace import BuildError as CodexBuildError
    from build_codex_marketplace import build_codex_marketplace
    from build_claude_package import BuildError as ClaudeBuildError
    from build_claude_package import build_claude_package
    from build_claude_package import marketplace_manifest as claude_marketplace_manifest
    from build_hermes_package import BuildError as HermesBuildError
    from build_hermes_package import build_hermes_package
    from build_opencode_package import BuildError as OpencodeBuildError
    from build_opencode_package import build_opencode_package
    from artifact_contract import (
        ANTIGRAVITY_HOOK_SCRIPTS,
        ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION,
        ANTIGRAVITY_README_SOURCE,
        ARTIFACT_DIRECTORY_MODE,
        ARTIFACT_FILE_MODE,
        ARTIFACT_MTIME,
        CLAUDE_PROVENANCE_SCHEMA_VERSION,
        CODEX_PROVENANCE_SCHEMA_VERSION,
        COPY_FILES,
        COPY_LICENSES,
        COPY_TREES,
        HERMES_PLATFORM_FILES,
        HERMES_PROVENANCE_SCHEMA_VERSION,
        OPENCODE_README_SOURCE,
        PLATFORM_FILES,
        PLATFORM_PLUGIN_DIRECTORY,
        PLATFORM_PLUGIN_FILES,
        PLATFORM_SOURCE_FILES,
        PROVENANCE_SCHEMA_VERSION,
        antigravity_artifact_output_relative,
        antigravity_provenance,
        artifact_output_relative,
        canonical_provenance,
        claude_artifact_output_relative,
        claude_provenance,
        hermes_provenance,
    )
    from render_opencode import (
        OPENCODE_DESCRIPTION_MAX_LENGTH,
        RenderError,
        render_all,
        skill_inventory,
    )


MARKETPLACE_NAME = "expskill"
PLUGIN_NAME = "expskill"
PLUGIN_VERSION = "0.1.15"
PLUGIN_VERSION_PATTERN = re.compile(
    rf"{re.escape(PLUGIN_VERSION)}(?:\+codex\.[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z"
)
REPOSITORY_URL = "https://github.com/g-imhoff/expskill"
PLUGIN_CATEGORY = "Developer Tools"
SKILLS_PATH = "./content/skills/"
UNSLOP_RUNTIME_POLICY_PATH = "content/policies/unslop-runtime.json"
UNSLOP_SKILL_PATH = "content/skills/unslop/SKILL.md"
AUTHORING_RUNTIME_POLICY_PATH = "content/policies/authoring-runtime.json"
UNSLOP_HOOK_CONFIG_PATH = "codex/hooks/hooks.json"
UNSLOP_HOOK_SCRIPT_PATH = "codex/hooks/inject_unslop.py"
THIRD_PARTY_LOCK_PATH = "content/third-party/upstream-lock.json"
PLACEHOLDER = "[TODO:"
PLUGIN_AUTHOR_NAME = "g-imhoff"
LEGACY_PROJECT_IDENTITIES = (
    "-".join(("codex", "dev", "flow")),
    " ".join(("codex", "dev", "flow")),
    "_".join(("codex", "dev", "flow")),
    "use-" + "expand",
    "use_" + "expand",
    "dev" + "flow-",
)
PROJECT_IDENTITY_TEXT_SUFFIXES = {
    ".csv",
    ".json",
    ".md",
    ".py",
    ".sh",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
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
EXPECTED_SKILLS = {
    "autonomous-run",
    "book-to-vault",
    "grill-me",
    "proposals",
    "roast",
    "roast-loop",
    "unslop",
}
EXPECTED_THIRD_PARTY_SOURCES = {
    "pstack-unslop": {
        "repository": "https://github.com/cursor/plugins",
        "revision": "93b00b89ef425a9c1bac0d0b317dfc49c930ac99",
        "source_path": "pstack/skills/unslop/SKILL.md",
        "vendored_path": "sources/pstack/unslop/SKILL.md",
        "sha256": "2789ab80477b7e382292e4d7acca1057784df19713fffb74622ff0f83b2f3733",
        "license_path": "licenses/pstack-MIT.txt",
        "license_sha256": "bc957ca6bee02792566a1a028d105e02e247c6e77cf057061674273da77b200e",
    },
    "mattpocock-grill-me": {
        "repository": "https://github.com/mattpocock/skills",
        "revision": "3cca18b368ae95cdbdebbff572ccafa662551015",
        "source_path": "skills/productivity/grill-me/SKILL.md",
        "vendored_path": "sources/mattpocock/grill-me/SKILL.md",
        "sha256": "caaf8b8de1684f96e26b28f3c29189db5c89cce4b73e1c93d86164f66ef88637",
        "license_path": "licenses/mattpocock-skills-MIT.txt",
        "license_sha256": "0e7ac423bf2c6e223b7c5b156f8cf72da49d748e56a1641402c31f22ad07dbb5",
    },
    "mattpocock-grilling": {
        "repository": "https://github.com/mattpocock/skills",
        "revision": "3cca18b368ae95cdbdebbff572ccafa662551015",
        "source_path": "skills/productivity/grilling/SKILL.md",
        "vendored_path": "sources/mattpocock/grilling/SKILL.md",
        "sha256": "10ff989e7498b23b5acb49d5048f11dcd906757d2f79c5cdf8a00001381296f2",
        "license_path": "licenses/mattpocock-skills-MIT.txt",
        "license_sha256": "0e7ac423bf2c6e223b7c5b156f8cf72da49d748e56a1641402c31f22ad07dbb5",
    },
}

EXPECTED_UNSLOP_HOOKS = {
    "description": "Load Unslop and inject authoring instructions at conversation start and after compaction.",
    "hooks": {
        "SessionStart": [
            {
                "matcher": "^(startup|resume|clear|compact)$",
                "hooks": [
                    {
                        "type": "command",
                        "command": 'python3 "${PLUGIN_ROOT}/codex/hooks/inject_authoring.py"',
                        "timeout": 3,
                        "additionalContextLimit": 1000,
                    },
                    {
                        "type": "command",
                        "command": 'python3 "${PLUGIN_ROOT}/codex/hooks/inject_unslop.py"',
                        "timeout": 3,
                        "additionalContextLimit": 5000,
                    }
                ],
            }
        ]
    },
}


def _lstat(path: Path) -> os.stat_result | None:
    try:
        return os.lstat(path)
    except OSError:
        return None


def _is_symlink(path: Path) -> bool:
    metadata = _lstat(path)
    return metadata is not None and stat.S_ISLNK(metadata.st_mode)


def _symlink_component(root: Path, relative: str) -> Path | None:
    current = root
    if _is_symlink(current):
        return current
    for component in Path(relative).parts:
        current /= component
        if _is_symlink(current):
            return current
    return None


def _validate_plugin_root(plugin_root: Path, errors: list[str]) -> bool:
    if _is_symlink(plugin_root):
        errors.append(f"plugin root must not be a symlink: {plugin_root}")
        return False
    metadata = _lstat(plugin_root)
    if metadata is None:
        errors.append(f"plugin directory is missing: {plugin_root}")
        return False
    if not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"plugin root must be a directory: {plugin_root}")
        return False
    try:
        resolved = plugin_root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        errors.append(f"plugin root cannot be resolved: {plugin_root}: {error}")
        return False
    if resolved != plugin_root:
        errors.append(f"plugin root resolves outside its lexical path: {plugin_root}")
        return False
    return True


def _required_package_path(
    plugin_root: Path,
    relative: str,
    label: str,
    kind: str,
    errors: list[str],
    missing_label: str | None = None,
) -> Path | None:
    path = plugin_root / relative
    symlink = _symlink_component(plugin_root, relative)
    if symlink is not None:
        errors.append(f"{label} contains a symlink: {symlink}")
        return None
    try:
        canonical_root = plugin_root.resolve(strict=True)
        resolved = path.resolve(strict=False)
        resolved.relative_to(canonical_root)
    except ValueError:
        errors.append(f"{label} resolves outside the plugin root: {path}")
        return None
    except (OSError, RuntimeError) as error:
        errors.append(f"{label} cannot be resolved: {path}: {error}")
        return None
    metadata = _lstat(path)
    if metadata is None:
        errors.append(f"{missing_label or label} is missing: {path}")
        return None
    if kind == "directory" and not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"{label} must be a directory: {path}")
        return None
    if kind == "file" and not stat.S_ISREG(metadata.st_mode):
        errors.append(f"{label} must be a regular file: {path}")
        return None
    return path


def _required_nonempty_package_file(
    package_root: Path,
    relative: str,
    label: str,
    errors: list[str],
) -> Path | None:
    path = _required_package_path(
        package_root,
        relative,
        label,
        "file",
        errors,
    )
    if path is None:
        return None
    metadata = _lstat(path)
    if metadata is None or metadata.st_size == 0:
        errors.append(f"{label} must be a non-empty regular file: {path}")
        return None
    try:
        path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        errors.append(f"{label} must be readable UTF-8 text: {path}: {error}")
        return None
    return path


def _contains_exact_skill_token(contents: str, token: str) -> bool:
    return re.search(
        rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])",
        contents,
    ) is not None


def validate_repository(
    root: Path,
    *,
    include_opencode: bool = True,
    include_main: bool = True,
    include_hermes: bool = True,
    include_claude: bool = True,
    include_antigravity: bool = True,
) -> tuple[str, ...]:
    repository_root = Path(root).expanduser()
    try:
        repository_root = repository_root.resolve(strict=True)
    except (OSError, RuntimeError):
        repository_root = repository_root.resolve(strict=False)
    errors: list[str] = []
    if include_main:
        plugin_root = repository_root / "plugins" / PLUGIN_NAME
        if _validate_plugin_root(plugin_root, errors):
            manifest_path = _required_package_path(
                plugin_root,
                ".codex-plugin/plugin.json",
                "plugin manifest",
                "file",
                errors,
            )
            manifest = (
                _load_json_object(manifest_path, "plugin.json", errors)
                if manifest_path is not None
                else None
            )
            if manifest is not None:
                _validate_plugin_manifest(manifest, plugin_root, errors)

            _validate_codex_adapter(plugin_root, errors)
            _validate_runtime_source_boundary(repository_root, errors)
            _validate_codex_package(repository_root, errors)
            _validate_unslop_hook(plugin_root, errors)
            _validate_authoring_runtime(plugin_root, errors)
            _validate_third_party_sources(plugin_root, errors)
        _validate_public_readme(repository_root, errors)
        _validate_skill_punctuation(repository_root, errors)
        _validate_no_legacy_project_identity(repository_root, errors)
    if include_opencode:
        _validate_opencode_package(repository_root, errors)
    if include_hermes:
        _validate_hermes_package(repository_root, errors)
    if include_claude:
        _validate_claude_package(repository_root, errors)
    if include_antigravity:
        _validate_antigravity_package(repository_root, errors)
    return tuple(errors)


def _load_json_object(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    if not path.is_file():
        errors.append(f"{label} is missing: {path}")
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        errors.append(f"{label} could not be read: {error}")
        return None
    except json.JSONDecodeError as error:
        errors.append(f"{label} is not valid JSON: {error.msg}")
        return None
    if not isinstance(payload, dict):
        errors.append(f"{label} must contain a JSON object")
        return None
    _reject_placeholders(payload, label, errors)
    return payload


def _reject_placeholders(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, str):
        if PLACEHOLDER in value:
            errors.append(f"{path} contains a placeholder")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_placeholders(item, f"{path}[{index}]", errors)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_placeholders(item, f"{path}.{key}", errors)


def _validate_marketplace(
    marketplace: dict[str, Any], repository_root: Path, errors: list[str]
) -> None:
    if marketplace.get("name") != MARKETPLACE_NAME:
        errors.append(
            f"marketplace name must be {MARKETPLACE_NAME!r}, got {marketplace.get('name')!r}"
        )
    plugins = marketplace.get("plugins")
    if not isinstance(plugins, list):
        errors.append("marketplace plugins must be an array")
        return

    plugin_names: list[str] = []
    matching_entries: list[dict[str, Any]] = []
    for index, entry in enumerate(plugins):
        label = f"marketplace plugins[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} must be an object")
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{label}.name must be a non-empty string")
            continue
        plugin_names.append(name)
        if name != PLUGIN_NAME:
            continue
        matching_entries.append(entry)
        source = entry.get("source")
        if not isinstance(source, dict):
            errors.append(f"{label}.source must be an object")
        else:
            if source.get("source") != "local":
                errors.append(f"{label}.source.source must be 'local'")
            source_path = source.get("path")
            if source_path != "./plugins/expskill":
                errors.append(
                    f"{label}.source.path must be './plugins/expskill', got {source_path!r}"
                )
            elif not (repository_root / "plugins" / PLUGIN_NAME).is_dir():
                errors.append(f"{label}.source.path does not resolve to the plugin directory")
        policy = entry.get("policy")
        if not isinstance(policy, dict):
            errors.append(f"{label}.policy must be an object")
        else:
            if policy.get("installation") != "AVAILABLE":
                errors.append(f"{label}.policy.installation must be 'AVAILABLE'")
            if policy.get("authentication") != "ON_INSTALL":
                errors.append(f"{label}.policy.authentication must be 'ON_INSTALL'")
        if entry.get("category") != PLUGIN_CATEGORY:
            errors.append(f"{label}.category must be {PLUGIN_CATEGORY!r}")

    duplicates = sorted({name for name in plugin_names if plugin_names.count(name) > 1})
    for name in duplicates:
        errors.append(f"marketplace plugin name {name!r} is duplicated")
    if not matching_entries:
        errors.append("marketplace is missing plugin 'expskill'")
    elif len(matching_entries) > 1:
        errors.append("marketplace plugin 'expskill' is duplicated")


def _validate_plugin_manifest(
    manifest: dict[str, Any], plugin_root: Path, errors: list[str]
) -> None:
    if manifest.get("name") != PLUGIN_NAME:
        errors.append(f"plugin name must be {PLUGIN_NAME!r}, got {manifest.get('name')!r}")
    version = manifest.get("version")
    if not isinstance(version, str) or PLUGIN_VERSION_PATTERN.fullmatch(version) is None:
        errors.append(
            f"plugin version must be {PLUGIN_VERSION!r} or a Codex cachebuster, got {version!r}"
        )
    if manifest.get("repository") != REPOSITORY_URL:
        errors.append(
            f"plugin repository must be {REPOSITORY_URL!r}, got {manifest.get('repository')!r}"
        )
    if manifest.get("skills") != SKILLS_PATH:
        errors.append(
            f"plugin skills path must be {SKILLS_PATH!r}, got {manifest.get('skills')!r}"
        )
    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 120:
        errors.append("plugin description must be a non-empty string of at most 120 characters")
    if manifest.get("author") != {"name": PLUGIN_AUTHOR_NAME}:
        errors.append(
            f"plugin author must identify {PLUGIN_AUTHOR_NAME!r}, got {manifest.get('author')!r}"
        )

    forbidden_fields = {"mcpServers", "apps", "icons", "authentication"}
    for field in sorted(forbidden_fields.intersection(manifest)):
        errors.append(f"plugin manifest must not define {field!r}")
    if manifest.get("hooks") != "./codex/hooks/hooks.json":
        errors.append("plugin manifest hooks path must be './codex/hooks/hooks.json'")

    interface = manifest.get("interface")
    if not isinstance(interface, dict):
        errors.append("plugin interface must be an object")
    else:
        missing = sorted(PLUGIN_INTERFACE_FIELDS - set(interface))
        unexpected = sorted(set(interface) - PLUGIN_INTERFACE_FIELDS)
        if missing:
            errors.append(f"plugin interface is missing fields: {missing!r}")
        if unexpected:
            errors.append(f"plugin interface has unexpected fields: {unexpected!r}")
        if interface.get("displayName") != "ExpSkill":
            errors.append("plugin interface displayName must preserve the product identity")
        if interface.get("developerName") != PLUGIN_AUTHOR_NAME:
            errors.append("plugin interface developerName must match the plugin author")
        if interface.get("category") != PLUGIN_CATEGORY:
            errors.append(
                f"plugin interface category must be {PLUGIN_CATEGORY!r}, got {interface.get('category')!r}"
            )
        if interface.get("capabilities") != []:
            errors.append("plugin interface capabilities must be an empty list for this skills-only plugin")

        short_description = interface.get("shortDescription")
        if (
            not isinstance(short_description, str)
            or not short_description.strip()
            or len(short_description) > 80
        ):
            errors.append(
                "plugin interface shortDescription must be a non-empty string of at most 80 characters"
            )

        long_description = interface.get("longDescription")
        if not isinstance(long_description, str) or not long_description.strip() or len(long_description) > 320:
            errors.append("plugin interface longDescription must be a non-empty string of at most 320 characters")
        else:
            for name in sorted(EXPECTED_SKILLS):
                if not _contains_exact_skill_token(long_description, f"${name}"):
                    errors.append(f"plugin interface longDescription must advertise ${name}")

        default_prompt = interface.get("defaultPrompt")
        if (
            not isinstance(default_prompt, str)
            or not default_prompt.strip()
            or len(default_prompt) > 160
        ):
            errors.append(
                "plugin interface defaultPrompt must be a non-empty string of at most 160 characters"
            )

    _validate_skills(plugin_root / "content" / "skills", errors)


def _validate_skills(skills_root: Path, errors: list[str]) -> None:
    plugin_root = skills_root.parents[1]
    if _required_package_path(
        plugin_root,
        "content/skills",
        "skills path",
        "directory",
        errors,
        missing_label="skills directory",
    ) is None:
        return
    entries = {path.name: path for path in skills_root.iterdir()}
    for name in sorted(EXPECTED_SKILLS - entries.keys()):
        errors.append(f"required skill {name!r} is missing")
    for name in sorted(entries.keys() - EXPECTED_SKILLS):
        errors.append(f"unexpected skill entry {name!r}")
    names: list[str] = []
    for skill_root in sorted(entries.values(), key=lambda path: path.name):
        relative_skill = f"content/skills/{skill_root.name}"
        if _required_package_path(
            plugin_root,
            relative_skill,
            f"skill {skill_root.name!r}",
            "directory",
            errors,
        ) is None:
            continue
        actual_files = {
            path.relative_to(skill_root).as_posix()
            for path in skill_root.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.relative_to(skill_root).parts
        }
        actual_directories = {
            path.relative_to(skill_root).as_posix()
            for path in skill_root.rglob("*")
            if path.is_dir()
            and "__pycache__" not in path.relative_to(skill_root).parts
        }
        for relative in sorted(actual_directories):
            errors.append(f"skill {skill_root.name!r} contains unexpected directory {relative!r}")
        for relative in sorted(actual_files - {"SKILL.md"}):
            errors.append(f"skill {skill_root.name!r} contains unexpected file {relative!r}")
        for path in skill_root.rglob("*"):
            if "__pycache__" in path.relative_to(skill_root).parts:
                continue
            if path.is_symlink():
                errors.append(f"skill {skill_root.name!r} contains a symlink: {path}")
        skill_path = _required_package_path(
            plugin_root,
            f"{relative_skill}/SKILL.md",
            f"skill {skill_root.name!r} entrypoint",
            "file",
            errors,
        )
        if skill_path is None:
            continue
        try:
            contents = skill_path.read_text(encoding="utf-8")
        except OSError as error:
            errors.append(f"skill {skill_root.name!r} could not be read: {error}")
            continue
        if PLACEHOLDER in contents:
            errors.append(f"skill {skill_root.name!r} contains a placeholder")
        frontmatter = _parse_frontmatter(contents, skill_root.name, errors)
        if frontmatter is None:
            continue
        if set(frontmatter) != {"name", "description"}:
            errors.append(
                f"skill {skill_root.name!r} frontmatter keys must be exactly name and description"
            )
        name = frontmatter.get("name", "")
        description = frontmatter.get("description", "")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"skill {skill_root.name!r} has no frontmatter name")
        else:
            names.append(name)
            if name != skill_root.name:
                errors.append(
                    f"skill {skill_root.name!r} frontmatter name must match directory"
                )
            if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
                errors.append(f"skill {skill_root.name!r} has an invalid frontmatter name")
        if not isinstance(description, str) or not description.strip():
            errors.append(f"skill {skill_root.name!r} has no frontmatter description")
        else:
            maximum_description_length = 300
            if not 20 <= len(description) <= maximum_description_length:
                errors.append(
                    f"skill {skill_root.name!r} description must be "
                    f"20-{maximum_description_length} characters"
                )
        if isinstance(description, str) and any(character in description for character in "<>\r\n"):
            errors.append(f"skill {skill_root.name!r} description contains forbidden characters")
        body_lines = contents.splitlines()[_frontmatter_line_count(contents):]
        if len(body_lines) >= 500:
            errors.append(f"skill {skill_root.name!r} SKILL.md body is overlong")
    duplicates = sorted({name for name in names if names.count(name) > 1})
    for name in duplicates:
        errors.append(f"skill name {name!r} is duplicated")


def _six_word_windows(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return set(zip(*(words[i:] for i in range(6))))


def _validate_authoring_runtime(plugin_root: Path, errors: list[str]) -> None:
    policy_path = _required_package_path(
        plugin_root, AUTHORING_RUNTIME_POLICY_PATH, "authoring runtime policy", "file", errors,
    )
    policy = _load_json_object(policy_path, "authoring runtime policy", errors) if policy_path else None
    if not isinstance(policy, dict) or set(policy) != {"schema_version", "instructions"}:
        errors.append("authoring runtime policy must contain schema_version and instructions")
        return
    if policy.get("schema_version") != "authoring-runtime.v1":
        errors.append("authoring runtime policy has an unsupported schema")
    instructions = policy.get("instructions")
    if not isinstance(instructions, str) or not instructions.strip() or len(instructions) > 1000:
        errors.append("authoring runtime instructions must contain 1-1000 characters")
        return
    for relative in (
        "codex/hooks/inject_authoring.py",
        "opencode/plugins/authoring.js",
        "hermes/__init__.py",
        "antigravity/hooks/inject_authoring.py",
    ):
        path = _required_package_path(plugin_root, relative, "authoring runtime adapter", "file", errors)
        if path is None:
            continue
        try:
            source = path.read_text(encoding="utf-8")
            if "authoring-runtime.json" not in source:
                errors.append(f"authoring runtime adapter does not load the shared policy: {relative}")
            if instructions in source:
                errors.append(f"authoring runtime adapter duplicates the shared instructions: {relative}")
            if path.suffix == ".py":
                ast.parse(source, filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as error:
            errors.append(f"authoring runtime adapter is invalid: {relative}: {error}")


def _validate_unslop_hook(plugin_root: Path, errors: list[str]) -> None:
    policy_path = _required_package_path(
        plugin_root,
        UNSLOP_RUNTIME_POLICY_PATH,
        "canonical Unslop runtime policy",
        "file",
        errors,
    )
    policy = (
        _load_json_object(policy_path, "canonical Unslop runtime policy", errors)
        if policy_path is not None
        else None
    )
    scope: str | None = None
    if not isinstance(policy, dict) or set(policy) != {
        "schema_version",
        "scope",
        "compaction_reminder",
    }:
        errors.append("canonical Unslop runtime policy must use the exact neutral schema")
    else:
        if policy.get("schema_version") != "unslop-runtime.v1":
            errors.append("canonical Unslop runtime policy has an unsupported schema")
        for field in ("scope", "compaction_reminder"):
            value = policy.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"canonical Unslop runtime policy {field} must be non-empty")
        if isinstance(policy.get("scope"), str):
            scope = str(policy["scope"]).strip()

    hooks_root = _required_package_path(
        plugin_root,
        "codex/hooks",
        "Unslop hook directory",
        "directory",
        errors,
    )
    if hooks_root is None:
        return

    expected_files = {"hooks.json", "inject_unslop.py", "inject_authoring.py"}
    actual_files = {
        path.relative_to(hooks_root).as_posix()
        for path in hooks_root.rglob("*")
        if path.is_file() or path.is_symlink()
        if "__pycache__" not in path.relative_to(hooks_root).parts
    }
    if actual_files != expected_files:
        errors.append(
            "Codex hook files must be exactly hooks.json, inject_unslop.py, and inject_authoring.py"
        )

    config_path = _required_package_path(
        plugin_root,
        UNSLOP_HOOK_CONFIG_PATH,
        "Unslop hook configuration",
        "file",
        errors,
    )
    script_path = _required_package_path(
        plugin_root,
        UNSLOP_HOOK_SCRIPT_PATH,
        "Unslop hook script",
        "file",
        errors,
    )
    if config_path is not None:
        config = _load_json_object(config_path, "Unslop hook configuration", errors)
        if config is not None and config != EXPECTED_UNSLOP_HOOKS:
            errors.append("Unslop hook configuration does not match the root SessionStart contract")
    if script_path is None:
        return
    try:
        script_bytes = script_path.read_bytes()
        script = script_bytes.decode("utf-8")
    except OSError as error:
        errors.append(f"Unslop hook script could not be read: {error}")
        return
    except UnicodeDecodeError:
        errors.append("Unslop hook script must be UTF-8 text")
        return
    if not script.strip():
        errors.append("Unslop hook script must be non-empty")
        return
    try:
        parsed = ast.parse(script, filename=str(script_path))
    except SyntaxError as error:
        errors.append(f"Unslop hook script is not valid Python: {error.msg}")
        parsed = None
    if parsed is not None:
        for node in ast.walk(parsed):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 200:
                errors.append("Unslop hook script must not inline authored prose")
                break
    normalized_script = script.lower()
    for marker in (
        "sessionstart",
        '"unslop"',
        "additionalcontext",
        "unslop-runtime.json",
        "content",
        "assets",
    ):
        if marker not in normalized_script:
            errors.append(f"Unslop hook script is missing required marker {marker!r}")
    if scope and scope in script:
        errors.append("Unslop hook script duplicates the canonical runtime scope")


def _validate_third_party_sources(plugin_root: Path, errors: list[str]) -> None:
    third_party_root = _required_package_path(
        plugin_root,
        "content/third-party",
        "third-party source directory",
        "directory",
        errors,
    )
    if third_party_root is None:
        return
    lock_path = _required_package_path(
        plugin_root,
        THIRD_PARTY_LOCK_PATH,
        "third-party upstream lock",
        "file",
        errors,
    )
    if lock_path is None:
        return
    lock = _load_json_object(lock_path, "third-party upstream lock", errors)
    if lock is None:
        return
    expected_lock = {
        "schema_version": "third-party-sources.v1",
        "sources": EXPECTED_THIRD_PARTY_SOURCES,
    }
    if lock != expected_lock:
        errors.append("third-party upstream lock does not match the pinned source contract")

    expected_files = {"upstream-lock.json"}
    for source in EXPECTED_THIRD_PARTY_SOURCES.values():
        expected_files.add(source["vendored_path"])
        expected_files.add(source["license_path"])
    actual_files = {
        path.relative_to(third_party_root).as_posix()
        for path in third_party_root.rglob("*")
        if path.is_file() or path.is_symlink()
    }
    if actual_files != expected_files:
        errors.append("third-party source package does not contain the exact pinned file set")

    for name, source in EXPECTED_THIRD_PARTY_SOURCES.items():
        for path_field, digest_field, label in (
            ("vendored_path", "sha256", "upstream source"),
            ("license_path", "license_sha256", "upstream license"),
        ):
            relative = source[path_field]
            path = _required_package_path(
                plugin_root,
                f"content/third-party/{relative}",
                f"{name} {label}",
                "file",
                errors,
            )
            if path is None:
                continue
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as error:
                errors.append(f"{name} {label} could not be read: {error}")
                continue
            if digest != source[digest_field]:
                errors.append(f"{name} {label} digest does not match the pinned upstream digest")


def _validate_public_readme(repository_root: Path, errors: list[str]) -> None:
    readme_path = _required_nonempty_package_file(repository_root, "README.md", "README", errors)
    if readme_path is not None:
        try:
            readme = readme_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            errors.append(f"README could not be read: {error}")
        else:
            if len(readme.splitlines()) > 10:
                errors.append("README must contain at most ten physical lines")


def _validate_skill_punctuation(repository_root: Path, errors: list[str]) -> None:
    roots = (
        repository_root / "plugins" / PLUGIN_NAME / "content" / "skills",
        repository_root / ".agents" / "skills",
    )
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                contents = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            relative = path.relative_to(repository_root)
            if "\N{EM DASH}" in contents:
                errors.append(f"skill text {relative} contains an em dash")
            if ";" in contents:
                errors.append(f"skill text {relative} contains a semicolon")
    opencode_root = repository_root / "plugins" / "expskill" / "opencode"
    if opencode_root.is_dir():
        for path in sorted(opencode_root.rglob("*")):
            if "skills" in path.relative_to(opencode_root).parts:
                continue
            if path.suffix.lower() != ".md" or not path.is_file() or path.is_symlink():
                continue
            try:
                contents = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            relative = path.relative_to(repository_root)
            if "\N{EM DASH}" in contents:
                errors.append(f"skill text {relative} contains an em dash")
            if ";" in contents:
                errors.append(f"skill text {relative} contains a semicolon")


def _validate_no_legacy_project_identity(
    repository_root: Path, errors: list[str]
) -> None:
    candidates: list[Path] = [repository_root / "README.md"]
    for relative_root in (".agents", "docs", "plugins", "scripts", "tests"):
        root = repository_root / relative_root
        if root.is_dir():
            candidates.extend(path for path in root.rglob("*") if path.is_file())

    for path in sorted(set(candidates)):
        try:
            relative = path.relative_to(repository_root)
        except ValueError:
            continue
        if path.is_symlink() or path.suffix.lower() not in PROJECT_IDENTITY_TEXT_SUFFIXES:
            continue
        if "third-party" in relative.parts or "__pycache__" in relative.parts:
            continue
        try:
            contents = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        searchable = f"{relative.as_posix()}\n{contents}".casefold()
        for marker in LEGACY_PROJECT_IDENTITIES:
            if marker.casefold() in searchable:
                errors.append(
                    f"legacy project identity {marker!r} remains in {relative.as_posix()}"
                )


def _parse_frontmatter(
    contents: str, skill_directory: str, errors: list[str]
) -> dict[str, str | None] | None:
    lines = contents.splitlines()
    if not lines or lines[0].strip() != "---":
        errors.append(f"skill {skill_directory!r} must start with frontmatter")
        return None
    try:
        end = lines.index("---", 1)
    except ValueError:
        errors.append(f"skill {skill_directory!r} frontmatter is not closed")
        return None
    values: dict[str, str | None] = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, separator, raw_value = line.partition(":")
        if not separator or line[0].isspace():
            errors.append(f"skill {skill_directory!r} frontmatter contains an invalid line")
            continue
        key = key.strip()
        value = raw_value.strip()
        if not key:
            errors.append(f"skill {skill_directory!r} frontmatter contains an empty key")
            continue
        if key in values:
            errors.append(f"skill {skill_directory!r} frontmatter key {key!r} is duplicated")
            continue
        if not value or value.startswith(("[", "{")):
            errors.append(f"skill {skill_directory!r} frontmatter value {key!r} is not a scalar")
            continue
        values[key] = _parse_frontmatter_scalar(value, skill_directory, key, errors)
    return values


def _parse_frontmatter_scalar(
    value: str, skill_directory: str, key: str, errors: list[str]
) -> str | None:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        try:
            parsed = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            errors.append(f"skill {skill_directory!r} frontmatter value {key!r} is invalid")
            return None
        if not isinstance(parsed, str):
            errors.append(f"skill {skill_directory!r} frontmatter value {key!r} is not a string")
            return None
        return parsed
    return value


def _frontmatter_line_count(contents: str) -> int:
    lines = contents.splitlines()
    if not lines or lines[0].strip() != "---":
        return 0
    try:
        return lines.index("---", 1) + 1
    except ValueError:
        return 0


def _parse_skill_metadata(
    contents: str, skill_name: str, errors: list[str]
) -> dict[str, dict[str, object]] | None:
    values: dict[str, dict[str, object]] = {}
    for line_number, line in enumerate(contents.splitlines(), start=1):
        if not line.strip():
            continue
        if "\t" in line:
            errors.append(f"skill {skill_name!r} metadata line {line_number} contains a tab")
            continue
        indentation = len(line) - len(line.lstrip(" "))
        key, separator, raw_value = line.strip().partition(":")
        if not separator or not key:
            errors.append(f"skill {skill_name!r} metadata line {line_number} is invalid")
            continue
        raw_value = raw_value.strip()
        if indentation == 0:
            if raw_value:
                errors.append(f"skill {skill_name!r} metadata root {key!r} must be a mapping")
                continue
            if key in values:
                errors.append(f"skill {skill_name!r} metadata key {key!r} is duplicated")
                continue
            values[key] = {}
            continue
        if indentation != 2:
            errors.append(f"skill {skill_name!r} metadata line {line_number} has invalid indentation")
            continue
        if not values:
            errors.append(f"skill {skill_name!r} metadata child appears before a root mapping")
            continue
        parent = next(reversed(values))
        mapping = values[parent]
        if key in mapping:
            errors.append(f"skill {skill_name!r} metadata key {parent}.{key!s} is duplicated")
            continue
        if parent == "interface":
            if len(raw_value) < 2 or raw_value[0] != raw_value[-1] or raw_value[0] not in {'"', "'"}:
                errors.append(f"skill {skill_name!r} interface.{key} must be a quoted string")
                continue
            try:
                value = ast.literal_eval(raw_value)
            except (SyntaxError, ValueError):
                errors.append(f"skill {skill_name!r} interface.{key} is invalid")
                continue
            if not isinstance(value, str):
                errors.append(f"skill {skill_name!r} interface.{key} must be a string")
                continue
            mapping[key] = value
        elif parent == "policy":
            if raw_value not in {"true", "false"}:
                errors.append(f"skill {skill_name!r} policy.{key} must be a YAML boolean literal")
                continue
            mapping[key] = raw_value == "true"
        else:
            mapping[key] = raw_value
    return values


def _validate_codex_adapter(plugin_root: Path, errors: list[str]) -> None:
    """Validate Codex-only metadata without allowing authored prompt copies."""

    codex_root = plugin_root / "codex"
    manifest_path = _required_package_path(
        plugin_root, "codex/manifest.json", "Codex adapter manifest", "file", errors
    )
    if manifest_path is not None:
        manifest = _load_json_object(manifest_path, "Codex adapter manifest", errors)
        expected_manifest = {
            "schema_version": "codex-adapter.v1",
            "manifest": ".codex-plugin/plugin.json",
            "canonical_skills": "../content/skills",
            "skill_adapters": "skill-adapters",
            "hook_config": "hooks/hooks.json",
        }
        if manifest != expected_manifest:
            errors.append("Codex adapter manifest does not match the exact source-boundary contract")

    overlay_root = _required_package_path(
        plugin_root,
        "codex/skill-adapters",
        "Codex skill adapter directory",
        "directory",
        errors,
    )
    if overlay_root is None:
        return
    actual_skills = {
        path.name
        for path in overlay_root.iterdir()
        if path.is_dir() and not path.is_symlink()
    }
    for name in sorted(EXPECTED_SKILLS - actual_skills):
        errors.append(f"Codex skill adapter {name!r} is missing")
    for name in sorted(actual_skills - EXPECTED_SKILLS):
        errors.append(f"unexpected Codex skill adapter {name!r}")

    policy_path = plugin_root / "content" / "policies" / "skills.json"
    shared_policy = _load_json_object(policy_path, "shared skill policy", errors)
    policy_values = shared_policy.get("allow_implicit_invocation") if shared_policy else None
    if not isinstance(policy_values, dict) or set(policy_values) != set(EXPECTED_SKILLS):
        errors.append("shared skill policy must cover the exact canonical skill roster")
        policy_values = {}

    for name in sorted(EXPECTED_SKILLS):
        overlay = overlay_root / name
        expected_files = {"agents/openai.yaml"}
        actual_files = {
            path.relative_to(overlay).as_posix()
            for path in overlay.rglob("*")
            if path.is_file() or path.is_symlink()
        } if overlay.is_dir() and not overlay.is_symlink() else set()
        if actual_files != expected_files:
            errors.append(
                f"Codex skill adapter {name!r} must contain exactly agents/openai.yaml; "
                f"found {sorted(actual_files)!r}"
            )
        metadata_path = overlay / "agents" / "openai.yaml"
        if metadata_path.is_symlink() or not metadata_path.is_file():
            continue
        parsed_errors: list[str] = []
        metadata = _parse_skill_metadata(
            metadata_path.read_text(encoding="utf-8"), name, parsed_errors
        )
        errors.extend(parsed_errors)
        if metadata is None:
            continue
        if set(metadata) != {"interface", "policy"}:
            errors.append(f"Codex skill adapter {name!r} metadata keys are not exact")
            continue
        interface = metadata.get("interface", {})
        overlay_policy = metadata.get("policy", {})
        if not isinstance(interface, dict) or not isinstance(overlay_policy, dict):
            continue
        for field in ("display_name", "short_description", "default_prompt"):
            value = interface.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(
                    f"skill {name!r} interface.{field} must be a non-empty string"
                )
                continue
            if any(character in value for character in "<>\r\n"):
                errors.append(f"skill {name!r} interface.{field} contains forbidden characters")
        short_description = interface.get("short_description")
        if isinstance(short_description, str) and not 25 <= len(short_description) <= 64:
            errors.append(f"skill {name!r} short_description must be 25-64 characters")
        default_prompt = interface.get("default_prompt")
        if not isinstance(default_prompt, str) or not _contains_exact_skill_token(
            default_prompt, f"${name}"
        ):
            errors.append(f"skill {name!r} default_prompt must invoke the matching skill")
        implicit = overlay_policy.get("allow_implicit_invocation")
        if implicit is not policy_values.get(name):
            errors.append(f"skill {name!r} implicit invocation policy drift")

    # Only explicit adapter sources may exist here. Generated packages belong
    # outside the checkout.
    allowed_files = {
        "manifest.json",
        "hooks/hooks.json",
        "hooks/inject_unslop.py",
        "hooks/inject_authoring.py",
        *(f"skill-adapters/{name}/agents/openai.yaml" for name in EXPECTED_SKILLS),
    }
    actual_files = {
        path.relative_to(codex_root).as_posix()
        for path in codex_root.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.relative_to(codex_root).parts
    }
    unexpected = sorted(actual_files - allowed_files)
    if unexpected:
        errors.append(f"Codex adapter contains unexpected authored files: {unexpected!r}")


def _validate_runtime_source_boundary(repository_root: Path, errors: list[str]) -> None:
    """Reject runtime Markdown copies outside canonical content."""

    plugin_root = repository_root / "plugins" / PLUGIN_NAME
    for path in plugin_root.rglob("*.md"):
        relative = path.relative_to(plugin_root)
        if path.name != "SKILL.md" and path.parent.name != "commands":
            continue
        if "content" not in relative.parts:
            errors.append(
                f"runtime skill Markdown must be authored under content: "
                f"{relative.as_posix()}"
            )

    try:
        result = subprocess.run(
            ["git", "ls-files", "--", "plugins/expskill/codex", "plugins/expskill/opencode"],
            cwd=repository_root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return
    if result.returncode != 0:
        return
    tracked = [line for line in result.stdout.splitlines() if line]
    generated = [
        path
        for path in tracked
        if "/runtime/" in f"/{path}"
        or path.startswith("plugins/expskill/opencode/commands/")
    ]
    if generated:
        errors.append(f"generated host package files must remain untracked: {generated!r}")


def _validate_codex_package(repository_root: Path, errors: list[str]) -> None:
    """Build and inspect the generated Codex package and its source provenance."""

    with tempfile.TemporaryDirectory(prefix="expskill-codex-validate-") as temporary:
        marketplace_root = Path(temporary) / "marketplace"
        try:
            build_codex_marketplace(repository_root, marketplace_root)
        except (CodexBuildError, OSError, RuntimeError) as error:
            errors.append(f"Codex marketplace could not be built: {error}")
            return
        marketplace_path = marketplace_root / ".agents" / "plugins" / "marketplace.json"
        marketplace = _load_json_object(
            marketplace_path,
            "generated Codex marketplace",
            errors,
        )
        if marketplace is not None:
            _validate_marketplace(marketplace, marketplace_root, errors)
        artifact = marketplace_root / "plugins" / PLUGIN_NAME

        try:
            manifest = json.loads(
                (artifact / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            errors.append(f"Codex runtime manifest is invalid: {error}")
            manifest = None
        if isinstance(manifest, dict):
            if manifest.get("skills") != "./skills/":
                errors.append("Codex runtime manifest must use the generated ./skills/ tree")
            if manifest.get("hooks") != "./hooks/hooks.json":
                errors.append("Codex runtime manifest must use generated hooks")

        generated_cache_entries = [
            path.relative_to(artifact).as_posix()
            for path in artifact.rglob("*")
            if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}
        ]
        if generated_cache_entries:
            errors.append(
                "Codex runtime package must exclude Python bytecode: "
                f"{sorted(generated_cache_entries)!r}"
            )

        provenance_path = artifact / "provenance.json"
        try:
            provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            errors.append(f"Codex runtime provenance is invalid: {error}")
            return
        inputs = provenance.get("inputs") if isinstance(provenance, dict) else None
        if (
            not isinstance(provenance, dict)
            or set(provenance) != {"schema_version", "inputs"}
            or provenance.get("schema_version") != CODEX_PROVENANCE_SCHEMA_VERSION
            or not isinstance(inputs, list)
        ):
            errors.append("Codex runtime provenance must use the exact codex-provenance.v1 schema")
            return
        normalized: list[dict[str, str]] = []
        for entry in inputs:
            if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                errors.append("Codex runtime provenance contains a malformed input")
                continue
            path = entry.get("path")
            digest = entry.get("sha256")
            if not isinstance(path, str) or not isinstance(digest, str):
                errors.append("Codex runtime provenance input fields must be strings")
                continue
            normalized.append({"path": path, "sha256": digest})
            source = repository_root / Path(path)
            if Path(path).is_absolute() or ".." in Path(path).parts:
                errors.append(f"Codex runtime provenance path escapes the repository: {path!r}")
                continue
            try:
                actual_digest = hashlib.sha256(source.read_bytes()).hexdigest()
            except OSError as error:
                errors.append(f"Codex runtime provenance source cannot be read: {path}: {error}")
                continue
            if actual_digest != digest:
                errors.append(f"Codex runtime provenance digest drift: {path}")
        if normalized != sorted(normalized, key=lambda item: item["path"]):
            errors.append("Codex runtime provenance inputs must be sorted")
        if len({item["path"] for item in normalized}) != len(normalized):
            errors.append("Codex runtime provenance inputs must be unique")
        required_prefixes = (
            "plugins/expskill/content/skills/",
            "plugins/expskill/codex/skill-adapters/",
        )
        paths = {item["path"] for item in normalized}
        for prefix in required_prefixes:
            if not any(path.startswith(prefix) for path in paths):
                errors.append(f"Codex runtime provenance lost canonical source prefix {prefix!r}")
        for required in (
            "plugins/expskill/content/policies/skills.json",
            "plugins/expskill/content/policies/unslop-runtime.json",
            "plugins/expskill/content/policies/authoring-runtime.json",
            "scripts/artifact_contract.py",
            "scripts/build_codex_marketplace.py",
        ):
            if required not in paths:
                errors.append(f"Codex runtime provenance is missing canonical source {required}")

        package_root = repository_root / "plugins" / PLUGIN_NAME
        canonical_skills = package_root / "content" / "skills"
        output_skills = artifact / "skills"
        names = {
            path.name for path in output_skills.iterdir()
            if path.is_dir() and not path.is_symlink()
        } if output_skills.is_dir() else set()
        if names != EXPECTED_SKILLS:
            errors.append("Codex runtime skill inventory diverges from canonical content")
        for name in sorted(EXPECTED_SKILLS):
            source = canonical_skills / name
            target = output_skills / name
            for relative in (Path("SKILL.md"), Path("agents/openai.yaml")):
                try:
                    source_path = (
                        source / relative
                        if relative.name == "SKILL.md"
                        else package_root / "codex" / "skill-adapters" / name / relative
                    )
                    target_path = target / relative
                    if source_path.read_bytes() != target_path.read_bytes():
                        errors.append(f"Codex runtime output drift for {name}/{relative.as_posix()}")
                except OSError as error:
                    errors.append(f"Codex runtime output is missing {name}/{relative.as_posix()}: {error}")
        for relative, source_relative in (
            ("assets/skill-policies.json", "content/policies/skills.json"),
            ("assets/unslop-runtime.json", "content/policies/unslop-runtime.json"),
            ("assets/authoring-runtime.json", "content/policies/authoring-runtime.json"),
        ):
            try:
                if (artifact / relative).read_bytes() != (package_root / source_relative).read_bytes():
                    errors.append(f"Codex runtime asset {relative} is not canonical")
            except OSError as error:
                errors.append(f"Codex runtime asset {relative} is missing: {error}")


OPENCODE_PACKAGE_NAME = "opencode-expskill"
OPENCODE_PLATFORM_FILES = PLATFORM_SOURCE_FILES
OPENCODE_PLUGINS = ("authoring.js", "unslop.js", "unslop-v2.ts")
OPENCODE_PACKAGE_EXPORTS = {".": "./index.js"}
OPENCODE_PACKAGE_FILES = (
    "LICENSE",
    "README.md",
    "index.js",
    "catalog.json",
    "provenance.json",
    "assets/",
    "commands/",
    "plugins/",
    "skills/",
    "third-party/licenses/",
    "!**/__pycache__/**",
    "!**/*.pyc",
    "!**/*.pyo",
)


def _validate_opencode_root(package_root: Path, errors: list[str]) -> bool:
    if package_root.is_symlink():
        errors.append(f"opencode package root must not be a symlink: {package_root}")
        return False
    metadata = _lstat(package_root)
    if metadata is None:
        errors.append(f"opencode package directory is missing: {package_root}")
        return False
    if not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"opencode package root must be a directory: {package_root}")
        return False
    try:
        resolved = package_root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        errors.append(f"opencode package root cannot be resolved: {package_root}: {error}")
        return False
    if resolved != package_root:
        errors.append(f"opencode package root resolves outside its lexical path: {package_root}")
        return False
    return True


def _validate_opencode_platform_source(package_root: Path, errors: list[str]) -> None:
    """Reject any checked-in platform entry outside the exact source roster."""

    expected = set(OPENCODE_PLATFORM_FILES) | {"plugins"}
    try:
        entries = {path.name: path for path in package_root.iterdir()}
    except OSError as error:
        errors.append(f"opencode platform source could not be listed: {error}")
        return
    unexpected = sorted(set(entries) - expected)
    missing = sorted(expected - set(entries))
    if unexpected:
        errors.append(f"opencode platform source has unexpected entries: {unexpected!r}")
    if missing:
        errors.append(f"opencode platform source is missing entries: {missing!r}")
    for name in OPENCODE_PLATFORM_FILES:
        path = package_root / name
        metadata = _lstat(path)
        if metadata is None or not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            errors.append(f"opencode platform source file is not regular: {path}")
    plugins = package_root / "plugins"
    metadata = _lstat(plugins)
    if metadata is None or not stat.S_ISDIR(metadata.st_mode) or plugins.is_symlink():
        errors.append(f"opencode plugin source directory is not regular: {plugins}")
        return
    expected_plugins = set(OPENCODE_PLUGINS)
    try:
        plugin_entries = {path.name: path for path in plugins.iterdir()}
    except OSError as error:
        errors.append(f"opencode plugin source could not be listed: {error}")
        return
    if set(plugin_entries) != expected_plugins:
        errors.append(
            "opencode plugin source roster must be exactly "
            f"{sorted(expected_plugins)!r}, found {sorted(plugin_entries)!r}"
        )
    for name in expected_plugins:
        path = plugins / name
        metadata = _lstat(path)
        if metadata is None or not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            errors.append(f"opencode plugin source file is not regular: {path}")


def _parse_overlay_frontmatter(
    contents: str, label: str, errors: list[str]
) -> dict[str, str] | None:
    lines = contents.splitlines()
    if not lines or lines[0].strip() != "---":
        errors.append(f"{label} must start with frontmatter")
        return None
    try:
        end = lines.index("---", 1)
    except ValueError:
        errors.append(f"{label} frontmatter is not closed")
        return None
    scalars: dict[str, str] = {}
    mappings: set[str] = set()
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indentation = len(line) - len(line.lstrip(" "))
        if indentation != 0:
            continue
        key, separator, raw_value = line.strip().partition(":")
        if not separator or not key:
            errors.append(f"{label} frontmatter contains an invalid line")
            continue
        if key in scalars or key in mappings:
            errors.append(f"{label} frontmatter key {key!r} is duplicated")
            continue
        value = raw_value.strip()
        if not value:
            mappings.add(key)
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            try:
                parsed = ast.literal_eval(value)
            except (SyntaxError, ValueError):
                errors.append(f"{label} frontmatter value {key!r} is invalid")
                continue
            if not isinstance(parsed, str):
                errors.append(f"{label} frontmatter value {key!r} is not a string")
                continue
            value = parsed
        scalars[key] = value
    return scalars


def _read_overlay_text(path: Path, label: str, errors: list[str]) -> str | None:
    if path.is_symlink():
        errors.append(f"{label} must not be a symlink: {path}")
        return None
    try:
        metadata = _lstat(path)
    except OSError:
        metadata = None
    if metadata is None or not stat.S_ISREG(metadata.st_mode):
        errors.append(f"{label} is missing: {path}")
        return None
    try:
        contents = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        errors.append(f"{label} could not be read: {error}")
        return None
    if not contents.strip():
        errors.append(f"{label} must be non-empty: {path}")
        return None
    if PLACEHOLDER in contents:
        errors.append(f"{label} contains a placeholder")
        return None
    return contents


def _validator_source_inventory(root: Path) -> list[tuple[str, Path]]:
    """Walk the contract roster independently of the package builder."""

    package_root = root / "plugins" / "expskill"
    paths: list[tuple[str, Path]] = []

    def add(path: Path) -> None:
        relative = path.relative_to(root).as_posix()
        metadata = os.lstat(path)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError(f"source is not a regular file: {path}")
        paths.append((relative, path))

    def walk(directory: Path) -> None:
        metadata = os.lstat(directory)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"source directory is not regular: {directory}")
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            child_metadata = os.lstat(child)
            if stat.S_ISLNK(child_metadata.st_mode):
                raise OSError(f"source entry must not be a symlink: {child}")
            if stat.S_ISDIR(child_metadata.st_mode):
                walk(child)
            elif stat.S_ISREG(child_metadata.st_mode):
                relative = child.relative_to(directory)
                if "__pycache__" not in relative.parts and child.suffix not in {".pyc", ".pyo"}:
                    add(child)
            else:
                raise OSError(f"source entry is not regular: {child}")

    for tree in COPY_TREES:
        walk(package_root / tree)
    for relative in COPY_FILES:
        add(package_root / relative)
    walk(package_root / COPY_LICENSES)
    platform_root = package_root / "opencode"
    for name in PLATFORM_SOURCE_FILES:
        add(platform_root / name)
    add(package_root / OPENCODE_README_SOURCE)
    walk(platform_root / PLATFORM_PLUGIN_DIRECTORY)
    walk(package_root / "codex" / "skill-adapters")
    add(root / "scripts/artifact_contract.py")
    add(root / "scripts/build_opencode_package.py")
    add(root / "scripts/render_opencode.py")
    return sorted(paths, key=lambda item: item[0])


def _artifact_output_relative(source_relative: str) -> str | None:
    """Map one provenance input to its published artifact path."""

    return artifact_output_relative(source_relative)


def _artifact_inventory(
    artifact: Path,
) -> tuple[dict[str, os.stat_result], list[str]]:
    """Enumerate every artifact entry without following symlinks."""

    entries: dict[str, os.stat_result] = {}
    errors: list[str] = []
    try:
        root_metadata = os.lstat(artifact)
    except OSError as error:
        return {}, [f"opencode artifact root cannot be inspected: {error}"]
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        return {}, [f"opencode artifact root must be a regular directory: {artifact}"]
    pending = [artifact]
    while pending:
        current = pending.pop()
        try:
            children = sorted(current.iterdir(), key=lambda item: item.name)
        except OSError as error:
            errors.append(f"opencode artifact directory cannot be listed: {current}: {error}")
            continue
        for child in children:
            relative = child.relative_to(artifact).as_posix()
            try:
                metadata = os.lstat(child)
            except OSError as error:
                errors.append(f"opencode artifact entry cannot be inspected: {child}: {error}")
                continue
            entries[relative] = metadata
            if stat.S_ISLNK(metadata.st_mode):
                errors.append(f"opencode artifact entry must not be a symlink: {child}")
            elif stat.S_ISDIR(metadata.st_mode):
                pending.append(child)
            elif not stat.S_ISREG(metadata.st_mode):
                errors.append(f"opencode artifact entry must be regular: {child}")
    return entries, errors


def _validate_built_opencode_artifact(
    repository_root: Path,
    artifact: Path,
    rendered: dict[str, str],
    errors: list[str],
) -> None:
    """Validate the exact built bytes, provenance, inventory, and metadata."""

    expected_files: dict[str, bytes] = {}
    package_root = repository_root / "plugins" / "expskill"
    platform_root = package_root / "opencode"
    try:
        for name in PLATFORM_FILES:
            source = (
                package_root / OPENCODE_README_SOURCE
                if name == "README.md"
                else platform_root / name
            )
            expected_files[name] = source.read_bytes()
        for name in PLATFORM_PLUGIN_FILES:
            expected_files[f"{PLATFORM_PLUGIN_DIRECTORY}/{name}"] = (
                platform_root / PLATFORM_PLUGIN_DIRECTORY / name
            ).read_bytes()
        for relative, source in _validator_source_inventory(repository_root):
            output_relative = _artifact_output_relative(relative)
            if output_relative is not None:
                expected_files[output_relative] = source.read_bytes()
        expected_files.update(
            {relative: contents.encode("utf-8") for relative, contents in rendered.items()}
        )
        expected_inputs = [
            {"path": relative, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
            for relative, source in _validator_source_inventory(repository_root)
        ]
    except (OSError, OpencodeBuildError, RuntimeError) as error:
        errors.append(f"opencode artifact inputs could not be inventoried: {error}")
        return

    provenance_path = artifact / "provenance.json"
    provenance: object | None = None
    expected_files["provenance.json"] = canonical_provenance(expected_inputs)
    try:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        errors.append(f"opencode artifact provenance is invalid: {error}")
    if not isinstance(provenance, dict):
        errors.append("opencode artifact provenance must be a JSON object")
    else:
        if set(provenance) != {"schema_version", "inputs"}:
            errors.append("opencode artifact provenance must contain exactly schema_version and inputs")
        if provenance.get("schema_version") != PROVENANCE_SCHEMA_VERSION:
            errors.append(
                f"opencode artifact provenance schema_version must be {PROVENANCE_SCHEMA_VERSION!r}"
            )
        inputs = provenance.get("inputs")
        if not isinstance(inputs, list):
            errors.append("opencode artifact provenance inputs must be a list")
        else:
            normalized_inputs: list[dict[str, str]] = []
            for index, entry in enumerate(inputs):
                if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                    errors.append(f"opencode artifact provenance input {index} is malformed")
                    continue
                path = entry.get("path")
                digest = entry.get("sha256")
                if not isinstance(path, str) or not isinstance(digest, str):
                    errors.append(f"opencode artifact provenance input {index} has invalid fields")
                    continue
                normalized_inputs.append({"path": path, "sha256": digest})
            if [item["path"] for item in normalized_inputs] != sorted(
                item["path"] for item in normalized_inputs
            ):
                errors.append("opencode artifact provenance paths must be sorted")
            if len({item["path"] for item in normalized_inputs}) != len(normalized_inputs):
                errors.append("opencode artifact provenance paths must be unique")
            if normalized_inputs != expected_inputs:
                errors.append("opencode artifact provenance digests do not match every expected input")
    expected_paths: set[str] = set(expected_files)
    expected_paths.add("provenance.json")
    expected_entries = set(expected_paths)
    for relative in expected_paths:
        parent = Path(relative).parent
        while parent != Path("."):
            expected_entries.add(parent.as_posix())
            parent = parent.parent
    actual_entries, inventory_errors = _artifact_inventory(artifact)
    errors.extend(inventory_errors)
    try:
        artifact_metadata = os.lstat(artifact)
    except OSError as error:
        artifact_metadata = None
        errors.append(f"opencode artifact root cannot be read for metadata: {error}")
    if artifact_metadata is not None:
        if stat.S_IMODE(artifact_metadata.st_mode) != ARTIFACT_DIRECTORY_MODE:
            errors.append("opencode artifact root has non-normalized mode")
        if artifact_metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append("opencode artifact root has non-normalized mtime")
    actual_paths = set(actual_entries)
    for relative in sorted(actual_paths - expected_entries):
        errors.append(f"opencode artifact contains unexpected entry: {relative}")
    for relative in sorted(expected_entries - actual_paths):
        errors.append(f"opencode artifact is missing entry: {relative}")
    for relative, metadata in actual_entries.items():
        if stat.S_ISDIR(metadata.st_mode):
            expected_mode = ARTIFACT_DIRECTORY_MODE
        elif stat.S_ISREG(metadata.st_mode):
            expected_mode = ARTIFACT_FILE_MODE
        else:
            continue
        if stat.S_IMODE(metadata.st_mode) != expected_mode:
            errors.append(f"opencode artifact entry {relative} has non-normalized mode")
        if metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append(f"opencode artifact entry {relative} has non-normalized mtime")
    for relative, expected in expected_files.items():
        path = artifact / relative
        try:
            actual = path.read_bytes()
        except OSError as error:
            errors.append(f"opencode artifact file {relative} could not be read: {error}")
            continue
        if actual != expected:
            errors.append(f"opencode artifact file {relative} does not match its accepted bytes")


def _validate_opencode_package(repository_root: Path, errors: list[str]) -> None:
    package_root = repository_root / "plugins" / "expskill" / "opencode"
    if not _validate_opencode_root(package_root, errors):
        return
    _validate_opencode_platform_source(package_root, errors)
    try:
        skill_names = skill_inventory(repository_root)
        rendered = render_all(repository_root)
    except RenderError as error:
        errors.append(f"opencode sources cannot be rendered: {error}")
        return

    # Platform-owned files are checked in, while commands, shared trees, and
    # the runtime catalog are deliberately validated from a fresh temporary
    # artifact.  Validation therefore exercises the same pure renderer and
    # builder used by releases without mutating this checkout.
    _validate_opencode_manifest(package_root, errors)
    _validate_opencode_plugins(package_root, errors)
    with tempfile.TemporaryDirectory(prefix="expskill-opencode-validate-") as temporary:
        artifact = Path(temporary) / "artifact"
        try:
            build_opencode_package(repository_root, artifact)
        except (OpencodeBuildError, OSError) as error:
            errors.append(f"opencode artifact could not be built: {error}")
            return
        _validate_built_opencode_artifact(repository_root, artifact, rendered, errors)
        _validate_opencode_shared_skills(repository_root / "plugins" / "expskill", artifact, errors, skill_names)
        _validate_opencode_commands(artifact, errors, skill_names)
        _validate_opencode_policy_asset(repository_root / "plugins" / "expskill", artifact, errors)
        _validate_opencode_catalog(artifact, rendered, errors)


def _validate_opencode_manifest(package_root: Path, errors: list[str]) -> None:
    manifest_path = package_root / "package.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as error:
        errors.append(f"opencode package manifest could not be read: {error}")
        return
    except json.JSONDecodeError as error:
        errors.append(f"opencode package manifest is not valid JSON: {error.msg}")
        return
    if not isinstance(manifest, dict):
        errors.append("opencode package manifest must contain a JSON object")
        return
    _reject_placeholders(manifest, "opencode package.json", errors)
    if manifest.get("name") != OPENCODE_PACKAGE_NAME:
        errors.append(
            f"opencode package name must be {OPENCODE_PACKAGE_NAME!r}, "
            f"got {manifest.get('name')!r}"
        )
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("opencode package version must be a non-empty string")
    elif version != PLUGIN_VERSION:
        errors.append(
            f"opencode package version must match the Codex base version "
            f"{PLUGIN_VERSION!r}, got {version!r}"
        )
    if manifest.get("private") is True:
        errors.append("opencode package manifest must be publishable")
    if manifest.get("type") != "module":
        errors.append("opencode package manifest type must be 'module'")
    if manifest.get("main") != "./index.js":
        errors.append("opencode package manifest main must be './index.js'")
    if manifest.get("exports") != OPENCODE_PACKAGE_EXPORTS:
        errors.append("opencode package manifest must declare the exact root export")
    if manifest.get("files") != list(OPENCODE_PACKAGE_FILES):
        errors.append("opencode package manifest must declare the exact publish file roster")
    if manifest.get("license") != "MIT":
        errors.append("opencode package manifest license must be 'MIT'")


def _validate_opencode_shared_skills(
    codex_root: Path,
    package_root: Path,
    errors: list[str],
    skill_names: tuple[str, ...],
) -> None:
    skills_entry = package_root / "skills"
    if not skills_entry.exists():
        errors.append(f"opencode shared skills entry is missing: {skills_entry}")
        return
    for name in skill_names:
        label = f"opencode shared skill {name!r}"
        try:
            shared = (codex_root / "content" / "skills" / name / "SKILL.md").read_bytes()
        except OSError as error:
            errors.append(f"{label} canonical skill could not be read: {error}")
            continue
        try:
            exposed = (skills_entry / name / "SKILL.md").read_bytes()
        except OSError:
            errors.append(f"{label} is missing: {skills_entry / name / 'SKILL.md'}")
            continue
        if exposed != shared:
            errors.append(f"{label} is not the exact shared base")
            continue
        try:
            contents = shared.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"{label} canonical skill is not UTF-8 text")
            continue
        probe: list[str] = []
        frontmatter = _parse_frontmatter(contents, name, probe)
        if probe or frontmatter is None:
            continue
        description = frontmatter.get("description")
        if isinstance(description, str) and len(description) > 1024:
            errors.append(f"{label} description exceeds the opencode discovery limit")


def _validate_opencode_commands(
    package_root: Path, errors: list[str], skill_names: tuple[str, ...]
) -> None:
    commands_root = package_root / "commands"
    if not commands_root.is_dir() or commands_root.is_symlink():
        errors.append(f"opencode commands directory is missing: {commands_root}")
        return
    actual = {
        path.name
        for path in commands_root.iterdir()
        if not path.is_symlink() and path.is_file()
    }
    expected = {f"{name}.md" for name in skill_names}
    for name in sorted(expected - actual):
        errors.append(f"opencode command {name!r} is missing")
    for name in sorted(actual - expected):
        errors.append(f"opencode unexpected command entry {name!r}")
    for skill in skill_names:
        path = commands_root / f"{skill}.md"
        contents = _read_overlay_text(path, f"opencode command {skill!r}", errors)
        if contents is None:
            continue
        scalars = _parse_overlay_frontmatter(contents, f"opencode command {skill!r}", errors)
        if scalars is None:
            continue
        if set(scalars) != {"description"}:
            errors.append(f"opencode command {skill!r} frontmatter keys must be exactly description")
            continue
        description = scalars["description"]
        if not description.strip() or len(description) > 160:
            errors.append(f"opencode command {skill!r} description must be 1-160 characters")
        if any(character in description for character in "<>\r\n"):
            errors.append(f"opencode command {skill!r} description contains forbidden characters")
        body = contents.splitlines()
        try:
            end = body.index("---", 1)
            text = "\n".join(body[end + 1 :])
        except ValueError:
            continue
        for marker in (f"`{skill}`", "skill tool", "$ARGUMENTS"):
            if marker not in text:
                errors.append(f"opencode command {skill!r} body must reference {marker}")


def _validate_opencode_policy_asset(
    codex_root: Path,
    package_root: Path,
    errors: list[str],
) -> None:
    for source_relative, output_relative, label in (
        (AUTHORING_RUNTIME_POLICY_PATH, "assets/authoring-runtime.json", "authoring runtime policy"),
        (
            UNSLOP_RUNTIME_POLICY_PATH,
            "assets/unslop-runtime.json",
            "Unslop runtime policy",
        ),
    ):
        canonical = codex_root / source_relative
        mirror = _required_package_path(
            package_root,
            output_relative,
            f"opencode {label} asset",
            "file",
            errors,
        )
        if mirror is None:
            continue
        try:
            canonical_bytes = canonical.read_bytes()
            mirror_bytes = mirror.read_bytes()
        except OSError as error:
            errors.append(f"opencode {label} asset could not be read: {error}")
            continue
        if mirror_bytes != canonical_bytes:
            errors.append(f"opencode {label} asset must mirror canonical content")


def _validate_opencode_catalog(
    package_root: Path, rendered: dict[str, str], errors: list[str]
) -> None:
    catalog_path = package_root / "catalog.json"
    catalog = _load_json_object(catalog_path, "opencode runtime catalog", errors)
    if catalog is None:
        return
    try:
        expected = json.loads(rendered["catalog.json"])
    except (KeyError, json.JSONDecodeError) as error:
        errors.append(f"opencode runtime catalog renderer output is invalid: {error}")
        return
    if catalog != expected:
        errors.append("opencode runtime catalog differs from the pure renderer output")
    commands = catalog.get("commands")
    if not isinstance(commands, dict):
        errors.append("opencode runtime catalog commands must be an object")
        return
    for name, entry in commands.items():
        if not isinstance(entry, dict):
            errors.append(f"opencode runtime catalog command {name!r} must be an object")
            continue
        description = entry.get("description")
        if not isinstance(description, str) or not 1 <= len(description) <= OPENCODE_DESCRIPTION_MAX_LENGTH:
            errors.append(
                f"opencode runtime catalog command {name!r} description must be 1-160 characters"
            )


def _validate_opencode_plugins(package_root: Path, errors: list[str]) -> None:
    plugins_root = package_root / "plugins"
    if not plugins_root.is_dir() or plugins_root.is_symlink():
        errors.append(f"opencode plugins directory is missing: {plugins_root}")
        return
    actual = {
        path.name
        for path in plugins_root.iterdir()
        if not path.is_symlink() and path.is_file()
    }
    if actual != set(OPENCODE_PLUGINS):
        errors.append(
            f"opencode plugins must be exactly {sorted(OPENCODE_PLUGINS)!r}, "
            f"found {sorted(actual)!r}"
        )
    unslop = _read_overlay_text(plugins_root / "unslop.js", "opencode unslop plugin", errors)
    if unslop is not None:
        for marker in (
            "experimental.chat.system.transform",
            "experimental.session.compacting",
            "5000",
            "unslop-scope",
            "SKILL.md",
            "unslop-runtime.json",
        ):
            if marker not in unslop:
                errors.append(f"opencode unslop plugin is missing required marker {marker!r}")
        for forbidden in ("const SCOPE", "const RULES", "const RUNTIME_SKILL"):
            if forbidden in unslop:
                errors.append(
                    f"opencode unslop plugin must derive authored prose from canonical content, found {forbidden!r}"
                )
        policy_path = package_root.parent / UNSLOP_RUNTIME_POLICY_PATH
        policy = _load_json_object(policy_path, "canonical Unslop runtime policy", errors)
        scope = policy.get("scope") if isinstance(policy, dict) else None
        if isinstance(scope, str) and scope.strip() and scope.strip() in unslop:
            errors.append("opencode unslop plugin duplicates the canonical runtime scope")
    unslop_v2 = _read_overlay_text(
        plugins_root / "unslop-v2.ts", "opencode unslop v2 plugin", errors
    )
    if unslop_v2 is not None:
        for marker in (
            "Plugin.define",
            "session.hook",
            '"context"',
            '"compaction"',
            '"generate"',
            "system",
            "SKILL.md",
            "unslop-runtime.json",
            "expskill-unslop",
            "unslop-scope",
        ):
            if marker not in unslop_v2:
                errors.append(f"opencode unslop v2 plugin is missing required marker {marker!r}")
        if 'hook("request"' in unslop_v2:
            errors.append('opencode unslop v2 plugin must not use the removed "request" hook')
        for forbidden in ("const SCOPE", "const RULES", "const BODY", "const TEXT"):
            if forbidden in unslop_v2:
                errors.append(
                    f"opencode unslop v2 plugin must derive authored prose from canonical content, found {forbidden!r}"
                )
        if isinstance(scope, str) and scope.strip() and scope.strip() in unslop_v2:
            errors.append("opencode unslop v2 plugin duplicates the canonical runtime scope")
        canonical_body = _read_overlay_text(
            package_root.parent / UNSLOP_SKILL_PATH, "canonical unslop skill", errors
        )
        if canonical_body and _six_word_windows(canonical_body) & _six_word_windows(unslop_v2):
            errors.append("opencode unslop v2 plugin duplicates the canonical skill body")
        node = shutil.which("node")
        if node is not None:
            try:
                probe = subprocess.run(
                    [node, "--check", str(plugins_root / "unslop-v2.ts")],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(f"opencode unslop v2 plugin could not be parsed: {error}")
            else:
                if probe.returncode != 0:
                    errors.append(
                        "opencode unslop v2 plugin is not valid TypeScript: "
                        f"{probe.stderr.strip()[:200]}"
                    )


HERMES_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"


def _validate_hermes_root(package_root: Path, errors: list[str]) -> bool:
    if package_root.is_symlink():
        errors.append(f"hermes package root must not be a symlink: {package_root}")
        return False
    metadata = _lstat(package_root)
    if metadata is None:
        errors.append(f"hermes package directory is missing: {package_root}")
        return False
    if not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"hermes package root must be a directory: {package_root}")
        return False
    try:
        resolved = package_root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        errors.append(f"hermes package root cannot be resolved: {package_root}: {error}")
        return False
    if resolved != package_root:
        errors.append(f"hermes package root resolves outside its lexical path: {package_root}")
        return False
    return True


def _validate_hermes_platform_source(package_root: Path, errors: list[str]) -> None:
    """Reject any checked-in platform entry outside the exact source roster."""

    expected = set(HERMES_PLATFORM_FILES)
    try:
        entries = {path.name: path for path in package_root.iterdir()}
    except OSError as error:
        errors.append(f"hermes platform source could not be listed: {error}")
        return
    unexpected = sorted(set(entries) - expected)
    missing = sorted(expected - set(entries))
    if unexpected:
        errors.append(f"hermes platform source has unexpected entries: {unexpected!r}")
    if missing:
        errors.append(f"hermes platform source is missing entries: {missing!r}")
    for name in HERMES_PLATFORM_FILES:
        path = package_root / name
        metadata = _lstat(path)
        if metadata is None or not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            errors.append(f"hermes platform source file is not regular: {path}")


def _validate_hermes_manifest(package_root: Path, errors: list[str]) -> None:
    manifest_path = package_root / "plugin.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as error:
        errors.append(f"hermes package manifest could not be read: {error}")
        return
    except json.JSONDecodeError as error:
        errors.append(f"hermes package manifest is not valid JSON: {error.msg}")
        return
    if not isinstance(manifest, dict):
        errors.append("hermes package manifest must contain a JSON object")
        return
    _reject_placeholders(manifest, "hermes plugin.json", errors)
    if manifest.get("$schema") != HERMES_PLUGIN_SCHEMA:
        errors.append("hermes package manifest declares an unsupported Agent Plugins schema")
    if manifest.get("name") != PLUGIN_NAME:
        errors.append(
            f"hermes package name must be {PLUGIN_NAME!r}, got {manifest.get('name')!r}"
        )
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("hermes package version must be a non-empty string")
    elif version != PLUGIN_VERSION:
        errors.append(
            "hermes package version must match the Codex base version "
            f"{PLUGIN_VERSION!r}, got {version!r}"
        )
    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("hermes package description must be a non-empty string")
    if manifest.get("license") != "MIT":
        errors.append("hermes package manifest license must be 'MIT'")


def _hermes_source_inventory(root: Path) -> list[tuple[str, Path]]:
    """Walk the Hermes contract roster independently of the package builder."""

    package_root = root / "plugins" / "expskill"
    paths: list[tuple[str, Path]] = []

    def add(path: Path) -> None:
        relative = path.relative_to(root).as_posix()
        metadata = os.lstat(path)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError(f"source is not a regular file: {path}")
        paths.append((relative, path))

    def walk(directory: Path) -> None:
        metadata = os.lstat(directory)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"source directory is not regular: {directory}")
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            child_metadata = os.lstat(child)
            if stat.S_ISLNK(child_metadata.st_mode):
                raise OSError(f"source entry must not be a symlink: {child}")
            if stat.S_ISDIR(child_metadata.st_mode):
                walk(child)
            elif stat.S_ISREG(child_metadata.st_mode):
                relative = child.relative_to(directory)
                if "__pycache__" not in relative.parts and child.suffix not in {".pyc", ".pyo"}:
                    add(child)
            else:
                raise OSError(f"source entry is not regular: {child}")

    for tree in COPY_TREES:
        walk(package_root / tree)
    for relative in COPY_FILES:
        add(package_root / relative)
    walk(package_root / COPY_LICENSES)
    platform_root = package_root / "hermes"
    for name in HERMES_PLATFORM_FILES:
        add(platform_root / name)
    add(root / "scripts/artifact_contract.py")
    add(root / "scripts/build_hermes_package.py")
    return sorted(paths, key=lambda item: item[0])


def _hermes_artifact_inventory(
    artifact: Path,
) -> tuple[dict[str, os.stat_result], list[str]]:
    """Enumerate every Hermes artifact entry without following symlinks."""

    entries: dict[str, os.stat_result] = {}
    errors: list[str] = []
    try:
        root_metadata = os.lstat(artifact)
    except OSError as error:
        return {}, [f"hermes artifact root cannot be inspected: {error}"]
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        return {}, [f"hermes artifact root must be a regular directory: {artifact}"]
    pending = [artifact]
    while pending:
        current = pending.pop()
        try:
            children = sorted(current.iterdir(), key=lambda item: item.name)
        except OSError as error:
            errors.append(f"hermes artifact directory cannot be listed: {current}: {error}")
            continue
        for child in children:
            relative = child.relative_to(artifact).as_posix()
            try:
                metadata = os.lstat(child)
            except OSError as error:
                errors.append(f"hermes artifact entry cannot be inspected: {child}: {error}")
                continue
            entries[relative] = metadata
            if stat.S_ISLNK(metadata.st_mode):
                errors.append(f"hermes artifact entry must not be a symlink: {child}")
            elif stat.S_ISDIR(metadata.st_mode):
                pending.append(child)
            elif not stat.S_ISREG(metadata.st_mode):
                errors.append(f"hermes artifact entry must be regular: {child}")
    return entries, errors


def _validate_built_hermes_artifact(
    repository_root: Path,
    artifact: Path,
    errors: list[str],
) -> None:
    """Validate the exact built Hermes bytes, provenance, inventory, and metadata."""

    expected_files: dict[str, bytes] = {}
    package_root = repository_root / "plugins" / "expskill"
    platform_root = package_root / "hermes"
    try:
        for name in HERMES_PLATFORM_FILES:
            expected_files[name] = (platform_root / name).read_bytes()
        for relative, source in _hermes_source_inventory(repository_root):
            output_relative = artifact_output_relative(relative)
            if output_relative is not None:
                expected_files[output_relative] = source.read_bytes()
        expected_inputs = [
            {"path": relative, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
            for relative, source in _hermes_source_inventory(repository_root)
        ]
    except (OSError, HermesBuildError, RuntimeError) as error:
        errors.append(f"hermes artifact inputs could not be inventoried: {error}")
        return

    provenance_path = artifact / "provenance.json"
    provenance: object | None = None
    expected_files["provenance.json"] = hermes_provenance(expected_inputs)
    try:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        errors.append(f"hermes artifact provenance is invalid: {error}")
    if not isinstance(provenance, dict):
        errors.append("hermes artifact provenance must be a JSON object")
    else:
        if set(provenance) != {"schema_version", "inputs"}:
            errors.append("hermes artifact provenance must contain exactly schema_version and inputs")
        if provenance.get("schema_version") != HERMES_PROVENANCE_SCHEMA_VERSION:
            errors.append(
                "hermes artifact provenance schema_version must be "
                f"{HERMES_PROVENANCE_SCHEMA_VERSION!r}"
            )
        inputs = provenance.get("inputs")
        if not isinstance(inputs, list):
            errors.append("hermes artifact provenance inputs must be a list")
        else:
            normalized_inputs: list[dict[str, str]] = []
            for index, entry in enumerate(inputs):
                if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                    errors.append(f"hermes artifact provenance input {index} is malformed")
                    continue
                path = entry.get("path")
                digest = entry.get("sha256")
                if not isinstance(path, str) or not isinstance(digest, str):
                    errors.append(f"hermes artifact provenance input {index} has invalid fields")
                    continue
                normalized_inputs.append({"path": path, "sha256": digest})
            if [item["path"] for item in normalized_inputs] != sorted(
                item["path"] for item in normalized_inputs
            ):
                errors.append("hermes artifact provenance paths must be sorted")
            if len({item["path"] for item in normalized_inputs}) != len(normalized_inputs):
                errors.append("hermes artifact provenance paths must be unique")
            if normalized_inputs != expected_inputs:
                errors.append("hermes artifact provenance digests do not match every expected input")
    expected_paths: set[str] = set(expected_files)
    expected_paths.add("provenance.json")
    expected_entries = set(expected_paths)
    for relative in expected_paths:
        parent = Path(relative).parent
        while parent != Path("."):
            expected_entries.add(parent.as_posix())
            parent = parent.parent
    actual_entries, inventory_errors = _hermes_artifact_inventory(artifact)
    errors.extend(inventory_errors)
    try:
        artifact_metadata = os.lstat(artifact)
    except OSError as error:
        artifact_metadata = None
        errors.append(f"hermes artifact root cannot be read for metadata: {error}")
    if artifact_metadata is not None:
        if stat.S_IMODE(artifact_metadata.st_mode) != ARTIFACT_DIRECTORY_MODE:
            errors.append("hermes artifact root has non-normalized mode")
        if artifact_metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append("hermes artifact root has non-normalized mtime")
    actual_paths = set(actual_entries)
    for relative in sorted(actual_paths - expected_entries):
        errors.append(f"hermes artifact contains unexpected entry: {relative}")
    for relative in sorted(expected_entries - actual_paths):
        errors.append(f"hermes artifact is missing entry: {relative}")
    for relative, metadata in actual_entries.items():
        if stat.S_ISDIR(metadata.st_mode):
            expected_mode = ARTIFACT_DIRECTORY_MODE
        elif stat.S_ISREG(metadata.st_mode):
            expected_mode = ARTIFACT_FILE_MODE
        else:
            continue
        if stat.S_IMODE(metadata.st_mode) != expected_mode:
            errors.append(f"hermes artifact entry {relative} has non-normalized mode")
        if metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append(f"hermes artifact entry {relative} has non-normalized mtime")
    for relative, expected in expected_files.items():
        path = artifact / relative
        try:
            actual = path.read_bytes()
        except OSError as error:
            errors.append(f"hermes artifact file {relative} could not be read: {error}")
            continue
        if actual != expected:
            errors.append(f"hermes artifact file {relative} does not match its accepted bytes")


def _validate_hermes_shared_skills(
    canonical_root: Path,
    artifact: Path,
    errors: list[str],
    skill_names: tuple[str, ...],
) -> None:
    skills_entry = artifact / "skills"
    if not skills_entry.is_dir() or skills_entry.is_symlink():
        errors.append(f"hermes shared skills entry is missing: {skills_entry}")
        return
    for name in skill_names:
        label = f"hermes shared skill {name!r}"
        canonical_skill = canonical_root / "content" / "skills" / name
        if not canonical_skill.is_dir() or canonical_skill.is_symlink():
            errors.append(f"{label} canonical skill is missing: {canonical_skill}")
            continue
        for source in sorted(canonical_skill.rglob("*")):
            if source.is_dir():
                continue
            if "__pycache__" in source.parts or source.suffix in {".pyc", ".pyo"}:
                continue
            relative = source.relative_to(canonical_skill)
            exposed = skills_entry / name / relative
            try:
                shared = source.read_bytes()
            except OSError as error:
                errors.append(f"{label} canonical file could not be read: {error}")
                continue
            try:
                mirrored = exposed.read_bytes()
            except OSError:
                errors.append(f"{label} is missing: {exposed}")
                continue
            if mirrored != shared:
                errors.append(f"{label} file {relative.as_posix()} is not the exact shared base")


def _validate_hermes_package(repository_root: Path, errors: list[str]) -> None:
    package_root = repository_root / "plugins" / "expskill" / "hermes"
    if not _validate_hermes_root(package_root, errors):
        return
    _validate_hermes_platform_source(package_root, errors)
    try:
        skill_names = skill_inventory(repository_root)
    except RenderError as error:
        errors.append(f"hermes skills cannot be inventoried: {error}")
        return

    # Platform-owned files are checked in, while shared trees are deliberately
    # validated from a fresh temporary artifact.  Validation therefore
    # exercises the same builder used by releases without mutating this
    # checkout.
    _validate_hermes_manifest(package_root, errors)
    with tempfile.TemporaryDirectory(prefix="expskill-hermes-validate-") as temporary:
        artifact = Path(temporary) / "artifact"
        try:
            build_hermes_package(repository_root, artifact)
        except (HermesBuildError, OSError) as error:
            errors.append(f"hermes artifact could not be built: {error}")
            return
        _validate_built_hermes_artifact(repository_root, artifact, errors)
        _validate_hermes_shared_skills(
            repository_root / "plugins" / "expskill", artifact, errors, skill_names
        )

CLAUDE_PLUGIN_SCHEMA = "https://anthropic.com/claude-code/plugin.schema.json"
CLAUDE_HOOK_SCRIPTS = ("inject_authoring.py", "inject_unslop.py")


def _claude_artifact_output_relative(source_relative: str) -> str | None:
    """Map a repository source path to its Claude marketplace artifact path."""

    return claude_artifact_output_relative(source_relative)


def _validate_claude_root(package_root: Path, errors: list[str]) -> bool:
    if package_root.is_symlink():
        errors.append(f"claude package root must not be a symlink: {package_root}")
        return False
    metadata = _lstat(package_root)
    if metadata is None:
        errors.append(f"claude package directory is missing: {package_root}")
        return False
    if not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"claude package root must be a directory: {package_root}")
        return False
    try:
        resolved = package_root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        errors.append(f"claude package root cannot be resolved: {package_root}: {error}")
        return False
    if resolved != package_root:
        errors.append(f"claude package root resolves outside its lexical path: {package_root}")
        return False
    return True


def _validate_claude_platform_source(package_root: Path, errors: list[str]) -> None:
    """Reject any checked-in platform entry outside the exact source roster."""

    expected = {".claude-plugin", "hooks"}
    try:
        entries = {path.name: path for path in package_root.iterdir()}
    except OSError as error:
        errors.append(f"claude platform source could not be listed: {error}")
        return
    unexpected = sorted(set(entries) - expected)
    missing = sorted(expected - set(entries))
    if unexpected:
        errors.append(f"claude platform source has unexpected entries: {unexpected!r}")
    if missing:
        errors.append(f"claude platform source is missing entries: {missing!r}")
    manifest_dir = package_root / ".claude-plugin"
    manifest_metadata = _lstat(manifest_dir)
    if manifest_metadata is None or not stat.S_ISDIR(manifest_metadata.st_mode) or manifest_dir.is_symlink():
        errors.append(f"claude platform manifest directory is not regular: {manifest_dir}")
    else:
        try:
            manifest_entries = {path.name for path in manifest_dir.iterdir()}
        except OSError as error:
            errors.append(f"claude platform manifest directory could not be listed: {error}")
        else:
            if manifest_entries != {"plugin.json"}:
                errors.append(
                    "claude platform source has unexpected manifest entries: "
                    f"{sorted(manifest_entries)!r}"
                )
    hooks_dir = package_root / "hooks"
    hooks_metadata = _lstat(hooks_dir)
    if hooks_metadata is None or not stat.S_ISDIR(hooks_metadata.st_mode) or hooks_dir.is_symlink():
        errors.append(f"claude platform hooks directory is not regular: {hooks_dir}")
    else:
        try:
            hook_entries = {path.name for path in hooks_dir.iterdir()}
        except OSError as error:
            errors.append(f"claude platform hooks directory could not be listed: {error}")
        else:
            expected_hooks = {"hooks.json", *CLAUDE_HOOK_SCRIPTS}
            if hook_entries != expected_hooks:
                errors.append(
                    "claude platform source has unexpected hook entries: "
                    f"{sorted(hook_entries)!r}"
                )
    for name in (".claude-plugin/plugin.json", "hooks/hooks.json", *[f"hooks/{script}" for script in CLAUDE_HOOK_SCRIPTS]):
        path = package_root / name
        metadata = _lstat(path)
        if metadata is None or not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            errors.append(f"claude platform source file is not regular: {path}")


def _validate_claude_manifest(package_root: Path, errors: list[str]) -> None:
    manifest_path = package_root / ".claude-plugin" / "plugin.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as error:
        errors.append(f"claude package manifest could not be read: {error}")
        return
    except json.JSONDecodeError as error:
        errors.append(f"claude package manifest is not valid JSON: {error.msg}")
        return
    if not isinstance(manifest, dict):
        errors.append("claude package manifest must contain a JSON object")
        return
    _reject_placeholders(manifest, "claude plugin.json", errors)
    if manifest.get("$schema") != CLAUDE_PLUGIN_SCHEMA:
        errors.append("claude package manifest declares an unsupported Claude Code schema")
    if manifest.get("name") != PLUGIN_NAME:
        errors.append(
            f"claude package name must be {PLUGIN_NAME!r}, got {manifest.get('name')!r}"
        )
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("claude package version must be a non-empty string")
    elif version != PLUGIN_VERSION:
        errors.append(
            "claude package version must match the Codex base version "
            f"{PLUGIN_VERSION!r}, got {version!r}"
        )
    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("claude package description must be a non-empty string")
    if manifest.get("license") != "MIT":
        errors.append("claude package manifest license must be 'MIT'")


def _validate_claude_hooks(package_root: Path, errors: list[str]) -> None:
    hooks_path = package_root / "hooks" / "hooks.json"
    spec = _load_json_object(hooks_path, "claude hooks", errors)
    if spec is None:
        return
    hooks = spec.get("hooks")
    if not isinstance(spec, dict) or not isinstance(hooks, dict) or set(hooks) != {"SessionStart", "PreCompact"}:
        errors.append("claude hooks must wire exactly SessionStart and PreCompact")
        return
    expected_matchers = {"SessionStart": "startup|resume|clear|compact|fork", "PreCompact": "manual|auto"}
    seen_scripts = {"SessionStart": set(), "PreCompact": set()}
    for event in ("SessionStart", "PreCompact"):
        entries = hooks.get(event)
        if not isinstance(entries, list) or not entries:
            errors.append(f"claude hooks event {event!r} must declare at least one entry")
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                errors.append(f"claude hooks event {event!r} entry must be an object")
                continue
            if entry.get("matcher") != expected_matchers[event]:
                errors.append(f"claude hooks event {event!r} matcher must be {expected_matchers[event]!r}")
            subhooks = entry.get("hooks")
            if not isinstance(subhooks, list) or not subhooks:
                errors.append(f"claude hooks event {event!r} entry must declare hooks")
                continue
            for hook in subhooks:
                if not isinstance(hook, dict) or hook.get("type") != "command":
                    errors.append(f"claude hooks event {event!r} hook must be a command hook")
                    continue
                command = hook.get("command")
                if not isinstance(command, str) or "${CLAUDE_PLUGIN_ROOT}" not in command:
                    errors.append(f"claude hooks event {event!r} command must use ${{CLAUDE_PLUGIN_ROOT}}")
                    continue
                for script in CLAUDE_HOOK_SCRIPTS:
                    if script in command:
                        seen_scripts[event].add(script)
    for event in ("SessionStart", "PreCompact"):
        for script in CLAUDE_HOOK_SCRIPTS:
            if script not in seen_scripts[event]:
                errors.append(f"claude hooks event {event!r} must wire {script}")
    for script in CLAUDE_HOOK_SCRIPTS:
        path = package_root / "hooks" / script
        contents = _read_overlay_text(path, f"claude hook script {script!r}", errors)
        if contents is None:
            continue
        if "CLAUDE_PLUGIN_ROOT" not in contents:
            errors.append(f"claude hook script {script!r} must use CLAUDE_PLUGIN_ROOT")


def _claude_source_inventory(root: Path) -> list[tuple[str, Path]]:
    """Walk the Claude contract roster independently of the package builder."""

    package_root = root / "plugins" / "expskill"
    paths: list[tuple[str, Path]] = []

    def add(path: Path) -> None:
        relative = path.relative_to(root).as_posix()
        metadata = os.lstat(path)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError(f"source is not a regular file: {path}")
        paths.append((relative, path))

    def walk(directory: Path) -> None:
        metadata = os.lstat(directory)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"source directory is not regular: {directory}")
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            child_metadata = os.lstat(child)
            if stat.S_ISLNK(child_metadata.st_mode):
                raise OSError(f"source entry must not be a symlink: {child}")
            if stat.S_ISDIR(child_metadata.st_mode):
                walk(child)
            elif stat.S_ISREG(child_metadata.st_mode):
                relative = child.relative_to(directory)
                if "__pycache__" not in relative.parts and child.suffix not in {".pyc", ".pyo"}:
                    add(child)
            else:
                raise OSError(f"source entry is not regular: {child}")

    for tree in COPY_TREES:
        walk(package_root / tree)
    for relative in COPY_FILES:
        add(package_root / relative)
    walk(package_root / "content" / "third-party")
    claude_root = package_root / "claude"
    add(claude_root / ".claude-plugin" / "plugin.json")
    for script in ("hooks.json", *CLAUDE_HOOK_SCRIPTS):
        add(claude_root / "hooks" / script)
    add(root / "scripts/artifact_contract.py")
    add(root / "scripts/build_claude_package.py")
    return sorted(paths, key=lambda item: item[0])


def _claude_artifact_inventory(
    artifact: Path,
) -> tuple[dict[str, os.stat_result], list[str]]:
    """Enumerate every Claude artifact entry without following symlinks."""

    entries: dict[str, os.stat_result] = {}
    errors: list[str] = []
    try:
        root_metadata = os.lstat(artifact)
    except OSError as error:
        return {}, [f"claude artifact root cannot be inspected: {error}"]
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        return {}, [f"claude artifact root must be a regular directory: {artifact}"]
    pending = [artifact]
    while pending:
        current = pending.pop()
        try:
            children = sorted(current.iterdir(), key=lambda item: item.name)
        except OSError as error:
            errors.append(f"claude artifact directory cannot be listed: {current}: {error}")
            continue
        for child in children:
            relative = child.relative_to(artifact).as_posix()
            try:
                metadata = os.lstat(child)
            except OSError as error:
                errors.append(f"claude artifact entry cannot be inspected: {child}: {error}")
                continue
            entries[relative] = metadata
            if stat.S_ISLNK(metadata.st_mode):
                errors.append(f"claude artifact entry must not be a symlink: {child}")
            elif stat.S_ISDIR(metadata.st_mode):
                pending.append(child)
            elif not stat.S_ISREG(metadata.st_mode):
                errors.append(f"claude artifact entry must be regular: {child}")
    return entries, errors


def _validate_built_claude_artifact(
    repository_root: Path,
    artifact: Path,
    errors: list[str],
) -> None:
    """Validate the exact built Claude bytes, provenance, inventory, and metadata."""

    expected_files: dict[str, bytes] = {}
    package_root = repository_root / "plugins" / "expskill"
    claude_root = package_root / "claude"
    try:
        manifest = json.loads((claude_root / ".claude-plugin" / "plugin.json").read_bytes().decode("utf-8"))
        expected_files[".claude-plugin/marketplace.json"] = (
            json.dumps(claude_marketplace_manifest(manifest), ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
        for relative, source in _claude_source_inventory(repository_root):
            output_relative = _claude_artifact_output_relative(relative)
            if output_relative is not None:
                expected_files[output_relative] = source.read_bytes()
        expected_inputs = [
            {"path": relative, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
            for relative, source in _claude_source_inventory(repository_root)
        ]
    except (OSError, ClaudeBuildError, RuntimeError) as error:
        errors.append(f"claude artifact inputs could not be inventoried: {error}")
        return

    provenance_path = artifact / "plugins" / "expskill" / "provenance.json"
    provenance: object | None = None
    expected_files["plugins/expskill/provenance.json"] = claude_provenance(expected_inputs)
    try:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        errors.append(f"claude artifact provenance is invalid: {error}")
    if not isinstance(provenance, dict):
        errors.append("claude artifact provenance must be a JSON object")
    else:
        if set(provenance) != {"schema_version", "inputs"}:
            errors.append("claude artifact provenance must contain exactly schema_version and inputs")
        if provenance.get("schema_version") != CLAUDE_PROVENANCE_SCHEMA_VERSION:
            errors.append(
                "claude artifact provenance schema_version must be "
                f"{CLAUDE_PROVENANCE_SCHEMA_VERSION!r}"
            )
        inputs = provenance.get("inputs")
        if not isinstance(inputs, list):
            errors.append("claude artifact provenance inputs must be a list")
        else:
            normalized_inputs: list[dict[str, str]] = []
            for index, entry in enumerate(inputs):
                if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                    errors.append(f"claude artifact provenance input {index} is malformed")
                    continue
                path = entry.get("path")
                digest = entry.get("sha256")
                if not isinstance(path, str) or not isinstance(digest, str):
                    errors.append(f"claude artifact provenance input {index} has invalid fields")
                    continue
                normalized_inputs.append({"path": path, "sha256": digest})
            if [item["path"] for item in normalized_inputs] != sorted(
                item["path"] for item in normalized_inputs
            ):
                errors.append("claude artifact provenance paths must be sorted")
            if len({item["path"] for item in normalized_inputs}) != len(normalized_inputs):
                errors.append("claude artifact provenance paths must be unique")
            if normalized_inputs != expected_inputs:
                errors.append("claude artifact provenance digests do not match every expected input")
    expected_paths: set[str] = set(expected_files)
    expected_entries = set(expected_paths)
    for relative in expected_paths:
        parent = Path(relative).parent
        while parent != Path("."):
            expected_entries.add(parent.as_posix())
            parent = parent.parent
    actual_entries, inventory_errors = _claude_artifact_inventory(artifact)
    errors.extend(inventory_errors)
    try:
        artifact_metadata = os.lstat(artifact)
    except OSError as error:
        artifact_metadata = None
        errors.append(f"claude artifact root cannot be read for metadata: {error}")
    if artifact_metadata is not None:
        if stat.S_IMODE(artifact_metadata.st_mode) != ARTIFACT_DIRECTORY_MODE:
            errors.append("claude artifact root has non-normalized mode")
        if artifact_metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append("claude artifact root has non-normalized mtime")
    actual_paths = set(actual_entries)
    for relative in sorted(actual_paths - expected_entries):
        errors.append(f"claude artifact contains unexpected entry: {relative}")
    for relative in sorted(expected_entries - actual_paths):
        errors.append(f"claude artifact is missing entry: {relative}")
    for relative, metadata in actual_entries.items():
        if stat.S_ISDIR(metadata.st_mode):
            expected_mode = ARTIFACT_DIRECTORY_MODE
        elif stat.S_ISREG(metadata.st_mode):
            expected_mode = ARTIFACT_FILE_MODE
        else:
            continue
        if stat.S_IMODE(metadata.st_mode) != expected_mode:
            errors.append(f"claude artifact entry {relative} has non-normalized mode")
        if metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append(f"claude artifact entry {relative} has non-normalized mtime")
    for relative, expected in expected_files.items():
        path = artifact / relative
        try:
            actual = path.read_bytes()
        except OSError as error:
            errors.append(f"claude artifact file {relative} could not be read: {error}")
            continue
        if actual != expected:
            errors.append(f"claude artifact file {relative} does not match its accepted bytes")


def _validate_claude_shared_skills(
    canonical_root: Path,
    artifact: Path,
    errors: list[str],
    skill_names: tuple[str, ...],
) -> None:
    skills_entry = artifact / "plugins" / "expskill" / "skills"
    if not skills_entry.is_dir() or skills_entry.is_symlink():
        errors.append(f"claude shared skills entry is missing: {skills_entry}")
        return
    for name in skill_names:
        label = f"claude shared skill {name!r}"
        canonical_skill = canonical_root / "content" / "skills" / name
        if not canonical_skill.is_dir() or canonical_skill.is_symlink():
            errors.append(f"{label} canonical skill is missing: {canonical_skill}")
            continue
        for source in sorted(canonical_skill.rglob("*")):
            if source.is_dir():
                continue
            if "__pycache__" in source.parts or source.suffix in {".pyc", ".pyo"}:
                continue
            relative = source.relative_to(canonical_skill)
            exposed = skills_entry / name / relative
            try:
                shared = source.read_bytes()
            except OSError as error:
                errors.append(f"{label} canonical file could not be read: {error}")
                continue
            try:
                mirrored = exposed.read_bytes()
            except OSError:
                errors.append(f"{label} is missing: {exposed}")
                continue
            if mirrored != shared:
                errors.append(f"{label} file {relative.as_posix()} is not the exact shared base")


def _validate_claude_package(repository_root: Path, errors: list[str]) -> None:
    package_root = repository_root / "plugins" / "expskill" / "claude"
    if not _validate_claude_root(package_root, errors):
        return
    _validate_claude_platform_source(package_root, errors)
    try:
        skill_names = skill_inventory(repository_root)
    except RenderError as error:
        errors.append(f"claude skills cannot be inventoried: {error}")
        return

    # Platform-owned files are checked in, while shared trees are deliberately
    # validated from a fresh temporary artifact.  Validation therefore
    # exercises the same builder used by releases without mutating this
    # checkout.
    _validate_claude_manifest(package_root, errors)
    _validate_claude_hooks(package_root, errors)
    with tempfile.TemporaryDirectory(prefix="expskill-claude-validate-") as temporary:
        artifact = Path(temporary) / "artifact"
        try:
            build_claude_package(repository_root, artifact)
        except (ClaudeBuildError, OSError) as error:
            errors.append(f"claude artifact could not be built: {error}")
            return
        _validate_built_claude_artifact(repository_root, artifact, errors)
        _validate_claude_shared_skills(
            repository_root / "plugins" / "expskill", artifact, errors, skill_names
        )


ANTIGRAVITY_PLUGIN_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"


def _validate_antigravity_root(package_root: Path, errors: list[str]) -> bool:
    if package_root.is_symlink():
        errors.append(f"antigravity package root must not be a symlink: {package_root}")
        return False
    metadata = _lstat(package_root)
    if metadata is None:
        errors.append(f"antigravity package directory is missing: {package_root}")
        return False
    if not stat.S_ISDIR(metadata.st_mode):
        errors.append(f"antigravity package root must be a directory: {package_root}")
        return False
    try:
        resolved = package_root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        errors.append(f"antigravity package root cannot be resolved: {package_root}: {error}")
        return False
    if resolved != package_root:
        errors.append(f"antigravity package root resolves outside its lexical path: {package_root}")
        return False
    return True


def _validate_antigravity_platform_source(package_root: Path, errors: list[str]) -> None:
    """Reject any checked-in Antigravity platform entry outside the exact source roster."""

    expected = {"plugin.json", "hooks.json", "hooks"}
    try:
        entries = {path.name: path for path in package_root.iterdir()}
    except OSError as error:
        errors.append(f"antigravity platform source could not be listed: {error}")
        return
    unexpected = sorted(set(entries) - expected)
    missing = sorted(expected - set(entries))
    if unexpected:
        errors.append(f"antigravity platform source has unexpected entries: {unexpected!r}")
    if missing:
        errors.append(f"antigravity platform source is missing entries: {missing!r}")
    hooks_dir = package_root / "hooks"
    hooks_metadata = _lstat(hooks_dir)
    if hooks_metadata is None or not stat.S_ISDIR(hooks_metadata.st_mode) or hooks_dir.is_symlink():
        errors.append(f"antigravity platform hooks directory is not regular: {hooks_dir}")
    else:
        try:
            hook_entries = {path.name for path in hooks_dir.iterdir()}
        except OSError as error:
            errors.append(f"antigravity platform hooks directory could not be listed: {error}")
        else:
            expected_hooks = set(ANTIGRAVITY_HOOK_SCRIPTS)
            if hook_entries != expected_hooks:
                errors.append(
                    "antigravity platform source has unexpected hook entries: "
                    f"{sorted(hook_entries)!r}"
                )
    for name in (
        "plugin.json",
        "hooks.json",
        *[f"hooks/{script}" for script in ANTIGRAVITY_HOOK_SCRIPTS],
    ):
        path = package_root / name
        metadata = _lstat(path)
        if metadata is None or not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            errors.append(f"antigravity platform source file is not regular: {path}")


def _validate_antigravity_manifest(package_root: Path, errors: list[str]) -> None:
    manifest_path = package_root / "plugin.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as error:
        errors.append(f"antigravity package manifest could not be read: {error}")
        return
    except json.JSONDecodeError as error:
        errors.append(f"antigravity package manifest is not valid JSON: {error.msg}")
        return
    if not isinstance(manifest, dict):
        errors.append("antigravity package manifest must contain a JSON object")
        return
    _reject_placeholders(manifest, "antigravity plugin.json", errors)
    if manifest.get("$schema") != ANTIGRAVITY_PLUGIN_SCHEMA:
        errors.append("antigravity package manifest declares an unsupported Antigravity schema")
    if manifest.get("name") != PLUGIN_NAME:
        errors.append(
            f"antigravity package name must be {PLUGIN_NAME!r}, got {manifest.get('name')!r}"
        )
    display_name = manifest.get("displayName")
    if not isinstance(display_name, str) or not display_name.strip():
        errors.append("antigravity package displayName must be a non-empty string")
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("antigravity package version must be a non-empty string")
    elif version != PLUGIN_VERSION:
        errors.append(
            "antigravity package version must match the Codex base version "
            f"{PLUGIN_VERSION!r}, got {version!r}"
        )
    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("antigravity package description must be a non-empty string")
    if manifest.get("license") != "MIT":
        errors.append("antigravity package manifest license must be 'MIT'")


def _validate_antigravity_hooks(package_root: Path, errors: list[str]) -> None:
    hooks_path = package_root / "hooks.json"
    spec = _load_json_object(hooks_path, "antigravity hooks", errors)
    if spec is None:
        return
    group = spec.get("expskill-runtime")
    if not isinstance(group, dict) or set(group) != {"SessionStart"}:
        errors.append("antigravity hooks must wire expskill-runtime with SessionStart")
        return
    handlers = group.get("SessionStart")
    if not isinstance(handlers, list) or not handlers:
        errors.append("antigravity hooks SessionStart must declare handlers")
        return
    seen_scripts: set[str] = set()
    for handler in handlers:
        if not isinstance(handler, dict) or handler.get("type") != "command":
            errors.append("antigravity hooks SessionStart entry must be a command hook")
            continue
        command = handler.get("command")
        if not isinstance(command, str) or "./hooks/" not in command:
            errors.append("antigravity hooks SessionStart command must use a relative ./hooks/ path")
            continue
        if "${PLUGIN_ROOT}" in command or "${CLAUDE_PLUGIN_ROOT}" in command:
            errors.append("antigravity hooks SessionStart command must not embed plugin root variables")
            continue
        for script in ANTIGRAVITY_HOOK_SCRIPTS:
            if script in command:
                seen_scripts.add(script)
    for script in ANTIGRAVITY_HOOK_SCRIPTS:
        if script not in seen_scripts:
            errors.append(f"antigravity hooks SessionStart must wire {script}")
    for script in ANTIGRAVITY_HOOK_SCRIPTS:
        path = package_root / "hooks" / script
        contents = _read_overlay_text(path, f"antigravity hook script {script!r}", errors)
        if contents is None:
            continue
        if "PLUGIN_ROOT" not in contents:
            errors.append(f"antigravity hook script {script!r} must support PLUGIN_ROOT")
        if "injectSteps" not in contents or "systemMessage" not in contents:
            errors.append(f"antigravity hook script {script!r} must emit injectSteps systemMessage")


def _antigravity_source_inventory(root: Path) -> list[tuple[str, Path]]:
    """Walk the Antigravity contract roster independently of the package builder."""

    package_root = root / "plugins" / "expskill"
    paths: list[tuple[str, Path]] = []

    def add(path: Path) -> None:
        relative = path.relative_to(root).as_posix()
        metadata = os.lstat(path)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError(f"source is not a regular file: {path}")
        paths.append((relative, path))

    def walk(directory: Path) -> None:
        metadata = os.lstat(directory)
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"source directory is not regular: {directory}")
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            child_metadata = os.lstat(child)
            if stat.S_ISLNK(child_metadata.st_mode):
                raise OSError(f"source entry must not be a symlink: {child}")
            if stat.S_ISDIR(child_metadata.st_mode):
                walk(child)
            elif stat.S_ISREG(child_metadata.st_mode):
                relative = child.relative_to(directory)
                if "__pycache__" not in relative.parts and child.suffix not in {".pyc", ".pyo"}:
                    add(child)
            else:
                raise OSError(f"source entry is not regular: {child}")

    for tree in COPY_TREES:
        walk(package_root / tree)
    for relative in COPY_FILES:
        add(package_root / relative)
    add(package_root / ANTIGRAVITY_README_SOURCE)
    walk(package_root / COPY_LICENSES)
    antigravity_root = package_root / "antigravity"
    for name in ("plugin.json", "hooks.json"):
        add(antigravity_root / name)
    for script in ANTIGRAVITY_HOOK_SCRIPTS:
        add(antigravity_root / "hooks" / script)
    add(root / "scripts/artifact_contract.py")
    add(root / "scripts/build_antigravity_package.py")
    return sorted(paths, key=lambda item: item[0])


def _antigravity_artifact_inventory(
    artifact: Path,
) -> tuple[dict[str, os.stat_result], list[str]]:
    entries: dict[str, os.stat_result] = {}
    errors: list[str] = []
    try:
        root_metadata = os.lstat(artifact)
    except OSError as error:
        return {}, [f"antigravity artifact root cannot be inspected: {error}"]
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        return {}, [f"antigravity artifact root must be a regular directory: {artifact}"]
    pending = [artifact]
    while pending:
        current = pending.pop()
        try:
            children = sorted(current.iterdir(), key=lambda item: item.name)
        except OSError as error:
            errors.append(f"antigravity artifact directory cannot be listed: {current}: {error}")
            continue
        for child in children:
            relative = child.relative_to(artifact).as_posix()
            try:
                metadata = os.lstat(child)
            except OSError as error:
                errors.append(f"antigravity artifact entry cannot be inspected: {child}: {error}")
                continue
            entries[relative] = metadata
            if stat.S_ISLNK(metadata.st_mode):
                errors.append(f"antigravity artifact entry must not be a symlink: {child}")
            elif stat.S_ISDIR(metadata.st_mode):
                pending.append(child)
            elif not stat.S_ISREG(metadata.st_mode):
                errors.append(f"antigravity artifact entry must be regular: {child}")
    return entries, errors


def _validate_built_antigravity_artifact(
    repository_root: Path,
    artifact: Path,
    errors: list[str],
) -> None:
    expected_files: dict[str, bytes] = {}
    try:
        for relative, source in _antigravity_source_inventory(repository_root):
            output_relative = antigravity_artifact_output_relative(relative)
            if output_relative is not None:
                expected_files[output_relative] = source.read_bytes()
        expected_inputs = [
            {"path": relative, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
            for relative, source in _antigravity_source_inventory(repository_root)
        ]
    except (OSError, AntigravityBuildError, RuntimeError) as error:
        errors.append(f"antigravity artifact inputs could not be inventoried: {error}")
        return

    provenance_path = artifact / "provenance.json"
    provenance: object | None = None
    expected_files["provenance.json"] = antigravity_provenance(expected_inputs)
    try:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        errors.append(f"antigravity artifact provenance is invalid: {error}")
    if not isinstance(provenance, dict):
        errors.append("antigravity artifact provenance must be a JSON object")
    else:
        if set(provenance) != {"schema_version", "inputs"}:
            errors.append("antigravity artifact provenance must contain exactly schema_version and inputs")
        if provenance.get("schema_version") != ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION:
            errors.append(
                "antigravity artifact provenance schema_version must be "
                f"{ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION!r}"
            )
        inputs = provenance.get("inputs")
        if not isinstance(inputs, list):
            errors.append("antigravity artifact provenance inputs must be a list")
        else:
            normalized_inputs: list[dict[str, str]] = []
            for index, entry in enumerate(inputs):
                if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                    errors.append(f"antigravity artifact provenance input {index} is malformed")
                    continue
                path = entry.get("path")
                digest = entry.get("sha256")
                if not isinstance(path, str) or not isinstance(digest, str):
                    errors.append(f"antigravity artifact provenance input {index} has invalid fields")
                    continue
                normalized_inputs.append({"path": path, "sha256": digest})
            if [item["path"] for item in normalized_inputs] != sorted(
                item["path"] for item in normalized_inputs
            ):
                errors.append("antigravity artifact provenance paths must be sorted")
            if len({item["path"] for item in normalized_inputs}) != len(normalized_inputs):
                errors.append("antigravity artifact provenance paths must be unique")
            if normalized_inputs != expected_inputs:
                errors.append("antigravity artifact provenance digests do not match every expected input")
    expected_paths: set[str] = set(expected_files)
    expected_entries = set(expected_paths)
    for relative in expected_paths:
        parent = Path(relative).parent
        while parent != Path("."):
            expected_entries.add(parent.as_posix())
            parent = parent.parent
    actual_entries, inventory_errors = _antigravity_artifact_inventory(artifact)
    errors.extend(inventory_errors)
    try:
        artifact_metadata = os.lstat(artifact)
    except OSError as error:
        artifact_metadata = None
        errors.append(f"antigravity artifact root cannot be read for metadata: {error}")
    if artifact_metadata is not None:
        if stat.S_IMODE(artifact_metadata.st_mode) != ARTIFACT_DIRECTORY_MODE:
            errors.append("antigravity artifact root has non-normalized mode")
        if artifact_metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append("antigravity artifact root has non-normalized mtime")
    actual_paths = set(actual_entries)
    for relative in sorted(actual_paths - expected_entries):
        errors.append(f"antigravity artifact contains unexpected entry: {relative}")
    for relative in sorted(expected_entries - actual_paths):
        errors.append(f"antigravity artifact is missing entry: {relative}")
    for relative, metadata in actual_entries.items():
        if stat.S_ISDIR(metadata.st_mode):
            expected_mode = ARTIFACT_DIRECTORY_MODE
        elif stat.S_ISREG(metadata.st_mode):
            expected_mode = ARTIFACT_FILE_MODE
        else:
            continue
        if stat.S_IMODE(metadata.st_mode) != expected_mode:
            errors.append(f"antigravity artifact entry {relative} has non-normalized mode")
        if metadata.st_mtime_ns != ARTIFACT_MTIME:
            errors.append(f"antigravity artifact entry {relative} has non-normalized mtime")
    for relative, expected in expected_files.items():
        path = artifact / relative
        try:
            actual = path.read_bytes()
        except OSError as error:
            errors.append(f"antigravity artifact file {relative} could not be read: {error}")
            continue
        if actual != expected:
            errors.append(f"antigravity artifact file {relative} does not match its accepted bytes")


def _validate_antigravity_shared_skills(
    canonical_root: Path,
    artifact: Path,
    errors: list[str],
    skill_names: tuple[str, ...],
) -> None:
    skills_entry = artifact / "skills"
    if not skills_entry.is_dir() or skills_entry.is_symlink():
        errors.append(f"antigravity shared skills entry is missing: {skills_entry}")
        return
    for name in skill_names:
        label = f"antigravity shared skill {name!r}"
        canonical_skill = canonical_root / "content" / "skills" / name
        if not canonical_skill.is_dir() or canonical_skill.is_symlink():
            errors.append(f"{label} canonical skill is missing: {canonical_skill}")
            continue
        for source in sorted(canonical_skill.rglob("*")):
            if source.is_dir():
                continue
            if "__pycache__" in source.parts or source.suffix in {".pyc", ".pyo"}:
                continue
            relative = source.relative_to(canonical_skill)
            exposed = skills_entry / name / relative
            try:
                shared = source.read_bytes()
            except OSError as error:
                errors.append(f"{label} canonical file could not be read: {error}")
                continue
            try:
                mirrored = exposed.read_bytes()
            except OSError:
                errors.append(f"{label} is missing: {exposed}")
                continue
            if mirrored != shared:
                errors.append(f"{label} file {relative.as_posix()} is not the exact shared base")


def _validate_antigravity_package(repository_root: Path, errors: list[str]) -> None:
    package_root = repository_root / "plugins" / "expskill" / "antigravity"
    if not _validate_antigravity_root(package_root, errors):
        return
    _validate_antigravity_platform_source(package_root, errors)
    try:
        skill_names = skill_inventory(repository_root)
    except RenderError as error:
        errors.append(f"antigravity skills cannot be inventoried: {error}")
        return

    _validate_antigravity_manifest(package_root, errors)
    _validate_antigravity_hooks(package_root, errors)
    with tempfile.TemporaryDirectory(prefix="expskill-antigravity-validate-") as temporary:
        artifact = Path(temporary) / "artifact"
        try:
            build_antigravity_package(repository_root, artifact)
        except (AntigravityBuildError, OSError) as error:
            errors.append(f"antigravity artifact could not be built: {error}")
            return
        _validate_built_antigravity_artifact(repository_root, artifact, errors)
        _validate_antigravity_shared_skills(
            repository_root / "plugins" / "expskill", artifact, errors, skill_names
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the expskill repository contract.")
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--include-main",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="validate the main Codex plugin surface (default: enabled)",
    )
    parser.add_argument(
        "--include-opencode",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="validate the OpenCode package surface (default: enabled)",
    )
    parser.add_argument(
        "--include-hermes",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="validate the Hermes package surface (default: enabled)",
    )
    parser.add_argument(
        "--include-claude",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="validate the Claude Code package surface (default: enabled)",
    )
    parser.add_argument(
        "--include-antigravity",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="validate the Antigravity package surface (default: enabled)",
    )
    args = parser.parse_args(argv)
    errors = validate_repository(
        args.root,
        include_main=args.include_main,
        include_opencode=args.include_opencode,
        include_hermes=args.include_hermes,
        include_claude=args.include_claude,
        include_antigravity=args.include_antigravity,
    )
    if errors:
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Repository contract passed: {Path(args.root).resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
