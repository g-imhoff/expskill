from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.build_cache import checkout_copy, shared_artifact

ROOT = Path(__file__).resolve().parents[1]

NODE = shutil.which("node")
needs_node = unittest.skipUnless(NODE, "node is required for opencode plugin runtime tests")

UNSLP_CASE = r"""
import(%s).then(async (module) => {
  const assert = (name, condition) => {
    console.log((condition ? 'ok:' : 'FAIL:') + name);
    if (!condition) process.exitCode = 1;
  };
  assert(
    'exact-module-export-keys',
    JSON.stringify(Object.keys(module).sort()) === JSON.stringify(['UnslopPlugin', 'default']) &&
      typeof module.UnslopPlugin === 'function' &&
      typeof module.default === 'object' &&
      typeof module.default?.id === 'string' &&
      typeof module.default?.server === 'function' &&
      module.default.server === module.UnslopPlugin
  );
  const hooks = await module.default.server({});
  const transform = hooks['experimental.chat.system.transform'];
  const compacting = hooks['experimental.session.compacting'];

  const firstOutput = { system: ['base instructions'] };
  await transform({ sessionID: 's1' }, firstOutput);
  const firstText = firstOutput.system.join('\n');
  const match = firstText.match(/(?:^|\n)<unslop-scope>\n([\s\S]*?)\n<\/unslop-scope>(?:$|\n)/);
  const openingTags = firstText.match(/^<unslop-scope>$/gm) ?? [];
  const closingTags = firstText.match(/^<\/unslop-scope>$/gm) ?? [];
  assert(
    'well-formed-marker',
    match !== null &&
      openingTags.length === 1 &&
      closingTags.length === 1 &&
      !firstText.includes('<<unslop-scope>>') &&
      !firstText.includes('</<unslop-scope>>')
  );
  const payload = match?.[1] ?? '';
  const completeBlock = `<unslop-scope>\n${payload}\n</unslop-scope>`;
  assert('under-limit', completeBlock.length <= 5000);
  assert('load-skill-at-start', payload.includes(process.env.EXPSKILL_TEST_UNSLOP_SCOPE));
  assert('load-skill-after-compaction', payload.includes('$expskill:unslop'));
  assert('compact-load-instruction', completeBlock.length < 500 && !payload.includes(process.env.EXPSKILL_TEST_UNSLOP_BODY));

  const firstSnapshot = JSON.stringify(firstOutput.system);
  await transform({ sessionID: 's1' }, firstOutput);
  assert('dedup-current-output', JSON.stringify(firstOutput.system) === firstSnapshot);

  const freshOutput = { system: ['fresh request instructions'] };
  await transform({ sessionID: 's1' }, freshOutput);
  const freshText = freshOutput.system.join('\n');
  assert('inject-fresh-request', freshText.includes('\n<unslop-scope>\n'));
  assert('one-block-per-output', (freshText.match(/<unslop-scope>/g) ?? []).length === 1);

  const context = { context: [] };
  await compacting({}, context);
  assert('compacting', context.context.length === 1 && context.context[0].includes(process.env.EXPSKILL_TEST_UNSLOP_REMINDER));
  const afterCompaction = { system: ['compacted request instructions'] };
  await transform({ sessionID: 's1' }, afterCompaction);
  assert('reload-after-compaction', afterCompaction.system[0].includes(process.env.EXPSKILL_TEST_UNSLOP_SCOPE));
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

UNSLP_MISSING_SKILL_CASE = """
import(%s).then(async (module) => {
  const hooks = await module.default.server({});
  const output = { system: ['base instructions'] };
  await hooks['experimental.chat.system.transform']({ sessionID: 'missing' }, output);
  const unchanged = output.system.length === 1 && output.system[0] === 'base instructions';
  console.log((unchanged ? 'ok:' : 'FAIL:') + 'missing-skill-noop');
  if (!unchanged) process.exitCode = 1;
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

EXTRA_EXPORTS_CASE = r"""
import(%s).then((module) => {
  const expected = ['UnslopPlugin'];
  const actual = Object.keys(module).sort();
  const rejected = JSON.stringify(actual) !== JSON.stringify(expected);
  console.log((rejected ? 'ok:' : 'FAIL:') + 'rejects-non-function-exports');
  if (!rejected) process.exitCode = 1;
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

NATIVE_ROOT_CASE = r"""
import(%s).then(async (module) => {
  const fs = await import('node:fs/promises');
  const path = await import('node:path');
  const url = await import('node:url');
  const assert = (name, condition) => {
    console.log((condition ? 'ok:' : 'FAIL:') + name);
    if (!condition) process.exitCode = 1;
  };
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const pluginUrl = process.env.EXPSKILL_TEST_PLUGIN_URL;
  const packageRoot = path.dirname(url.fileURLToPath(pluginUrl));
  const catalog = JSON.parse(await fs.readFile(path.join(packageRoot, 'catalog.json'), 'utf8'));
  const expectedCommands = Object.keys(catalog.commands).sort();
  assert(
    'root-export-shape',
    JSON.stringify(Object.keys(module).sort()) ===
      JSON.stringify(['ExpSkillPlugin', 'UnslopPlugin', 'default']) &&
      typeof module.ExpSkillPlugin === 'function' &&
      typeof module.UnslopPlugin === 'function' &&
      typeof module.default === 'object' &&
      module.default.id === 'opencode-expskill' &&
      module.default.server === module.ExpSkillPlugin,
  );

  const hooks = await module.default.server({});
  assert(
    'composed-hooks',
    typeof hooks.config === 'function' &&
      typeof hooks['experimental.chat.system.transform'] === 'function' &&
      typeof hooks['experimental.session.compacting'] === 'function',
  );
  assert('catalog-inventory-shape', expectedCommands.length === 6);

  const userCommand = { description: 'user command', template: 'user template' };
  const config = {
    $schema: 'https://opencode.ai/config.json',
    model: 'user/provider-model',
    permission: { edit: 'deny' },
    command: { [expectedCommands[0]]: userCommand, unrelated: { template: 'keep' } },
    skills: { paths: [path.join(packageRoot, 'custom-skills')] },
  };
  const originalUnrelated = clone({
    $schema: config.$schema,
    model: config.model,
    permission: config.permission,
    unrelatedCommand: config.command.unrelated,
    customSkillPath: config.skills.paths[0],
  });
  await hooks.config(config);
  assert(
    'all-catalog-commands',
    Object.keys(config.command).filter((name) => name !== 'unrelated').length === expectedCommands.length &&
      expectedCommands.every((name) => name in config.command),
  );
  assert(
    'catalog-values-preserved',
    expectedCommands.filter((name) => name !== expectedCommands[0]).every(
      (name) => JSON.stringify(config.command[name]) === JSON.stringify(catalog.commands[name]),
    ),
  );
  assert('user-command-wins', config.command[expectedCommands[0]] === userCommand);
  const bundledSkills = path.join(packageRoot, 'skills');
  assert(
    'bundled-skills-path',
    config.skills.paths.filter((entry) => entry === bundledSkills).length === 1 &&
      config.skills.paths.at(-1) === bundledSkills &&
      !config.skills.paths.some((entry) => entry.includes('/plugins/expskill/skills')),
  );
  const duplicatePathConfig = {
    command: {},
    skills: { paths: [bundledSkills, bundledSkills, bundledSkills + '/'] },
  };
  await hooks.config(duplicatePathConfig);
  assert(
    'bundled-skills-path-deduplicated',
    JSON.stringify(duplicatePathConfig.skills.paths) === JSON.stringify([bundledSkills]),
  );
  const duplicatePathSnapshot = JSON.stringify(duplicatePathConfig);
  await hooks.config(duplicatePathConfig);
  assert(
    'bundled-skills-path-idempotent',
    JSON.stringify(duplicatePathConfig) === duplicatePathSnapshot,
  );
  assert(
    'unrelated-config-preserved',
    JSON.stringify({
      $schema: config.$schema,
      model: config.model,
      permission: config.permission,
      unrelatedCommand: config.command.unrelated,
      customSkillPath: config.skills.paths[0],
    }) === JSON.stringify(originalUnrelated),
  );
  const firstSnapshot = JSON.stringify(config);
  await hooks.config(config);
  assert('config-hook-idempotent', JSON.stringify(config) === firstSnapshot);

  const output = { system: ['base instructions'] };
  await hooks['experimental.chat.system.transform']({ sessionID: 'root-unslop' }, output);
  assert('composed-unslop-effect', output.system.join('\n').includes('<unslop-scope>'));
  const context = { context: [] };
  await hooks['experimental.session.compacting']({ sessionID: 'root-compact' }, context);
  assert('composed-compacting-effect', context.context.length === 2);
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

NATIVE_ROOT_MALFORMED_CASE = r"""
import(%s).then(async (module) => {
  const assert = (name, condition) => {
    console.log((condition ? 'ok:' : 'FAIL:') + name);
    if (!condition) process.exitCode = 1;
  };
  const hooks = await module.default.server({});
  const config = {
    $schema: 'https://opencode.ai/config.json',
    model: 'user/provider-model',
    command: { keep: { template: 'keep' } },
    skills: { paths: ['/tmp/user-skills'] },
  };
  const snapshot = JSON.stringify(config);
  let error = null;
  try {
    await hooks.config(config);
  } catch (cause) { error = cause; }
  assert('malformed-catalog-does-not-throw', error === null);
  assert('malformed-catalog-no-partial-registration', JSON.stringify(config) === snapshot);
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

NATIVE_ROOT_CATALOG_REJECTION_CASE = r"""
import(%s).then(async (module) => {
  const fs = await import('node:fs/promises');
  const path = await import('node:path');
  const url = await import('node:url');
  const assert = (name, condition) => {
    console.log((condition ? 'ok:' : 'FAIL:') + name);
    if (!condition) process.exitCode = 1;
  };
  const pluginUrl = process.env.EXPSKILL_TEST_PLUGIN_URL;
  const packageRoot = path.dirname(url.fileURLToPath(pluginUrl));
  JSON.parse(await fs.readFile(path.join(packageRoot, 'catalog.json'), 'utf8'));
  const hooks = await module.default.server({});
  const command = { keep: { template: 'keep' } };
  const skills = { paths: ['/tmp/user-skills'] };
  const config = { command, skills, marker: { keep: true } };
  const refs = { config, command, skills, marker: config.marker };
  const snapshot = JSON.stringify(config);
  let error = null;
  try { await hooks.config(config); } catch (cause) { error = cause; }
  assert('catalog-rejection-does-not-throw', error === null);
  assert(
    'catalog-rejection-is-transactional',
    JSON.stringify(config) === snapshot &&
      config.command === refs.command &&
      config.skills === refs.skills &&
      config.marker === refs.marker,
  );
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""

NATIVE_ROOT_CONFIG_BOUNDARIES_CASE = r"""
import(%s).then(async (module) => {
  const fs = await import('node:fs/promises');
  const path = await import('node:path');
  const url = await import('node:url');
  const assert = (name, condition) => {
    console.log((condition ? 'ok:' : 'FAIL:') + name);
    if (!condition) process.exitCode = 1;
  };
  const pluginUrl = process.env.EXPSKILL_TEST_PLUGIN_URL;
  const packageRoot = path.dirname(url.fileURLToPath(pluginUrl));
  const catalog = JSON.parse(await fs.readFile(path.join(packageRoot, 'catalog.json'), 'utf8'));
  const commandName = Object.keys(catalog.commands)[0];
  const hooks = await module.default.server({});
  const clone = (value) => JSON.stringify(value);
  const noop = async (name, config, nested = [], observe = true) => {
    const before = observe ? clone(config) : null;
    const refs = observe ? [config, config.command, config.skills, ...nested] : [];
    let error = null;
    try { await hooks.config(config); } catch (cause) { error = cause; }
    assert(`${name}-does-not-throw`, error === null);
    if (observe) {
      assert(
        `${name}-is-transactional`,
        clone(config) === before &&
          refs.every((ref, index) => index === 0 ? config === ref : (
            index === 1 ? config.command === ref :
            index === 2 ? config.skills === ref : true
          )),
      );
    }
  };

  const frozenSkills = Object.freeze({ paths: ['/tmp/user-skills'] });
  await noop('frozen-skills-after-commands', {
    command: { keep: { template: 'keep' } },
    skills: frozenSkills,
  }, [frozenSkills]);

  // Custom prototypes are outside the supported config boundary. They must be
  // rejected before publication so inherited state cannot be copied or mutated.
  const inheritedCommand = { inherited: { template: 'must survive' } };
  const inheritedRoot = Object.create({ command: inheritedCommand });
  inheritedRoot.skills = { paths: [] };
  await noop('prototype-root', inheritedRoot);
  assert(
    'prototype-root-not-mutated',
    JSON.stringify(inheritedCommand) === JSON.stringify({ inherited: { template: 'must survive' } }) &&
      !Object.prototype.hasOwnProperty.call(inheritedRoot, 'command'),
  );

  const prototypeCommand = Object.create(inheritedCommand);
  prototypeCommand.keep = { template: 'keep' };
  const prototypeCommandRoot = { command: prototypeCommand, skills: { paths: [] } };
  await noop('prototype-command-container', prototypeCommandRoot, [prototypeCommand]);
  assert(
    'prototype-command-not-mutated',
    JSON.stringify(inheritedCommand) === JSON.stringify({ inherited: { template: 'must survive' } }) &&
      prototypeCommandRoot.command === prototypeCommand,
  );

  const inheritedPathArray = ['/tmp/inherited-paths'];
  const prototypeSkills = Object.create({ paths: inheritedPathArray });
  const prototypeSkillsRoot = { command: {}, skills: prototypeSkills };
  await noop('prototype-skills-container', prototypeSkillsRoot, [prototypeSkills]);
  assert(
    'prototype-skills-not-mutated',
    JSON.stringify(inheritedPathArray) === JSON.stringify(['/tmp/inherited-paths']) &&
      prototypeSkillsRoot.skills === prototypeSkills &&
      !Object.prototype.hasOwnProperty.call(prototypeSkills, 'paths'),
  );

  for (const [name, config] of [
    ['array-command', { command: [], skills: { paths: [] } }],
    ['string-command', { command: 'invalid', skills: { paths: [] } }],
    ['string-skills', { command: {}, skills: 'invalid' }],
    ['string-paths', { command: {}, skills: { paths: 'invalid' } }],
    ['date-command', { command: new Date(0), skills: { paths: [] } }],
  ]) await noop(name, config);

  let getterReads = 0;
  const accessorConfig = { skills: { paths: [] } };
  Object.defineProperty(accessorConfig, 'command', {
    enumerable: true,
    configurable: true,
    get() { getterReads += 1; return {}; },
  });
  await noop('accessor-command', accessorConfig, [], false);
  assert('accessor-command-not-read', getterReads === 0);

  let nestedGetterReads = 0;
  const accessorCommand = {};
  Object.defineProperty(accessorCommand, 'keep', {
    enumerable: true,
    configurable: true,
    get() { nestedGetterReads += 1; return { template: 'must not read' }; },
  });
  await noop('accessor-command-entry', {
    command: accessorCommand,
    skills: { paths: [] },
  }, [], false);
  assert('accessor-command-entry-not-read', nestedGetterReads === 0);

  await noop('frozen-root', Object.freeze({ marker: true }));
  await noop('non-extensible-root', Object.preventExtensions({ marker: true }));

  const proxyTarget = {};
  const proxyRoot = new Proxy(proxyTarget, {
    defineProperty() { throw new Error('publication blocked'); },
    set() { throw new Error('publication blocked'); },
  });
  await noop('proxy-root-publication', proxyRoot);
  assert('proxy-root-target-unchanged', Object.keys(proxyTarget).length === 0);

  let setterCalls = 0;
  const setterRoot = {};
  Object.defineProperty(setterRoot, 'command', {
    enumerable: true,
    configurable: true,
    get() { throw new Error('getter must not run'); },
    set() { setterCalls += 1; },
  });
  await noop('setter-root-publication', setterRoot, [], false);
  assert('setter-root-not-called', setterCalls === 0);

  const nonWritableRoot = { skills: { paths: [] } };
  const nonWritableCommand = {};
  Object.defineProperty(nonWritableRoot, 'command', {
    value: nonWritableCommand,
    enumerable: true,
    writable: false,
    configurable: true,
  });
  await noop('non-writable-root-command', nonWritableRoot, [nonWritableCommand]);
  assert(
    'non-writable-root-command-not-mutated',
    nonWritableRoot.command === nonWritableCommand,
  );

  const nonConfigurableRoot = { command: {}, skills: { paths: [] } };
  Object.defineProperty(nonConfigurableRoot, 'skills', {
    value: nonConfigurableRoot.skills,
    enumerable: true,
    writable: false,
    configurable: false,
  });
  await noop('non-configurable-root-skills', nonConfigurableRoot);
  assert('non-configurable-root-skills-not-mutated', nonConfigurableRoot.skills.paths.length === 0);

  const writableNonConfigurableRoot = { command: {}, skills: { paths: [] } };
  Object.defineProperty(writableNonConfigurableRoot, 'command', {
    value: writableNonConfigurableRoot.command,
    enumerable: true,
    writable: true,
    configurable: false,
  });
  let writableNonConfigurableError = null;
  try { await hooks.config(writableNonConfigurableRoot); } catch (cause) {
    writableNonConfigurableError = cause;
  }
  assert('writable-non-configurable-root-does-not-throw', writableNonConfigurableError === null);
  assert(
    'writable-non-configurable-root-publishes',
    writableNonConfigurableRoot.command !== undefined &&
      Object.prototype.hasOwnProperty.call(writableNonConfigurableRoot.command, commandName) &&
      Object.getOwnPropertyDescriptor(writableNonConfigurableRoot, 'command').configurable === false,
  );

  const descriptorCommandValue = { source: 'user command' };
  const descriptorCommandContainer = {};
  Object.defineProperty(descriptorCommandContainer, commandName, {
    value: descriptorCommandValue,
    enumerable: true,
    writable: false,
    configurable: false,
  });
  const descriptorConfig = {
    command: descriptorCommandContainer,
    skills: { paths: [] },
  };
  await hooks.config(descriptorConfig);
  const commandDescriptor = Object.getOwnPropertyDescriptor(descriptorConfig.command, commandName);
  assert(
    'user-command-entry-descriptor-preserved',
    commandDescriptor?.value === descriptorCommandValue &&
      commandDescriptor.enumerable === true &&
      commandDescriptor.writable === false &&
      commandDescriptor.configurable === false,
  );
}).catch((error) => { console.error('FAIL:load', error); process.exit(1); });
"""


def _unslop_env() -> dict[str, str]:
    policies = ROOT / "plugins" / "expskill" / "content" / "policies"
    runtime = json.loads((policies / "unslop-runtime.json").read_text(encoding="utf-8"))
    lines = (ROOT / "plugins" / "expskill" / "content" / "skills" / "unslop" / "SKILL.md").read_text(encoding="utf-8").splitlines()
    body = "\n".join(lines[lines.index("---", 1) + 1:]).strip()
    return {
        "EXPSKILL_TEST_UNSLOP_SCOPE": runtime["scope"],
        "EXPSKILL_TEST_UNSLOP_REMINDER": runtime["compaction_reminder"],
        "EXPSKILL_TEST_UNSLOP_BODY": body,
    }


def run_node_case(
    plugin: Path,
    case: str,
    *,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert NODE is not None
    script = case % repr(plugin.as_uri())
    case_env = dict(os.environ) if env is None else dict(env)
    case_env.setdefault("EXPSKILL_TEST_PLUGIN_URL", plugin.as_uri())
    return subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=case_env,
        timeout=60,
    )


class OpencodeRuntimeTests(unittest.TestCase):
    def artifact(self) -> Path:
        return shared_artifact("opencode")

    @needs_node
    def test_plugins_pass_syntax_check(self) -> None:
        assert NODE is not None
        artifact = self.artifact()
        for plugin in (artifact / "plugins" / "unslop.js", artifact / "plugins" / "authoring.js"):
            with self.subTest(plugin=plugin.name):
                result = subprocess.run(
                    [NODE, "--check", str(plugin)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    @needs_node
    def test_unslop_plugin_injects_complete_scope_once_per_request(self) -> None:
        result = run_node_case(self.artifact() / "plugins" / "unslop.js", UNSLP_CASE, env={**os.environ, **_unslop_env()})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for token in (
            "ok:exact-module-export-keys",
            "ok:well-formed-marker",
            "ok:under-limit",
            "ok:load-skill-at-start",
            "ok:load-skill-after-compaction",
            "ok:compact-load-instruction",
            "ok:dedup-current-output",
            "ok:inject-fresh-request",
            "ok:one-block-per-output",
            "ok:compacting",
            "ok:reload-after-compaction",
        ):
            self.assertIn(token, result.stdout)

    @needs_node
    def test_unslop_plugin_ignores_a_missing_shared_skill(self) -> None:
        plugin = self.artifact() / "plugins" / "unslop.js"
        with tempfile.TemporaryDirectory() as temporary:
            env = os.environ.copy()
            env["EXPSKILL_HOME"] = temporary
            result = run_node_case(plugin, UNSLP_MISSING_SKILL_CASE, env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok:missing-skill-noop", result.stdout)

    @needs_node
    def test_plugin_export_contract_rejects_non_function_exports(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "extra-exports.mjs"
            fixture.write_text(
                "export const UnslopPlugin = async () => ({});\n"
                "export const metadata = 'unexpected';\n",
                encoding="utf-8",
            )
            result = run_node_case(fixture, EXTRA_EXPORTS_CASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok:rejects-non-function-exports", result.stdout)

    @needs_node
    def test_native_root_plugin_registers_catalog_and_composes_hooks(self) -> None:
        result = run_node_case(self.artifact() / "index.js", NATIVE_ROOT_CASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for token in (
            "ok:root-export-shape",
            "ok:composed-hooks",
            "ok:catalog-inventory-shape",
            "ok:all-catalog-commands",
            "ok:catalog-values-preserved",
            "ok:user-command-wins",
            "ok:bundled-skills-path",
            "ok:bundled-skills-path-deduplicated",
            "ok:bundled-skills-path-idempotent",
            "ok:unrelated-config-preserved",
            "ok:config-hook-idempotent",
            "ok:composed-unslop-effect",
            "ok:composed-compacting-effect",
        ):
            self.assertIn(token, result.stdout)

    @needs_node
    def test_native_root_plugin_fails_closed_on_malformed_catalog(self) -> None:
        artifact = checkout_copy(self.artifact(), self)
        (artifact / "catalog.json").write_text("{invalid", encoding="utf-8")
        result = run_node_case(artifact / "index.js", NATIVE_ROOT_MALFORMED_CASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok:malformed-catalog-does-not-throw", result.stdout)
        self.assertIn("ok:malformed-catalog-no-partial-registration", result.stdout)

    @needs_node
    def test_native_root_rejects_catalog_variants_before_mutation(self) -> None:
        variants: list[tuple[str, object]] = []

        def extra_top_level(catalog: dict[str, object]) -> None:
            catalog["unexpected"] = True

        def missing_top_level(catalog: dict[str, object]) -> None:
            del catalog["commands"]

        def wrong_schema(catalog: dict[str, object]) -> None:
            catalog["schema_version"] = "opencode-runtime.v0"

        def missing_command(catalog: dict[str, object]) -> None:
            commands = catalog["commands"]
            assert isinstance(commands, dict)
            del commands[next(iter(commands))]

        def extra_command_field(catalog: dict[str, object]) -> None:
            commands = catalog["commands"]
            assert isinstance(commands, dict)
            commands[next(iter(commands))]["unexpected"] = True  # type: ignore[index]

        def unexpected_command(catalog: dict[str, object]) -> None:
            commands = catalog["commands"]
            assert isinstance(commands, dict)
            commands["unexpected-command"] = dict(next(iter(commands.values())))

        def dangerous_command_name(catalog: dict[str, object]) -> None:
            commands = catalog["commands"]
            assert isinstance(commands, dict)
            commands["__proto__"] = dict(next(iter(commands.values())))

        def command_array(catalog: dict[str, object]) -> None:
            catalog["commands"] = []

        def overlong_command_description(catalog: dict[str, object]) -> None:
            commands = catalog["commands"]
            assert isinstance(commands, dict)
            commands[next(iter(commands))]["description"] = "x" * 161  # type: ignore[index]

        variants.extend(
            [
                ("extra-top-level", extra_top_level),
                ("missing-top-level", missing_top_level),
                ("wrong-schema", wrong_schema),
                ("missing-command", missing_command),
                ("extra-command-field", extra_command_field),
                ("unexpected-command", unexpected_command),
                ("dangerous-command-name", dangerous_command_name),
                ("command-array", command_array),
                ("overlong-command-description", overlong_command_description),
            ]
        )
        for name, mutate in variants:
            with self.subTest(variant=name):
                artifact = checkout_copy(self.artifact(), self)
                catalog_path = artifact / "catalog.json"
                catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
                mutate(catalog)
                catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
                result = run_node_case(artifact / "index.js", NATIVE_ROOT_CATALOG_REJECTION_CASE)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("ok:catalog-rejection-does-not-throw", result.stdout)
                self.assertIn("ok:catalog-rejection-is-transactional", result.stdout)

    @needs_node
    def test_native_root_config_application_fails_closed_at_boundaries(self) -> None:
        result = run_node_case(self.artifact() / "index.js", NATIVE_ROOT_CONFIG_BOUNDARIES_CASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for token in (
            "ok:frozen-skills-after-commands-is-transactional",
            "ok:prototype-root-not-mutated",
            "ok:prototype-command-not-mutated",
            "ok:prototype-skills-not-mutated",
            "ok:array-command-is-transactional",
            "ok:string-skills-is-transactional",
            "ok:string-paths-is-transactional",
            "ok:accessor-command-not-read",
            "ok:accessor-command-entry-not-read",
            "ok:frozen-root-is-transactional",
            "ok:non-extensible-root-is-transactional",
            "ok:proxy-root-target-unchanged",
            "ok:setter-root-not-called",
            "ok:non-writable-root-command-not-mutated",
            "ok:non-configurable-root-skills-not-mutated",
            "ok:writable-non-configurable-root-publishes",
            "ok:user-command-entry-descriptor-preserved",
        ):
            self.assertIn(token, result.stdout)


if __name__ == "__main__":
    unittest.main()
