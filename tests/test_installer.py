"""Offline installer behavior: no real host, GitHub, or user configuration access."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"
REMOTE = "https://github.com/g-imhoff/expskill.git"
SHA = "a1" * 20
SHIPPED = {
    "designer": "Run one Design session inside its isolated helper-owned worktree.",
    "explorer": "Gather bounded codebase evidence read-only.",
    "implementer": "Implement exactly one owned node with task-local red-green-refactor.",
    "planner": "Own one Plan session and its private Plan Graph, keeping tracked source read-only.",
    "review": "Independently review one immutable implementation candidate.",
    "spec": "Independently judge one immutable candidate against its accepted specification.",
    "test-engineer": "Define shared acceptance tests and regression targets for a development change.",
}
OPENCODE_LIST = ["opencode", "plugin", "list"]
FAKE = r'''
import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["CALL_LOG"], "a") as stream:
    stream.write(json.dumps([name, *args]) + "\n")
state_path = pathlib.Path(os.environ["CALL_LOG"]).with_suffix(".state.json")
state = json.loads(state_path.read_text()) if state_path.exists() else {}
step = name
if name == "codex":
    step = "marketplace" if args[:2] == ["plugin", "marketplace"] else "plugin"
    if args == ["plugin", "marketplace", "list", "--json"]:
        step = "inspect-marketplace"
elif name == "opencode" and args == ["plugin", "list"]:
    step = "inspect-opencode"
elif name == "claude":
    if args[:2] == ["plugin", "marketplace"]:
        step = "marketplace"
    elif args == ["plugin", "list", "--json"]:
        step = "inspect-claude"
    elif args[:2] in (["plugin", "install"], ["plugin", "update"]):
        step = "plugin"
if (os.environ.get("FAIL_STEP") == step or
        os.environ.get("FAIL_COMMAND") == " ".join([name, *args])):
    if name == "curl":
        print("echo partial-download-executed")
    print("simulated failure: " + step, file=sys.stderr)
    sys.exit(9)
if name == "git":
    print(os.environ.get("GIT_RESULT", os.environ["DIST_SHA"] + "\t" + args[-1]))
elif name == "codex":
    if step == "inspect-marketplace":
        entries = [{"name": "expskill"}] if state.get("codex-marketplace") else []
        print(os.environ.get("CODEX_MARKETPLACES", json.dumps({"marketplaces": entries})))
    elif args[:3] == ["plugin", "marketplace", "remove"]:
        state.pop("codex-marketplace", None)
    elif args[:3] == ["plugin", "marketplace", "add"]:
        if state.get("codex-marketplace"):
            sys.exit("marketplace already exists; refresh it before adding a new ref")
        state["codex-marketplace"] = args[-1]
    elif step == "plugin":
        state["codex-installed"] = True
elif name == "opencode":
    if step == "inspect-opencode":
        state["opencode-lists"] = state.get("opencode-lists", 0) + 1
        loaded = state["opencode-lists"] > int(os.environ.get("OPENCODE_EMPTY_LISTS", 0))
        listing = ("ID VERSION SOURCE\nexpskill 0.1.0 " + state["opencode-target"]
                   if state.get("opencode-target") and loaded else "No plugins found")
        print(os.environ.get("OPENCODE_PLUGINS", listing))
    elif args[:2] == ["plugin", "add"]:
        if state.get("opencode-target"):
            sys.exit("plugin already installed; use update")
        state["opencode-target"] = args[-1]
    elif args[:2] == ["plugin", "update"]:
        state["opencode-updated"] = args[-1]
elif name == "hermes":
    if state.get("hermes-ref") and "--force" not in args:
        sys.exit("plugin already installed; use --force for a new pin")
    state["hermes-ref"] = args[args.index("--ref") + 1]
elif name == "agy":
    if args[:2] == ["plugin", "install"]:
        state["agy-target"] = args[2] if len(args) > 2 else None
        state["agy-installs"] = state.get("agy-installs", 0) + 1
elif name == "claude":
    if args[:2] == ["plugin", "marketplace"]:
        if args[2:3] == ["list"]:
            entries = [{"name": "expskill"}] if state.get("claude-marketplace") else []
            print(json.dumps(entries))
        elif args[2:3] == ["add"]:
            if state.get("claude-marketplace"):
                sys.exit("marketplace already exists; refresh it before adding a new pin")
            state["claude-marketplace"] = args[-1]
        elif args[2:3] == ["update"]:
            state["claude-marketplace-updated"] = True
    elif args == ["plugin", "list", "--json"]:
        if state.get("claude-installed"):
            scoped = state.get("claude-scopes", [None])
            entries = []
            for scope in scoped:
                entry = {"id": "expskill@expskill"}
                if scope:
                    entry["scope"] = scope
                entries.append(entry)
        else:
            entries = []
        print(json.dumps(entries))
    elif args[:2] == ["plugin", "install"]:
        if state.get("claude-installed"):
            sys.exit("plugin already installed; use update")
        state["claude-installed"] = True
    elif args[:2] == ["plugin", "update"]:
        state["claude-updated"] = args[2] if len(args) > 2 else None
        state.setdefault("claude-updated-scopes", []).append(
            args[args.index("-s") + 1] if "-s" in args else None)
elif name == "curl":
    print(pathlib.Path(os.environ["INSTALLER_SOURCE"]).read_text())
state_path.write_text(json.dumps(state))
'''


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="expskill-installer-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()
        self.log = self.root / "calls.jsonl"
        self.env = {**os.environ, "HOME": str(self.home), "PATH": str(self.bin),
                    "CALL_LOG": str(self.log),
                    "DIST_SHA": SHA, "INSTALLER_SOURCE": str(INSTALLER)}
        for key in ("CODEX_HOME", "FAIL_STEP", "FAIL_COMMAND", "GIT_RESULT",
                    "CODEX_MARKETPLACES", "OPENCODE_PLUGINS", "OPENCODE_EMPTY_LISTS", "BASH_ENV"):
            self.env.pop(key, None)
        (self.bin / "sleep").symlink_to(shutil.which("true"))

    def commands(self, *names):
        for name in names:
            path = self.bin / name
            path.write_text(f"#!{sys.executable}\n" + FAKE)
            path.chmod(0o755)

    def codex_commands(self):
        self.commands("git", "codex")
        (self.bin / "python3").symlink_to(sys.executable)

    def claude_commands(self):
        self.commands("git", "claude")
        if not (self.bin / "python3").exists():
            (self.bin / "python3").symlink_to(sys.executable)

    def write_shipped_profile(self, agents, role):
        profile = agents / f"{role}.toml"
        profile.write_text(f'name = "{role}"\ndescription = "{SHIPPED[role]}"\nmodel = "any"\n')
        return profile

    def run_installer(self, selection, **env):
        return subprocess.run(["/bin/bash", str(INSTALLER)], input=selection, text=True,
                              capture_output=True, env={**self.env, **env}, timeout=15)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def state(self):
        return json.loads(self.log.with_suffix(".state.json").read_text())

    def assert_failed(self, result, message):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(message, result.stderr)
        self.assertNotIn("successfully for", result.stdout)

    def test_opencode_needs_only_selected_cli_and_reprompts(self):
        self.commands("opencode")
        result = self.run_installer("wrong\n ,\t\n2\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Codex", result.stdout)
        self.assertIn("OpenCode", result.stdout)
        self.assertIn("Hermes", result.stdout)
        self.assertIn("Claude Code", result.stdout)
        self.assertIn("Antigravity", result.stdout)
        self.assertEqual(self.calls(), [
            *[OPENCODE_LIST] * 5,
            ["opencode", "plugin", "add", "opencode-expskill"],
            ["opencode", "reload"],
        ])
        self.assertFalse((self.home / ".codex").exists())

    def test_hermes_uses_exact_branch_and_immutable_sha(self):
        self.commands("git", "hermes")
        result = self.run_installer("Hermes\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/hermes-dist"],
            ["hermes", "plugins", "install", REMOTE, "--ref", SHA, "--force"],
        ])

    def test_claude_registers_branch_marketplace_and_installs_plugin(self):
        self.claude_commands()
        result = self.run_installer("4\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/claude-dist"],
            ["claude", "plugin", "marketplace", "list", "--json"],
            ["claude", "plugin", "marketplace", "add", REMOTE + "#claude-dist"],
            ["claude", "plugin", "list", "--json"],
            ["claude", "plugin", "install", "expskill@expskill"],
        ])
        self.assertIn("installed or updated successfully for Claude Code", result.stdout)

    def test_claude_name_selection_updates_registered_marketplace_and_plugin(self):
        self.claude_commands()
        first = self.run_installer("Claude\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.log.unlink()
        rerun = self.run_installer("4\n")
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/claude-dist"],
            ["claude", "plugin", "marketplace", "list", "--json"],
            ["claude", "plugin", "marketplace", "update", "expskill"],
            ["claude", "plugin", "list", "--json"],
            ["claude", "plugin", "update", "expskill@expskill"],
        ])

    def test_claude_update_refreshes_every_installed_scope(self):
        self.claude_commands()
        first = self.run_installer("4\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        state_path = self.log.with_suffix(".state.json")
        state = json.loads(state_path.read_text())
        state["claude-scopes"] = ["user", "project"]
        state_path.write_text(json.dumps(state))
        self.log.unlink()
        rerun = self.run_installer("4\n")
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/claude-dist"],
            ["claude", "plugin", "marketplace", "list", "--json"],
            ["claude", "plugin", "marketplace", "update", "expskill"],
            ["claude", "plugin", "list", "--json"],
            ["claude", "plugin", "update", "expskill@expskill", "-s", "user"],
            ["claude", "plugin", "update", "expskill@expskill", "-s", "project"],
        ])
        self.assertEqual(self.state()["claude-updated-scopes"], ["user", "project"])

    def test_claude_inspection_failure_stops_before_changes(self):
        self.claude_commands()
        self.assert_failed(self.run_installer("4\n", FAIL_STEP="inspect-claude"), "inspect")
        self.assertEqual(len(self.calls()), 4)

    def test_claude_install_failure_reports_remedy(self):
        self.claude_commands()
        self.assert_failed(self.run_installer("4\n", FAIL_STEP="plugin"), "installation failed")
        self.assertEqual(len(self.calls()), 5)

    def test_claude_missing_prerequisites_are_actionable(self):
        self.assert_failed(self.run_installer("4\n"), "claude")
        self.commands("claude")
        self.assert_failed(self.run_installer("4\n"), "git")
        self.assertEqual(self.calls(), [])

    def test_antigravity_installs_and_updates_from_branch_url(self):
        self.commands("git", "agy")
        for selection in ("5\n", "Antigravity\n", "agy\n"):
            with self.subTest(selection=selection.strip()):
                self.log.unlink(missing_ok=True)
                result = self.run_installer(selection)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.calls(), [
                    ["git", "ls-remote", REMOTE, "refs/heads/antigravity-dist"],
                    ["agy", "plugin", "install", REMOTE[:-4] + "/tree/antigravity-dist"],
                ])
                self.assertIn("installed or updated successfully for Antigravity", result.stdout)
        self.assertEqual(self.state()["agy-installs"], 3)

    def test_antigravity_missing_prerequisites_and_failure_are_actionable(self):
        self.assert_failed(self.run_installer("5\n"), "agy")
        self.commands("agy")
        self.assert_failed(self.run_installer("5\n"), "git")
        self.assertEqual(self.calls(), [])
        self.commands("git")
        self.assert_failed(self.run_installer("5\n", FAIL_STEP="agy"), "Antigravity installation or update failed")
        self.assertEqual(len(self.calls()), 2)

    def test_multiple_hosts_install_in_selection_order(self):
        self.commands("opencode", "git", "hermes")
        result = self.run_installer("2 3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            *[OPENCODE_LIST] * 5,
            ["opencode", "plugin", "add", "opencode-expskill"],
            ["opencode", "reload"],
            ["git", "ls-remote", REMOTE, "refs/heads/hermes-dist"],
            ["hermes", "plugins", "install", REMOTE, "--ref", SHA, "--force"],
        ])

    def test_multiple_names_and_commas_select_each_host(self):
        self.codex_commands()
        self.commands("hermes")
        result = self.run_installer("CoDeX, Hermes\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call[0] for call in self.calls()], ["git", "codex", "codex", "codex", "git", "hermes"])

    def test_all_hosts_installs_each_provider_once(self):
        self.codex_commands()
        self.commands("opencode", "hermes", "claude", "agy")
        result = self.run_installer("ALL\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call[0] for call in self.calls()], ["git", "codex", "codex", "codex", *["opencode"] * 7, "git", "hermes", "git", "claude", "claude", "claude", "claude", "git", "agy"])
        for host in ("Codex", "OpenCode", "Hermes", "Claude Code", "Antigravity"):
            self.assertIn("installed or updated successfully for " + host, result.stdout)

    def test_duplicate_hosts_are_not_reinstalled(self):
        self.commands("opencode", "git", "hermes")
        result = self.run_installer("2,OpenCode,2 3 Hermes 3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call[0] for call in self.calls()], [*["opencode"] * 7, "git", "hermes"])

    def test_invalid_combined_selection_never_installs_partial_choice(self):
        self.commands("opencode", "git", "hermes")
        result = self.run_installer("2 unknown\n3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call[0] for call in self.calls()], ["git", "hermes"])

    def test_wildcard_selection_is_rejected_without_expanding_filenames(self):
        self.commands("opencode")
        (self.root / "2").touch()
        result = subprocess.run(["/bin/bash", str(INSTALLER)], input="*\n2\n", text=True,
                                capture_output=True, env=self.env, cwd=self.root, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Enter", result.stdout)
        self.assertEqual(self.calls(), [
            *[OPENCODE_LIST] * 5,
            ["opencode", "plugin", "add", "opencode-expskill"],
            ["opencode", "reload"],
        ])

    def test_preflight_checks_every_selected_cli_before_installing(self):
        self.commands("opencode", "git")
        self.assert_failed(self.run_installer("2 3\n"), "hermes")
        self.assertEqual(self.calls(), [])

    def test_combined_install_stops_after_failure_and_reports_completed_host(self):
        self.codex_commands()
        self.commands("opencode", "hermes")
        result = self.run_installer("2 3 1\n", FAIL_STEP="hermes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Hermes installation or update failed", result.stderr)
        self.assertIn("installed or updated successfully for OpenCode", result.stdout)
        self.assertNotIn("installed or updated successfully for Hermes", result.stdout)
        self.assertEqual([call[0] for call in self.calls()], [*["opencode"] * 7, "git", "hermes"])
        self.assertFalse((self.home / ".codex").exists())

    def test_codex_fresh_install_creates_no_agents_directory(self):
        self.codex_commands()
        result = self.run_installer("Codex\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/codex-dist"],
            ["codex", "plugin", "marketplace", "list", "--json"],
            ["codex", "plugin", "marketplace", "add", REMOTE, "--ref", SHA],
            ["codex", "plugin", "add", "expskill@expskill"],
        ])
        self.assertFalse((self.home / ".codex").exists())
        self.assertIn("/hooks", result.stdout)
        self.assertIn("new Codex session", result.stdout)

    def test_codex_retires_shipped_profiles_into_backup(self):
        self.codex_commands()
        custom_home = self.root / "custom codex"
        agents = custom_home / "agents"
        agents.mkdir(parents=True)
        contents = {f"{role}.toml": self.write_shipped_profile(agents, role).read_text() for role in SHIPPED}
        (agents / "unrelated.toml").write_text("unrelated\n")
        result = self.run_installer("Codex\n", CODEX_HOME=str(custom_home))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([path.name for path in agents.iterdir()], ["unrelated.toml"])
        backups = list((custom_home / "agent-backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual({path.name: path.read_text() for path in backups[0].iterdir()}, contents)
        self.assertIn(str(backups[0]), result.stdout)
        self.assertFalse((self.home / ".codex").exists())

    def test_codex_keeps_user_profiles_that_share_a_shipped_name(self):
        self.codex_commands()
        agents = self.home / ".codex" / "agents"
        agents.mkdir(parents=True)
        own = agents / "review.toml"
        own.write_text('name = "review"\ndescription = "My own reviewer."\n')
        extended = agents / "spec.toml"
        extended.write_text(f'description = "{SHIPPED["spec"]} Also mine."\n')
        external = self.write_shipped_profile(self.root, "explorer")
        linked = agents / "explorer.toml"
        linked.symlink_to(external)
        (agents / "planner.toml").mkdir()
        before = own.read_text(), extended.read_text()
        result = self.run_installer("1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((own.read_text(), extended.read_text()), before)
        self.assertTrue(linked.is_symlink())
        self.assertTrue((agents / "planner.toml").is_dir())
        self.assertFalse((agents.parent / "agent-backups").exists())

    def test_codex_retires_prefixed_profiles_into_backup(self):
        self.codex_commands()
        agents = self.home / ".codex" / "agents"
        agents.mkdir(parents=True)
        stales = {"expskill-critical-reviewer.toml", "expskill-implementer-high.toml", "expskill-reviewer.toml", "expskill-verifier.toml", "expskill-verifier-low.toml", "expskill-designer.toml", "expskill-explorer.toml", "expskill-implementer.toml", "expskill-planner.toml", "expskill-review.toml", "expskill-spec.toml", "expskill-test-engineer.toml"}
        for stale in stales:
            (agents / stale).write_text("stale\n")
        result = self.run_installer("Codex\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(agents.iterdir()), [])
        self.assertEqual({path.name for path in (agents.parent / "agent-backups").glob("*/*")}, stales)

    def test_rerun_updates_all_hosts_to_new_release(self):
        self.codex_commands()
        self.commands("opencode", "hermes", "claude", "agy")
        first = self.run_installer("all\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.log.unlink()
        next_sha = "b2" * 20
        updated = self.run_installer("all\n", DIST_SHA=next_sha)
        self.assertEqual(updated.returncode, 0, updated.stderr)
        self.assertEqual(self.calls(), [
            ["git", "ls-remote", REMOTE, "refs/heads/codex-dist"],
            ["codex", "plugin", "marketplace", "list", "--json"],
            ["codex", "plugin", "marketplace", "remove", "expskill"],
            ["codex", "plugin", "marketplace", "add", REMOTE, "--ref", next_sha],
            ["codex", "plugin", "add", "expskill@expskill"],
            ["opencode", "plugin", "list"],
            ["opencode", "plugin", "update", "opencode-expskill"],
            ["opencode", "reload"],
            ["git", "ls-remote", REMOTE, "refs/heads/hermes-dist"],
            ["hermes", "plugins", "install", REMOTE, "--ref", next_sha, "--force"],
            ["git", "ls-remote", REMOTE, "refs/heads/claude-dist"],
            ["claude", "plugin", "marketplace", "list", "--json"],
            ["claude", "plugin", "marketplace", "update", "expskill"],
            ["claude", "plugin", "list", "--json"],
            ["claude", "plugin", "update", "expskill@expskill"],
            ["git", "ls-remote", REMOTE, "refs/heads/antigravity-dist"],
            ["agy", "plugin", "install", REMOTE[:-4] + "/tree/antigravity-dist"],
        ])
        self.assertEqual(self.state()["codex-marketplace"], next_sha)
        self.assertEqual(self.state()["hermes-ref"], next_sha)
        self.assertEqual(self.state()["opencode-updated"], "opencode-expskill")
        self.assertEqual(self.state()["claude-marketplace"], REMOTE + "#claude-dist")
        self.assertTrue(self.state()["claude-marketplace-updated"])
        self.assertEqual(self.state()["claude-updated"], "expskill@expskill")
        self.assertEqual(self.state()["agy-target"], REMOTE[:-4] + "/tree/antigravity-dist")
        self.assertEqual(self.state()["agy-installs"], 2)

    def test_codex_migrates_legacy_backups_without_losing_contents(self):
        self.codex_commands()
        custom_home = self.root / "custom codex"
        agents = custom_home / "agents"
        legacy = agents / "expskill-backup-previous"
        legacy.mkdir(parents=True)
        profile = legacy / "designer.toml"
        profile.write_text("saved customization\n")
        (legacy / "unrelated.txt").write_text("saved user data\n")
        external = self.root / "external.toml"
        external.write_text("external untouched\n")
        (legacy / "explorer.toml").symlink_to(external)
        unrelated = agents / "other-roles"
        unrelated.mkdir()
        (unrelated / "custom.toml").write_text("custom role\n")
        result = self.run_installer("1\n", CODEX_HOME=str(custom_home))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(legacy.exists())
        migrated = list((custom_home / "agent-backups").glob("*/" + legacy.name))
        self.assertEqual(len(migrated), 1)
        self.assertEqual((migrated[0] / profile.name).read_text(), "saved customization\n")
        self.assertEqual((migrated[0] / "unrelated.txt").read_text(), "saved user data\n")
        self.assertTrue((migrated[0] / "explorer.toml").is_symlink())
        self.assertEqual(external.read_text(), "external untouched\n")
        self.assertEqual((unrelated / "custom.toml").read_text(), "custom role\n")
        again = self.run_installer("1\n", CODEX_HOME=str(custom_home))
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(list((custom_home / "agent-backups").glob("*/" + legacy.name)), migrated)

    def test_codex_rejects_symlinked_backup_storage_without_changing_profiles(self):
        self.codex_commands()
        custom_home = self.root / "custom codex"
        agents = custom_home / "agents"
        agents.mkdir(parents=True)
        profile = self.write_shipped_profile(agents, "designer")
        external = self.root / "external backups"
        external.mkdir()
        (custom_home / "agent-backups").symlink_to(external)
        self.assert_failed(self.run_installer("1\n", CODEX_HOME=str(custom_home)), "profiles")
        self.assertTrue(profile.is_file())
        self.assertEqual(list(external.iterdir()), [])

    def test_multiple_hosts_can_mix_an_update_and_fresh_install(self):
        self.commands("opencode", "git", "hermes")
        first = self.run_installer("2\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.log.unlink()
        result = self.run_installer("2 3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["opencode", "plugin", "list"],
            ["opencode", "plugin", "update", "opencode-expskill"],
            ["opencode", "reload"],
            ["git", "ls-remote", REMOTE, "refs/heads/hermes-dist"],
            ["hermes", "plugins", "install", REMOTE, "--ref", SHA, "--force"],
        ])

    def test_opencode_updates_exact_configured_package_target(self):
        self.commands("opencode")
        for target in ("opencode-expskill", "opencode-expskill@0.1.0"):
            with self.subTest(target=target):
                self.log.unlink(missing_ok=True)
                listing = "ID VERSION SOURCE\nother 1.0 opencode-expskill-extra\nexp 0.1 " + target
                result = self.run_installer("2\n", OPENCODE_PLUGINS=listing)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.calls(), [
                    ["opencode", "plugin", "list"],
                    ["opencode", "plugin", "update", target],
                    ["opencode", "reload"],
                ])

    def test_opencode_updates_a_plugin_that_loads_after_the_first_list(self):
        self.commands("opencode")
        first = self.run_installer("2\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.log.unlink()
        loaded = self.state()["opencode-lists"]
        result = self.run_installer("2\n", OPENCODE_EMPTY_LISTS=str(loaded + 2))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            *[OPENCODE_LIST] * 3,
            ["opencode", "plugin", "update", "opencode-expskill"],
            ["opencode", "reload"],
        ])

    def test_opencode_reload_failure_still_reports_success_with_restart_note(self):
        self.commands("opencode")
        result = self.run_installer("2\n", FAIL_COMMAND="opencode reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("installed or updated successfully for OpenCode", result.stdout)
        self.assertIn("opencode reload", result.stdout)
        self.assertEqual(self.calls()[-1], ["opencode", "reload"])

    def test_opencode_does_not_mistake_similar_package_or_id_for_expskill(self):
        self.commands("opencode")
        listing = "ID VERSION SOURCE\nopencode-expskill 1.0 unrelated\nexp 0.1 opencode-expskill-extra"
        result = self.run_installer("2\n", OPENCODE_PLUGINS=listing)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["opencode", "plugin", "add", "opencode-expskill"], self.calls())
        self.assertEqual(self.calls()[-1], ["opencode", "reload"])

    def test_codex_leaves_unrelated_marketplaces_registered(self):
        self.codex_commands()
        listing = json.dumps({"marketplaces": [{"name": "expskill-extra"}, {"name": "other"}]})
        result = self.run_installer("1\n", CODEX_MARKETPLACES=listing)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any("remove" in call for call in self.calls()))

    def test_invalid_codex_marketplace_list_stops_before_changes(self):
        self.codex_commands()
        for listing in ("invalid", "{}", "[]", '{"marketplaces": null}',
                        '{"marketplaces": [{}]}', '{"marketplaces": [null]}'):
            with self.subTest(listing=listing):
                self.log.unlink(missing_ok=True)
                self.assert_failed(self.run_installer("1\n", CODEX_MARKETPLACES=listing), "inspect")
                self.assertEqual(self.calls(), [
                    ["git", "ls-remote", REMOTE, "refs/heads/codex-dist"],
                    ["codex", "plugin", "marketplace", "list", "--json"],
                ])
                self.assertFalse((self.home / ".codex").exists())

    def test_inspection_failures_do_not_attempt_install_or_update(self):
        self.codex_commands()
        self.commands("opencode")
        for selection, step, count in (("1\n", "inspect-marketplace", 2),
                                       ("2\n", "inspect-opencode", 1)):
            with self.subTest(step=step):
                self.log.unlink(missing_ok=True)
                self.assert_failed(self.run_installer(selection, FAIL_STEP=step), "inspect")
                self.assertEqual(len(self.calls()), count)

    def test_failed_codex_refresh_keeps_plugin_cache_and_can_be_retried(self):
        self.codex_commands()
        self.commands("opencode")
        first = self.run_installer("1\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        agents = self.home / ".codex" / "agents"
        agents.mkdir(parents=True)
        shipped = self.write_shipped_profile(agents, "designer")
        self.log.unlink()
        failed = self.run_installer("1 2\n", FAIL_STEP="marketplace")
        self.assert_failed(failed, "refresh")
        self.assertEqual(self.calls()[-1], ["codex", "plugin", "marketplace", "remove", "expskill"])
        self.assertTrue(self.state()["codex-installed"])
        self.assertTrue(shipped.is_file())
        self.log.unlink()
        failed = self.run_installer("1 2\n", FAIL_COMMAND="codex plugin marketplace add " + REMOTE + " --ref " + SHA)
        self.assert_failed(failed, "registration failed")
        self.assertTrue(self.state()["codex-installed"])
        self.assertNotIn("codex-marketplace", self.state())
        self.assertFalse(any(call[0] == "opencode" for call in self.calls()))
        recovered = self.run_installer("1 2\n")
        self.assertEqual(recovered.returncode, 0, recovered.stderr)
        self.assertTrue(self.state()["codex-installed"])
        self.assertFalse(shipped.exists())

    def test_failed_opencode_update_stops_later_hosts_without_removing_plugin(self):
        self.commands("opencode", "git", "hermes")
        first = self.run_installer("2\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.log.unlink()
        failed = self.run_installer("2 3\n", FAIL_STEP="opencode")
        self.assert_failed(failed, "OpenCode update failed")
        self.assertEqual(self.calls(), [
            ["opencode", "plugin", "list"],
            ["opencode", "plugin", "update", "opencode-expskill"],
        ])
        self.assertEqual(self.state()["opencode-target"], "opencode-expskill")

    def test_no_input_fails_without_running_a_host(self):
        self.assert_failed(self.run_installer(""), "selection")
        self.assertEqual(self.calls(), [])

    def test_missing_selected_prerequisites_are_actionable(self):
        self.assert_failed(self.run_installer("2\n"), "opencode")
        self.commands("codex")
        self.assert_failed(self.run_installer("1\n"), "git")
        self.commands("git")
        self.assert_failed(self.run_installer("1\n"), "python3")
        self.assertEqual(self.calls(), [])

    def test_failed_commands_stop_and_report_remedy(self):
        self.codex_commands()
        self.commands("hermes", "opencode")
        for selection, step, remedy, count in (
            ("1\n", "git", "network", 1),
            ("1\n", "marketplace", "network", 3),
            ("1\n", "plugin", "retry this installer", 4),
            ("2\n", "opencode", "npm access", 6),
            ("3\n", "hermes", "network", 2),
        ):
            with self.subTest(step=step):
                self.log.unlink(missing_ok=True)
                self.log.with_suffix(".state.json").unlink(missing_ok=True)
                self.assert_failed(self.run_installer(selection, FAIL_STEP=step), remedy)
                self.assertEqual(len(self.calls()), count)
                self.assertFalse((self.home / ".codex").exists())

    def test_missing_malformed_or_ambiguous_branch_never_installs(self):
        self.commands("git", "hermes")
        for value in ("", "main\trefs/heads/hermes-dist", SHA + "\trefs/tags/hermes-dist",
                      SHA + "\trefs/heads/hermes-dist\n" + SHA + "\trefs/heads/hermes-dist",
                      "a" * 39 + "\trefs/heads/hermes-dist"):
            with self.subTest(value=value):
                self.log.unlink(missing_ok=True)
                self.assert_failed(self.run_installer("3\n", GIT_RESULT=value), "hermes-dist")
                self.assertEqual(len(self.calls()), 1)

    def test_symlinked_agents_directory_is_refused(self):
        self.codex_commands()
        external = self.root / "external agents"
        external.mkdir()
        profile = self.write_shipped_profile(external, "review")
        (self.home / ".codex").mkdir()
        (self.home / ".codex" / "agents").symlink_to(external)
        self.assert_failed(self.run_installer("1\n"), "symlink")
        self.assertEqual(list(external.iterdir()), [profile])
        kept = profile.rename(external / "mine.toml")
        result = self.run_installer("1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(external.iterdir()), [kept])

    def test_readme_launcher_downloads_before_executing_and_preserves_stdin(self):
        readme = (ROOT / "README.md").read_text()
        self.assertLessEqual(len(readme.splitlines()), 10)
        for target in re.findall(r"\]\(([^)\s:#]+)(?:#[^)]*)?\)", readme):
            with self.subTest(link=target):
                self.assertTrue((ROOT / target).exists(), target)
        launcher = re.search(r"```bash\n(.*?)\n```", readme, re.S).group(1)
        self.commands("curl", "opencode", "git", "hermes")
        (self.bin / "bash").symlink_to("/bin/bash")
        result = subprocess.run(["/bin/bash", "-c", launcher], input="2 3\n", text=True,
                                capture_output=True, env=self.env, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["curl", "-fsSL", "https://raw.githubusercontent.com/g-imhoff/expskill/main/install.sh"],
            *[OPENCODE_LIST] * 5,
            ["opencode", "plugin", "add", "opencode-expskill"],
            ["opencode", "reload"],
            ["git", "ls-remote", REMOTE, "refs/heads/hermes-dist"],
            ["hermes", "plugins", "install", REMOTE, "--ref", SHA, "--force"],
        ])
        self.log.unlink()
        failed = subprocess.run(["/bin/bash", "-c", launcher], input="2 3\n", text=True,
                                capture_output=True, env={**self.env, "FAIL_STEP": "curl"}, timeout=15)
        self.assertNotEqual(failed.returncode, 0)
        self.assertNotIn("partial-download-executed", failed.stdout)
        self.assertEqual(len(self.calls()), 1)


if __name__ == "__main__":
    unittest.main()
