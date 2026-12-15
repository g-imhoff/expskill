# antigravity-expskill

ExpSkill's Antigravity plugin packages the ExpSkill skills and `SessionStart`
hooks. Install it with the `agy` CLI, or pick provider `5` in the README
launcher, which tracks the published `antigravity-dist` branch.

```bash
agy plugin install https://github.com/g-imhoff/expskill/tree/antigravity-dist
```

Each skill directory holds a `SKILL.md`. Invoke the skill and follow that file.

## Source

`plugins/expskill` is the universal source tree. Its `content/skills`,
`content/policies`, and third-party notices are shared by every supported
surface. `plugins/expskill/antigravity` contains only native Antigravity
source: `plugin.json`, `hooks.json`, and the `hooks/` Python scripts.

## Build

`scripts/build_antigravity_package.py` creates the self-contained plugin. It
copies every `SKILL.md` verbatim, materializes regular files, rejects symlinked
inputs and unsafe output targets, and writes sorted SHA-256 provenance rows for
every source that can affect artifact bytes.

```bash
artifact_root="$(mktemp -d)/antigravity-expskill"
python3 scripts/build_antigravity_package.py "$artifact_root"
agy plugin validate "$artifact_root"
```

The output directory must be explicit and absent. A successful build contains
`plugin.json`, `README.md`, `hooks.json`, `hooks/`, `provenance.json`,
`skills/`, `assets/`, and `third-party/licenses/`.

## Hooks

`hooks.json` sits at the plugin root and wires `SessionStart` to the shared
authoring-scope and unslop-scope payloads. Each command hook runs relative to
the plugin root, reads the `SessionStart` event on `stdin`, and emits an
Antigravity `injectSteps` payload containing a persistent `systemMessage`.
