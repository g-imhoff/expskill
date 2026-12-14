"""Networked integration test for the documented CLI install flows.

This suite needs the opt-in variable ``EXPSKILL_RUN_NETWORK_TESTS`` set to an
enabling value such as ``1``.  Without it the suite is skipped.  It also
refuses to run inside a pytest-xdist worker, because every worker installs
into the same verified CLI cache: run it with ``-n 0``.

The default ``required`` mode fails closed when a pinned CLI cannot be
verified. Set ``EXPSKILL_CLI_MODE=optional`` only for an explicitly requested
local/offline run that may skip acquisition failures. Explicit executable
overrides also require their companion SHA-256 variables.
No model calls are made: only install, list, and remove commands run, so no
authentication is required.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    from tests.cli_verification import (
        NETWORK_TEST_ENV,
        PARALLEL_WORKER_REASON,
        ensure_binary,
        network_tests_enabled,
        parallel_worker_detected,
    )
except ModuleNotFoundError:  # direct ``python tests/test_cli_install_integration.py``
    from cli_verification import (
        NETWORK_TEST_ENV,
        PARALLEL_WORKER_REASON,
        ensure_binary,
        network_tests_enabled,
        parallel_worker_detected,
    )

from scripts.build_codex_marketplace import build_codex_marketplace
from scripts.build_opencode_package import build_opencode_package


ROOT = Path(__file__).resolve().parents[1]
BIN_DIR = ROOT / ".testbin"

SKILLS = {path.parent.name for path in (ROOT / "plugins" / "expskill" / "content" / "skills").glob("*/SKILL.md")}

COMMAND_TIMEOUT = 300

NPM = shutil.which("npm")
needs_npm = unittest.skipUnless(NPM, "npm is required for packed OpenCode plugin integration")
needs_network_tests = unittest.skipUnless(
    network_tests_enabled(),
    f"set {NETWORK_TEST_ENV}=1 to run the networked CLI install suite",
)
needs_serial_run = unittest.skipUnless(
    not parallel_worker_detected(),
    PARALLEL_WORKER_REASON,
)


def _ensure_binary(kind: str) -> Path:
    return ensure_binary(kind, BIN_DIR)


def _run(
    command: list[str],
    extra_env: dict[str, str] | None = None,
    *,
    cwd: Path | None = None,
    unset_env: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    for name in unset_env:
        env.pop(name, None)
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT,
        cwd=ROOT if cwd is None else cwd,
        env=env,
    )


def _run_json(command: list[str], extra_env: dict[str, str] | None = None) -> object:
    result = _run(command, extra_env)
    if result.returncode != 0:
        raise AssertionError(
            f"command failed: {' '.join(command)}\nstdout: {result.stdout}\nstderr: {result.stderr}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise AssertionError(
            f"command returned invalid JSON: {' '.join(command)}: {error}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )


@needs_network_tests
@needs_serial_run
class CliInstallIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.codex_bin = _ensure_binary("codex")
        cls.opencode_bin = _ensure_binary("opencode")

    def test_codex_cli_installs_and_removes_plugin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            codex_home = root / "codex-home"
            state_home = root / "state-home"
            codex_home.mkdir(parents=True)
            env = {
                "CODEX_HOME": str(codex_home),
                "XDG_STATE_HOME": str(state_home),
            }
            codex = [str(self.codex_bin)]
            marketplace_root = build_codex_marketplace(ROOT, root / "marketplace")

            marketplace = _run_json(
                codex
                + ["plugin", "marketplace", "add", str(marketplace_root), "--json"],
                env,
            )
            assert isinstance(marketplace, dict)
            self.assertEqual(marketplace.get("marketplaceName"), "expskill")

            plugin = _run_json(codex + ["plugin", "add", "expskill@expskill", "--json"], env)
            assert isinstance(plugin, dict)
            self.assertEqual(plugin.get("pluginId"), "expskill@expskill")
            installed_path = Path(str(plugin.get("installedPath")))
            self.assertEqual(
                {path.parents[1].name for path in installed_path.glob("skills/*/agents/openai.yaml")},
                SKILLS,
            )

            listed = _run_json(codex + ["plugin", "list", "--json"], env)
            assert isinstance(listed, dict)
            installed = listed.get("installed", [])
            assert isinstance(installed, list)
            matches = [
                entry
                for entry in installed
                if isinstance(entry, dict) and entry.get("pluginId") == "expskill@expskill"
            ]
            self.assertEqual(len(matches), 1)
            self.assertTrue(matches[0].get("enabled"))

            self.assertEqual(
                _run(codex + ["plugin", "remove", "expskill@expskill", "--json"], env).returncode,
                0,
            )
            self.assertEqual(
                _run(codex + ["plugin", "marketplace", "remove", "expskill", "--json"], env).returncode,
                0,
            )
            relisted = _run_json(codex + ["plugin", "list", "--json"], env)
            assert isinstance(relisted, dict)
            relisted_entries = relisted.get("installed", [])
            assert isinstance(relisted_entries, list)
            self.assertFalse(
                any(
                    isinstance(entry, dict) and entry.get("pluginId") == "expskill@expskill"
                    for entry in relisted_entries
                )
            )

    @needs_npm
    def test_opencode_cli_discovers_packed_native_plugin(self) -> None:
        assert NPM is not None
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            artifact = root / "artifact"
            build_opencode_package(ROOT, artifact)
            packed = _run(
                [
                    NPM,
                    "pack",
                    str(artifact),
                    "--pack-destination",
                    str(root),
                ],
                cwd=ROOT,
            )
            self.assertEqual(
                packed.returncode,
                0,
                f"npm pack failed:\nstdout:\n{packed.stdout}\nstderr:\n{packed.stderr}",
            )
            tarballs = sorted(root.glob("opencode-expskill-*.tgz"))
            self.assertEqual(len(tarballs), 1, packed.stdout)

            project_dir = root / "project"
            config_dir = root / "opencode-config"
            test_home = root / "opencode-test-home"
            xdg_config_home = root / "xdg-config"
            xdg_data_home = root / "xdg-data"
            state_home = root / "state-home"
            cache_home = root / "cache-home"
            project_dir.mkdir()
            package_json = {
                "name": "native-opencode-consumer",
                "private": True,
                "type": "module",
            }
            (project_dir / "package.json").write_text(
                json.dumps(package_json) + "\n",
                encoding="utf-8",
            )
            installed = _run(
                [
                    NPM,
                    "install",
                    "--ignore-scripts",
                    "--no-audit",
                    "--no-fund",
                    "--package-lock=false",
                    str(tarballs[0]),
                ],
                cwd=project_dir,
            )
            self.assertEqual(
                installed.returncode,
                0,
                f"npm install failed:\nstdout:\n{installed.stdout}\nstderr:\n{installed.stderr}",
            )
            package_root = project_dir / "node_modules" / "opencode-expskill"
            self.assertTrue((package_root / "catalog.json").is_file())
            config_dir.mkdir()
            (config_dir / "opencode.json").write_text(
                json.dumps({"plugin": [package_root.as_uri()]}) + "\n",
                encoding="utf-8",
            )
            env = {key: value for key, value in os.environ.items() if key != "EXPSKILL_HOME"}
            env.update({
                "OPENCODE_TEST_HOME": str(test_home),
                "OPENCODE_CONFIG_DIR": str(config_dir),
                "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1",
                "XDG_CONFIG_HOME": str(xdg_config_home),
                "XDG_DATA_HOME": str(xdg_data_home),
                "XDG_STATE_HOME": str(state_home),
                "XDG_CACHE_HOME": str(cache_home),
            })
            opencode = [str(self.opencode_bin)]
            startup = _run(
                opencode + ["debug", "config", "--print-logs", "--log-level", "DEBUG"],
                env,
                cwd=project_dir,
                unset_env=("EXPSKILL_HOME",),
            )
            self.assertEqual(
                startup.returncode,
                0,
                f"OpenCode startup failed:\nstdout:\n{startup.stdout}\nstderr:\n{startup.stderr}",
            )
            self.assertNotIn("failed to load plugin", startup.stderr.lower())
            try:
                startup_config = json.loads(startup.stdout)
            except json.JSONDecodeError as error:
                self.fail(
                    f"OpenCode startup returned invalid config JSON: {error}\n"
                    f"stdout:\n{startup.stdout}\nstderr:\n{startup.stderr}"
                )
            assert isinstance(startup_config, dict)
            commands = startup_config.get("command", {})
            self.assertIsInstance(commands, dict)
            for name in sorted(SKILLS):
                with self.subTest(command=name):
                    self.assertIn(name, commands)
            skills = startup_config.get("skills", {})
            self.assertIsInstance(skills, dict)
            self.assertIn(str(package_root / "skills"), skills.get("paths", []))


if __name__ == "__main__":
    unittest.main()
