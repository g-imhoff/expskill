# claude-expskill

ExpSkill's Claude Code marketplace contains the five skills and the session
hooks. Install it with the Claude Code CLI, or pick provider `4` in the README
launcher, which tracks the published `claude-dist` branch.

## Source

`plugins/expskill/content` holds the skills, policies, and third-party notices
shared by every host. `plugins/expskill/claude` holds only the Claude Code
source: the `.claude-plugin/plugin.json` manifest and the `hooks/` sources.

## Build

`scripts/build_claude_package.py` creates the self-contained marketplace: the
plugin under `plugins/expskill` plus the marketplace manifest. It copies each
`SKILL.md` verbatim as a regular file, rejects symlinked inputs and unsafe
output targets, and writes sorted SHA-256 provenance rows for every source that
can affect artifact bytes, including the builder script.

```bash
artifact_root="$(mktemp -d)/claude-marketplace"
python3 scripts/build_claude_package.py "$artifact_root"
claude plugin validate "$artifact_root/plugins/expskill" --strict
claude plugin validate "$artifact_root" --strict
```

The output directory must be explicit and absent. A successful build contains
`.claude-plugin/marketplace.json` and the plugin with `plugin.json`,
`provenance.json`, `skills/`, `hooks/`, `assets/`, and `third-party/`.

## Hooks

The plugin wires `SessionStart` and `PreCompact` to the same authoring and
unslop payloads. `SessionStart` receives the documented JSON
`additionalContext` envelope. `PreCompact` receives plain stdout text because
the CLI rejects a `hookSpecificOutput` envelope for that event. A `compact`
source or any `PreCompact` trigger carries the compaction reminder. Every other
session start carries the session scope.

## Install

Each release publishes the built marketplace to the `claude-dist` branch:

```bash
claude plugin marketplace add https://github.com/g-imhoff/expskill.git#claude-dist
claude plugin install expskill@expskill
```
