"""Pure renderer for the OpenCode package surface.

Canonical skills live under ``plugins/expskill/content``. OpenCode's command
wrappers are generated output, not sources. This module only reads inputs and
returns deterministic values.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import os
import stat
import sys
from pathlib import Path
from typing import Any, Mapping

sys.dont_write_bytecode = True


CATALOG_SCHEMA_VERSION = "opencode-runtime.v1"
OPENCODE_DESCRIPTION_MAX_LENGTH = 160


class RenderError(RuntimeError):
    """Raised when canonical input cannot be rendered."""


def _reject_symlink_components(path: Path, label: str) -> None:
    candidate = path.expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    current = Path(candidate.anchor)
    for component in candidate.parts[1:]:
        current /= component
        try:
            metadata = os.lstat(current)
        except FileNotFoundError:
            break
        except OSError as error:
            raise RenderError(f"{label} cannot be inspected: {current}: {error}") from error
        if stat.S_ISLNK(metadata.st_mode):
            raise RenderError(f"{label} path component must not be a symlink: {current}")


def repository_root() -> Path:
    return Path(__file__).absolute().parents[1]


def _root(value: Path | str | None) -> Path:
    candidate = Path(value).expanduser() if value is not None else repository_root()
    _reject_symlink_components(candidate, "repository root")
    try:
        return candidate.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise RenderError(f"repository root cannot be resolved: {candidate}: {error}") from error


def _regular_file(path: Path, label: str) -> Path:
    _reject_symlink_components(path, label)
    if path.is_symlink():
        raise RenderError(f"{label} must not be a symlink: {path}")
    if not path.is_file():
        raise RenderError(f"{label} is not a regular file: {path}")
    return path


def _regular_directory(path: Path, label: str) -> Path:
    _reject_symlink_components(path, label)
    if path.is_symlink():
        raise RenderError(f"{label} must not be a symlink: {path}")
    if not path.is_dir():
        raise RenderError(f"{label} is not a regular directory: {path}")
    return path


def _read_text(path: Path, label: str) -> str:
    _regular_file(path, label)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise RenderError(f"{label} could not be read: {error}") from error


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        payload = json.loads(_read_text(path, label))
    except json.JSONDecodeError as error:
        raise RenderError(f"{label} is not valid JSON: {error.msg}") from error
    if not isinstance(payload, dict):
        raise RenderError(f"{label} must contain a JSON object")
    return payload


def _parse_scalar(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        try:
            parsed = ast.literal_eval(value)
        except (SyntaxError, ValueError) as error:
            raise RenderError(f"invalid frontmatter scalar {raw!r}") from error
        if not isinstance(parsed, str):
            raise RenderError(f"frontmatter scalar is not text: {raw!r}")
        return parsed
    return value


def parse_skill_frontmatter(contents: str, skill_name: str) -> dict[str, str]:
    """Parse the small YAML frontmatter subset used by canonical skills."""

    lines = contents.splitlines()
    if not lines or lines[0].strip() != "---":
        raise RenderError(f"skill {skill_name!r} must start with frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as error:
        raise RenderError(f"skill {skill_name!r} frontmatter is not closed") from error

    fields: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            raise RenderError(f"skill {skill_name!r} has unsupported frontmatter indentation")
        key, separator, raw = line.partition(":")
        if not separator or not key:
            raise RenderError(f"skill {skill_name!r} has invalid frontmatter")
        if key in fields:
            raise RenderError(f"skill {skill_name!r} repeats frontmatter key {key!r}")
        if not raw.strip():
            raise RenderError(f"skill {skill_name!r} has unsupported frontmatter mapping {key!r}")
        fields[key] = _parse_scalar(raw)
    name = fields.get("name")
    description = fields.get("description")
    if name != skill_name:
        raise RenderError(f"skill {skill_name!r} frontmatter name must match its directory")
    if not description or not description.strip():
        raise RenderError(f"skill {skill_name!r} has no description")
    return fields


def _skill_inputs(canonical_root: Path) -> list[tuple[str, Path, dict[str, str]]]:
    skills_root = _regular_directory(
        canonical_root / "content" / "skills", "canonical skills directory"
    )
    result: list[tuple[str, Path, dict[str, str]]] = []
    for path in sorted(skills_root.iterdir(), key=lambda item: item.name):
        if path.is_symlink():
            raise RenderError(f"canonical skill entry must not be a symlink: {path}")
        if not path.is_dir():
            continue
        skill_path = path / "SKILL.md"
        contents = _read_text(skill_path, f"canonical skill {path.name!r}")
        result.append((path.name, skill_path, parse_skill_frontmatter(contents, path.name)))
    if not result:
        raise RenderError("canonical skills directory has no skills")
    return result


def skill_inventory(repo_root: Path | str | None = None) -> tuple[str, ...]:
    """Return the sorted canonical skill inventory used for commands."""

    root = _root(repo_root)
    canonical_root = root / "plugins" / "expskill"
    return tuple(item[0] for item in _skill_inputs(canonical_root))


def _yaml_scalar(value: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_./:@+,-]+", value):
        return value
    return json.dumps(value, ensure_ascii=False)


def _command_description(frontmatter: Mapping[str, Any]) -> str:
    """Normalize a skill description to OpenCode's 1-160 character contract."""

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise RenderError("canonical skill description must be non-empty")
    normalized = " ".join(description.split())
    if len(normalized) <= OPENCODE_DESCRIPTION_MAX_LENGTH:
        return normalized
    return normalized[: OPENCODE_DESCRIPTION_MAX_LENGTH - 3].rstrip() + "..."


def _skill_implicit_invocation_policy(skill_path: Path, skill_name: str) -> bool:
    """Read the canonical skill policy used by host-specific command output."""

    # Activation is shared product policy, not a Codex implementation detail.
    try:
        plugin_root = skill_path.parents[3]
    except IndexError as error:
        raise RenderError(f"canonical skill {skill_name!r} path is too shallow") from error
    policy = _read_json(
        plugin_root / "content" / "policies" / "skills.json",
        "canonical skill policy",
    )
    if policy.get("schema_version") != "skill-policies.v1":
        raise RenderError("canonical skill policy has an unsupported schema")
    values = policy.get("allow_implicit_invocation")
    if not isinstance(values, Mapping):
        raise RenderError("canonical skill policy must contain an object")
    expected = set(skill_inventory(plugin_root.parents[1]))
    if set(values) != expected:
        raise RenderError("canonical skill policy inventory diverges from canonical skills")
    value = values.get(skill_name)
    if type(value) is not bool:
        raise RenderError(f"canonical skill {skill_name!r} policy must be a boolean")
    return value

def render_command(
    name: str,
    frontmatter: Mapping[str, Any],
    *,
    allow_implicit_invocation: bool,
) -> str:
    """Render one thin command wrapper from a canonical skill frontmatter."""

    if type(allow_implicit_invocation) is not bool:
        raise RenderError("command activation policy must be a boolean")
    description = _command_description(frontmatter)
    return (
        "---\n"
        f"description: {_yaml_scalar(description)}\n"
        "---\n"
        f"{_command_template(name, frontmatter, allow_implicit_invocation)}"
    )


def _command_template(
    name: str,
    frontmatter: Mapping[str, Any],
    allow_implicit_invocation: bool,
) -> str:
    if type(allow_implicit_invocation) is not bool:
        raise RenderError("command activation policy must be a boolean")
    _command_description(frontmatter)
    activation = "" if allow_implicit_invocation else "This command is explicit-only. "
    return (
        f"Load the `{name}` skill through the skill tool and follow that skill exactly. "
        "Apply it to the following request.\n\n"
        "$ARGUMENTS\n\n"
        f"{activation}With no request above, use the skill's default or the conversation so far.\n"
    )


def render_commands(repo_root: Path | str | None = None) -> dict[str, str]:
    """Render one command wrapper for every canonical skill."""

    root = _root(repo_root)
    canonical_root = root / "plugins" / "expskill"
    return {
        name: render_command(
            name,
            frontmatter,
            allow_implicit_invocation=_skill_implicit_invocation_policy(path, name),
        )
        for name, path, frontmatter in _skill_inputs(canonical_root)
    }


def render_catalog(repo_root: Path | str | None = None) -> dict[str, Any]:
    """Return the machine-readable runtime catalog for generated consumers."""

    root = _root(repo_root)
    canonical_root = root / "plugins" / "expskill"
    commands: dict[str, Any] = {}
    for name, path, frontmatter in _skill_inputs(canonical_root):
        commands[name] = {
            "description": _command_description(frontmatter),
            "template": _command_template(
                name,
                frontmatter,
                _skill_implicit_invocation_policy(path, name),
            ),
        }
    return {
        "schema_version": CATALOG_SCHEMA_VERSION,
        "commands": commands,
    }


def render_runtime_catalog(repo_root: Path | str | None = None) -> str:
    return json.dumps(render_catalog(repo_root), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render_all(repo_root: Path | str | None = None) -> dict[str, str]:
    """Render all generated package documents keyed by publish-relative path."""

    return {
        **{f"commands/{name}.md": text for name, text in render_commands(repo_root).items()},
        "catalog.json": render_runtime_catalog(repo_root),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render OpenCode package documents without writing files.")
    parser.add_argument("--root", type=Path, default=None, help="repository root (defaults to this checkout)")
    arguments = parser.parse_args(argv)
    try:
        payload = render_all(arguments.root)
    except RenderError as error:
        print(f"render error: {error}", file=sys.stderr)
        return 1
    print(json.dumps({key: len(value) for key, value in sorted(payload.items())}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
