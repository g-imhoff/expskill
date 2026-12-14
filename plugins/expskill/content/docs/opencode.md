# opencode-expskill

ExpSkill's OpenCode npm package contains the skills, command wrappers, and
hooks needed by an OpenCode installation.

## Install

Add the published package to an OpenCode project:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugin": ["opencode-expskill"]
}
```

```bash
opencode plugin add opencode-expskill
```

The package root exports the native OpenCode v1 `ExpSkillPlugin`, which
registers the bundled commands and skills through its config hook and composes
the authoring and unslop hooks. `UnslopPlugin` is also a named export. All
plugins resolve their bundled assets relative to the installed package.

## Source

`plugins/expskill` is the universal source tree. Its `content/skills`,
`content/policies`, and third-party notices are shared by every supported
surface. `plugins/expskill/opencode` contains only native OpenCode package
source: `package.json`, `index.js`, the plugins, and the license. Generated
commands, the runtime catalog, and copied package assets are not maintained by
hand in the source tree.

## Build

`scripts/render_opencode.py` is pure: it reads the universal source and returns
the command Markdown and the runtime catalog without writing files.
`scripts/build_opencode_package.py` creates the self-contained npm artifact. It
materializes regular files, rejects symlinked inputs and unsafe output targets,
and writes sorted SHA-256 provenance rows for every source that can affect
artifact bytes.

```bash
artifact_root="$(mktemp -d)/opencode-expskill"
python3 scripts/build_opencode_package.py "$artifact_root"
pack_dir="$(mktemp -d)"
npm pack "$artifact_root" --pack-destination "$pack_dir"
npm publish "$pack_dir"/opencode-expskill-*.tgz
rm -rf "$artifact_root" "$pack_dir"
```

The output directory must be explicit and absent. A successful build contains
`catalog.json`, `provenance.json`, generated `commands/`, copied universal
assets, and the native OpenCode source files.

## License

ExpSkill is available under the MIT License. Notices for adapted third-party
skills are retained in `third-party/licenses/` in the built artifact.
