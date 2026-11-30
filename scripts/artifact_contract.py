"""Public declarative contract for the generated host artifacts.

The builder and validator deliberately consume this small module instead of
sharing private implementation helpers.  It describes the source roster,
published layout, and canonical provenance representation; each consumer is
responsible for independently walking and checking the bytes.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, Sequence


PROVENANCE_SCHEMA_VERSION = "opencode-provenance.v2"
CODEX_PROVENANCE_SCHEMA_VERSION = "codex-provenance.v1"
CLAUDE_PROVENANCE_SCHEMA_VERSION = "claude-provenance.v1"
HERMES_PROVENANCE_SCHEMA_VERSION = "hermes-provenance.v1"
ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION = "antigravity-provenance.v1"
PLATFORM_FILES = ("agents.json", "package.json", "README.md", "LICENSE", "index.js")
PLATFORM_SOURCE_FILES = ("agents.json", "package.json", "LICENSE", "index.js")
PLATFORM_PLUGIN_DIRECTORY = "plugins"
PLATFORM_PLUGIN_FILES = ("authoring.js", "execution-policy.js", "unslop-v2.ts", "unslop.js")
HERMES_PLATFORM_FILES = ("plugin.json", "agents.json", "plugin.yaml", "__init__.py")
ANTIGRAVITY_PLATFORM_FILES = ("plugin.json", "hooks.json")
ANTIGRAVITY_HOOK_SCRIPTS = ("inject_authoring.py", "inject_unslop.py")
ANTIGRAVITY_README_SOURCE = Path("content/docs/antigravity.md")
OPENCODE_README_SOURCE = Path("content/docs/opencode.md")
# These are canonical source paths.  The target-relative paths are deliberately
# separate: host packages may render a conventional top-level runtime layout
# without creating a second authored source tree.
COPY_TREES = (Path("content/skills"), Path("content/scripts"))
COPY_TREE_OUTPUTS = {
    Path("content/skills"): Path("skills"),
    Path("content/scripts"): Path("scripts"),
}
COPY_FILES = (
    Path("content/policies/execution-policy.json"),
    Path("content/policies/skills.json"),
    Path("content/policies/unslop-runtime.json"),
    Path("content/policies/authoring-runtime.json"),
)
COPY_FILE_OUTPUTS = {
    Path("content/policies/execution-policy.json"): Path("assets/execution-policy.json"),
    Path("content/policies/skills.json"): Path("assets/skill-policies.json"),
    Path("content/policies/unslop-runtime.json"): Path("assets/unslop-runtime.json"),
    Path("content/policies/authoring-runtime.json"): Path("assets/authoring-runtime.json"),
}
COPY_LICENSES = Path("content/third-party/licenses")
COPY_LICENSES_OUTPUT = Path("third-party/licenses")
CLAUDE_HOOK_FILES = ("hooks.json", "inject_authoring.py", "inject_unslop.py")
CLAUDE_POLICY_ASSET_OUTPUTS = {
    "execution-policy.json": "execution-policy.json",
    "skills.json": "skill-policies.json",
    "unslop-runtime.json": "unslop-runtime.json",
    "authoring-runtime.json": "authoring-runtime.json",
}
ARTIFACT_DIRECTORY_MODE = 0o755
ARTIFACT_FILE_MODE = 0o644
ARTIFACT_MTIME = 0


def artifact_output_relative(source_relative: str | os.PathLike[str]) -> str | None:
    """Map a repository source path to its published artifact path."""

    try:
        lexical = os.fspath(source_relative)
    except TypeError:
        return None
    # A str subclass can override lexical methods such as ``split``.  Do not
    # let those overrides influence the contract's exact path checks.
    if type(lexical) is not str:
        return None

    # Validate the exact text returned by os.fspath before Path can normalize
    # any lexical spelling.  The artifact contract uses portable forward
    # slash paths, so backslashes and NULs are never valid source text.
    if not lexical or "\\" in lexical or "\x00" in lexical:
        return None
    components = lexical.split("/")
    absolute = lexical.startswith("/") or (
        len(lexical) >= 3 and lexical[1] == ":" and lexical[2] == "/"
    )
    if absolute or any(component in {"", ".", ".."} for component in components):
        return None

    relative = Path(*components)
    package_marker = Path("plugins") / "expskill"
    if relative.parts[:2] != package_marker.parts:
        return None
    within = Path(*relative.parts[2:])
    for source_root, output_root in COPY_TREE_OUTPUTS.items():
        if within == source_root:
            return output_root.as_posix()
        if len(within.parts) > len(source_root.parts) and within.parts[: len(source_root.parts)] == source_root.parts:
            return (output_root / Path(*within.parts[len(source_root.parts) :])).as_posix()
    if within in COPY_FILE_OUTPUTS:
        return COPY_FILE_OUTPUTS[within].as_posix()
    if within == OPENCODE_README_SOURCE:
        return "README.md"
    if len(within.parts) > len(COPY_LICENSES.parts) and within.parts[: len(COPY_LICENSES.parts)] == COPY_LICENSES.parts:
        return (COPY_LICENSES_OUTPUT / Path(*within.parts[len(COPY_LICENSES.parts) :])).as_posix()
    if (
        len(within.parts) == 3
        and within.parts[0] == "opencode"
        and within.parts[1] == PLATFORM_PLUGIN_DIRECTORY
        and within.parts[2] in PLATFORM_PLUGIN_FILES
    ):
        return Path(*within.parts[1:]).as_posix()
    if (
        len(within.parts) == 2
        and within.parts[0] == "opencode"
        and within.parts[1] in PLATFORM_FILES
    ):
        return within.parts[1]
    if (
        len(within.parts) == 2
        and within.parts[0] == "hermes"
        and within.parts[1] in HERMES_PLATFORM_FILES
    ):
        return within.parts[1]
    return None


def claude_artifact_output_relative(source_relative: str | os.PathLike[str]) -> str | None:
    """Map a repository source path to its Claude marketplace artifact path."""

    try:
        lexical = os.fspath(source_relative)
    except TypeError:
        return None
    # A str subclass can override lexical methods such as ``split``.  Do not
    # let those overrides influence the contract's exact path checks.
    if type(lexical) is not str:
        return None

    # Validate the exact text returned by os.fspath before Path can normalize
    # any lexical spelling.  The artifact contract uses portable forward
    # slash paths, so backslashes and NULs are never valid source text.
    if not lexical or "\\" in lexical or "\x00" in lexical:
        return None
    components = lexical.split("/")
    absolute = lexical.startswith("/") or (
        len(lexical) >= 3 and lexical[1] == ":" and lexical[2] == "/"
    )
    if absolute or any(component in {"", ".", ".."} for component in components):
        return None

    relative = Path(*components)
    package_marker = Path("plugins") / "expskill"
    if relative.parts[:2] != package_marker.parts:
        return None
    within = Path(*relative.parts[2:])
    plugin_prefix = Path("plugins") / "expskill"
    content_skills = Path("content") / "skills"
    content_scripts = Path("content") / "scripts"
    content_third_party = Path("content") / "third-party"
    if within == content_skills or (
        len(within.parts) > len(content_skills.parts)
        and within.parts[: len(content_skills.parts)] == content_skills.parts
    ):
        rest = Path(*within.parts[len(content_skills.parts) :])
        return (plugin_prefix / "skills" / rest).as_posix() if rest.parts else (plugin_prefix / "skills").as_posix()
    if within == content_scripts or (
        len(within.parts) > len(content_scripts.parts)
        and within.parts[: len(content_scripts.parts)] == content_scripts.parts
    ):
        rest = Path(*within.parts[len(content_scripts.parts) :])
        return (plugin_prefix / "scripts" / rest).as_posix() if rest.parts else (plugin_prefix / "scripts").as_posix()
    if within == content_third_party or (
        len(within.parts) > len(content_third_party.parts)
        and within.parts[: len(content_third_party.parts)] == content_third_party.parts
    ):
        rest = Path(*within.parts[len(content_third_party.parts) :])
        return (plugin_prefix / "third-party" / rest).as_posix() if rest.parts else (plugin_prefix / "third-party").as_posix()
    if len(within.parts) == 3 and within.parts[0] == "content" and within.parts[1] == "policies":
        mapped = CLAUDE_POLICY_ASSET_OUTPUTS.get(within.parts[2])
        if mapped is not None:
            return (plugin_prefix / "assets" / mapped).as_posix()
        return None
    if within == Path("claude") / ".claude-plugin" / "plugin.json":
        return (plugin_prefix / ".claude-plugin" / "plugin.json").as_posix()
    if (
        len(within.parts) == 3
        and within.parts[0] == "claude"
        and within.parts[1] == "hooks"
        and within.parts[2] in CLAUDE_HOOK_FILES
    ):
        return (plugin_prefix / "hooks" / within.parts[2]).as_posix()
    return None


def canonical_provenance(inputs: Sequence[Mapping[str, str]]) -> bytes:
    """Return the exact UTF-8 bytes required for ``provenance.json``."""

    import json

    payload = {"schema_version": PROVENANCE_SCHEMA_VERSION, "inputs": list(inputs)}
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def hermes_provenance(inputs: Sequence[Mapping[str, str]]) -> bytes:
    """Return the exact UTF-8 bytes required for the Hermes ``provenance.json``."""

    import json

    payload = {"schema_version": HERMES_PROVENANCE_SCHEMA_VERSION, "inputs": list(inputs)}
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def claude_provenance(inputs: Sequence[Mapping[str, str]]) -> bytes:
    """Return the exact UTF-8 bytes required for the Claude ``provenance.json``."""

    import json

    payload = {"schema_version": CLAUDE_PROVENANCE_SCHEMA_VERSION, "inputs": list(inputs)}
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def antigravity_artifact_output_relative(source_relative: str | os.PathLike[str]) -> str | None:
    """Map a repository source path to its Antigravity plugin artifact path."""

    try:
        lexical = os.fspath(source_relative)
    except TypeError:
        return None
    if type(lexical) is not str:
        return None
    if not lexical or "\\" in lexical or "\x00" in lexical:
        return None
    components = lexical.split("/")
    absolute = lexical.startswith("/") or (
        len(lexical) >= 3 and lexical[1] == ":" and lexical[2] == "/"
    )
    if absolute or any(component in {"", ".", ".."} for component in components):
        return None

    relative = Path(*components)
    package_marker = Path("plugins") / "expskill"
    if relative.parts[:2] != package_marker.parts:
        return None
    within = Path(*relative.parts[2:])
    for source_root, output_root in COPY_TREE_OUTPUTS.items():
        if within == source_root:
            return output_root.as_posix()
        if len(within.parts) > len(source_root.parts) and within.parts[: len(source_root.parts)] == source_root.parts:
            return (output_root / Path(*within.parts[len(source_root.parts) :])).as_posix()
    if within in COPY_FILE_OUTPUTS:
        return COPY_FILE_OUTPUTS[within].as_posix()
    if within == ANTIGRAVITY_README_SOURCE:
        return "README.md"
    if len(within.parts) > len(COPY_LICENSES.parts) and within.parts[: len(COPY_LICENSES.parts)] == COPY_LICENSES.parts:
        return (COPY_LICENSES_OUTPUT / Path(*within.parts[len(COPY_LICENSES.parts) :])).as_posix()
    if (
        len(within.parts) == 2
        and within.parts[0] == "antigravity"
        and within.parts[1] in ANTIGRAVITY_PLATFORM_FILES
    ):
        return within.parts[1]
    if (
        len(within.parts) == 3
        and within.parts[0] == "antigravity"
        and within.parts[1] == "hooks"
        and within.parts[2] in ANTIGRAVITY_HOOK_SCRIPTS
    ):
        return (Path("hooks") / within.parts[2]).as_posix()
    return None


def antigravity_provenance(inputs: Sequence[Mapping[str, str]]) -> bytes:
    """Return the exact UTF-8 bytes required for the Antigravity ``provenance.json``."""

    import json

    payload = {"schema_version": ANTIGRAVITY_PROVENANCE_SCHEMA_VERSION, "inputs": list(inputs)}
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
