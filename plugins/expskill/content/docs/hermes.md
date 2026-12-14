# hermes-expskill

ExpSkill's Hermes Agent Plugins v1 package contains the five skills and the
plugin that adds the writing instructions to the system prompt. Install it
with the Hermes CLI.

## Source

Every supported surface shares `content/skills`, `content/policies`, and the
third-party notices under `plugins/expskill`. `plugins/expskill/hermes` holds
only native Hermes source: `plugin.json`, `plugin.yaml`, and `__init__.py`.

At load time `__init__.py` registers the authoring instructions and the
`unslop` skill as system prompt sections, then registers each skill directory.

## Build

`scripts/build_hermes_package.py` creates the self-contained package. It
copies regular files, rejects symlinked inputs and unsafe output targets, and
writes a sorted SHA-256 provenance row for every source that can affect the
artifact.

```bash
artifact_root="$(mktemp -d)/hermes-expskill"
python3 scripts/build_hermes_package.py "$artifact_root"
hermes plugins validate "$artifact_root"
```

The output directory must be explicit and absent. A successful build contains
the three Hermes source files, `provenance.json`, `skills/`, `assets/`, and
third-party licenses.

## Install

Each release publishes the built package to the `hermes-dist` branch.

```bash
sha="$(git ls-remote https://github.com/g-imhoff/expskill.git hermes-dist | cut -f1 | sort -u)"
hermes plugins install https://github.com/g-imhoff/expskill.git --ref "$sha"
```
