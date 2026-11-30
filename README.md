# antigravity-expskill

ExpSkill's Antigravity plugin packages the lifecycle skills, seven subagent
profiles, shared helpers, execution policy, and lifecycle hooks needed by an
Antigravity installation. Install it with the `agy` CLI, or pick provider `5`
in the README launcher, which tracks the published `antigravity-dist` branch.

## Universal source

`plugins/expskill` is the universal source tree. Its `content/skills`,
`content/scripts`, `content/policies`, and third-party notices are shared by
every supported surface. `plugins/expskill/antigravity` contains only native
Antigravity source: `plugin.json`, `agents.json`, `hooks.json`, and the
`hooks/` Python scripts. Generated agents, the skill mirror, and copied
package assets are not maintained by hand in the source tree.

`antigravity/agents.json` is the Antigravity technical overlay. It supplies the
model tier, `commandExecutionPolicy`, tool allowlist per agent, and runtime
paragraph. Shared descriptions and closings live in `content/agents.json`. The
seven instruction bodies live in `content/agents/*.md`. Codex luna roles
(designer, explorer, implementer, planner, test-engineer) map to `inherit` and
Codex sol roles (review, spec) map to `pro`. Read-only roles keep inspection
tools (`view_file`, `list_dir`, `find_by_name`, `grep_search`, `run_command`),
and workspace-write roles add `write_to_file`, `replace_file_content`, and
`multi_replace_file_content`.

## Pure rendering and explicit build

The renderer in `scripts/render_antigravity.py` is pure: it reads the universal
source and returns deterministic agent Markdown without writing files. Each
agent file carries native Antigravity frontmatter (`name`, `description`,
`model`, `mainAgent`, `subagent`, `commandExecutionPolicy`, `tools`) followed
by the canonical body, the authoring instructions, the Antigravity runtime
paragraph, and the canonical closing. Canonical `SKILL.md` files are copied
verbatim.

The explicit-output builder in `scripts/build_antigravity_package.py` creates
the self-contained plugin artifact. It materializes regular files, rejects
symlinked inputs and unsafe output targets, and writes sorted SHA-256
provenance rows for every source that can affect artifact bytes, including
the renderer and builder scripts.

```bash
artifact_root="$(mktemp -d)/antigravity-expskill"
python3 scripts/build_antigravity_package.py "$artifact_root"
agy plugin validate "$artifact_root"
```

The output directory must be explicit and absent. A successful build contains
`plugin.json`, `README.md`, `hooks.json`, `hooks/`, `provenance.json`,
generated `agents/`, the `skills/` mirror, shared `scripts/`, `assets/`, and
third-party licenses. The checked-in source directory is not the generated
artifact.

## Antigravity hooks

The plugin places `hooks.json` at the plugin root and wires `SessionStart` to
the shared authoring-scope and unslop-scope payloads. Each command hook runs
relative to `<plugin-root>`, reads the `SessionStart` event on `stdin`, and
emits an Antigravity `injectSteps` payload containing a persistent
`systemMessage`.

## Antigravity plugin

Validate a locally built plugin, then install a published release (each release
publishes the built plugin to the `antigravity-dist` branch):

```bash
agy plugin install https://github.com/g-imhoff/expskill/tree/antigravity-dist
```

Each skill directory holds a `SKILL.md` that describes one phase. Start a phase
by invoking the skill and following that file. The router skill `use-expskill`
orders the phases.
