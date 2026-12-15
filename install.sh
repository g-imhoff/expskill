#!/usr/bin/env bash
# Run with Bash 3.2+ on macOS or Linux. Selected hosts install or update in order.
set -eu

remote='https://github.com/g-imhoff/expskill.git'
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }
require() { command -v "$1" >/dev/null 2>&1 || fail "Install $1 and put it on PATH, then run this installer again."; }

add_host() {
    case " ${hosts[*]-} " in
        *" $1 "*) ;;
        *) hosts+=("$1") ;;
    esac
}

resolve_release() {
    branch=$1
    resolved=$(git ls-remote "$remote" "refs/heads/$branch") ||
        fail "Cannot read $branch. Check network access to $remote, then retry."
    sha=${resolved%%[[:space:]]*}
    if [[ ! $sha =~ ^[0-9a-fA-F]{40}$ ]] || [[ $resolved != "$sha"$'\t'"refs/heads/$branch" ]]; then
        fail "Expected one published commit on refs/heads/$branch. Check that the distribution branch exists, then retry."
    fi
}

printf 'Install ExpSkill into:\n  1) Codex\n  2) OpenCode\n  3) Hermes\n  4) Claude Code\n  5) Antigravity\n  all) All providers\n'
while :; do
    printf 'Choose providers (e.g. 1 5, or all): '
    IFS= read -r selection || fail 'No provider selection received. Run again and choose 1, 2, 3, 4, 5, or all.'
    hosts=()
    valid=true
    IFS=$' ,\t' read -r -a choices <<< "$selection"
    for choice in "${choices[@]-}"; do
        case "$choice" in
            1|[Cc][Oo][Dd][Ee][Xx]) add_host Codex ;;
            2|[Oo][Pp][Ee][Nn][Cc][Oo][Dd][Ee]) add_host OpenCode ;;
            3|[Hh][Ee][Rr][Mm][Ee][Ss]) add_host Hermes ;;
            4|[Cc][Ll][Aa][Uu][Dd][Ee]*) add_host Claude ;;
            5|[Aa][Nn][Tt][Ii][Gg][Rr][Aa][Vv][Ii][Tt][Yy]|[Aa][Gg][Yy]) add_host Antigravity ;;
            [Aa][Ll][Ll]) add_host Codex; add_host OpenCode; add_host Hermes; add_host Claude; add_host Antigravity ;;
            '') ;;
            *) valid=false ;;
        esac
    done
    if "$valid" && [ "${#hosts[@]}" -gt 0 ]; then
        break
    fi
    printf 'Enter provider numbers or names separated by spaces or commas, or all.\n'
done

# Check every selected CLI before the first installation changes anything.
for host in "${hosts[@]}"; do
    case "$host" in
        Codex) require codex; require git; require python3 ;;
        OpenCode) require opencode ;;
        Hermes) require hermes; require git ;;
        Claude) require claude; require git; require python3 ;;
        Antigravity) require agy; require git ;;
    esac
done

for host in "${hosts[@]}"; do
    case "$host" in
    Codex)
        resolve_release codex-dist
        marketplaces=$(codex plugin marketplace list --json) ||
            fail 'Cannot inspect Codex marketplaces. Check the error above, then retry.'
        registered=$(python3 - "$marketplaces" <<'PY'
import json
import sys

try:
    result = json.loads(sys.argv[1])
    entries = result.get("marketplaces") if isinstance(result, dict) else None
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or not isinstance(entry.get("name"), str)
        for entry in entries
    ):
        raise ValueError("expected a marketplaces list with named entries")
    print("true" if any(entry["name"] == "expskill" for entry in entries) else "false")
except ValueError as error:
    print("Cannot read Codex marketplace list: " + str(error), file=sys.stderr)
    sys.exit(1)
PY
        ) || fail 'Cannot inspect Codex marketplaces. Update the Codex CLI, then retry.'
        # Adding the same marketplace with a new --ref conflicts. Keep the
        # installed plugin cache while replacing only its marketplace snapshot.
        if "$registered"; then
            printf 'Refreshing the ExpSkill marketplace for Codex...\n'
            codex plugin marketplace remove expskill ||
                fail 'Cannot refresh the Codex ExpSkill marketplace. Check the error above, then retry.'
        fi
        codex plugin marketplace add "$remote" --ref "$sha" ||
            fail 'Codex marketplace registration failed. Check the error above and network access, then retry this installer.'
        codex plugin add expskill@expskill ||
            fail 'Codex plugin installation failed. Check the error above, then retry this installer.'
        python3 - "${CODEX_HOME:-$HOME/.codex}" <<'PY' ||
import os
from pathlib import Path
import sys
import tempfile

stale = ("expskill-critical-reviewer.toml", "expskill-implementer-high.toml", "expskill-reviewer.toml", "expskill-verifier.toml", "expskill-verifier-low.toml", "expskill-designer.toml", "expskill-explorer.toml", "expskill-implementer.toml", "expskill-planner.toml", "expskill-review.toml", "expskill-spec.toml", "expskill-test-engineer.toml")
shipped = {
    "designer.toml": "Run one Design session inside its isolated helper-owned worktree.",
    "explorer.toml": "Gather bounded codebase evidence read-only.",
    "implementer.toml": "Implement exactly one owned node with task-local red-green-refactor.",
    "planner.toml": "Own one Plan session and its private Plan Graph, keeping tracked source read-only.",
    "review.toml": "Independently review one immutable implementation candidate.",
    "spec.toml": "Independently judge one immutable candidate against its accepted specification.",
    "test-engineer.toml": "Define shared acceptance tests and regression targets for a development change.",
}

try:
    agents = Path(sys.argv[1]) / "agents"
    backup_root = agents.parent / "agent-backups"
    retired = [agents / name for name in stale if os.path.lexists(str(agents / name))]
    for name, description in shipped.items():
        profile = agents / name
        if not profile.is_symlink() and profile.is_file():
            if ('description = "' + description + '"').encode() in profile.read_bytes().splitlines():
                retired.append(profile)
    for legacy in sorted(agents.glob("expskill-backup-*")):
        if not legacy.is_symlink() and legacy.is_dir():
            retired.append(legacy)
    if retired:
        if agents.is_symlink():
            raise ValueError("agents directory is a symlink: " + str(agents))
        if backup_root.is_symlink() or (backup_root.exists() and not backup_root.is_dir()):
            raise ValueError("agent backup storage is not a regular directory: " + str(backup_root))
        backup_root.mkdir(exist_ok=True)
        archive = Path(tempfile.mkdtemp(prefix="expskill-backup-", dir=str(backup_root)))
        print("Moving retired ExpSkill agent profiles to " + str(archive), flush=True)
        for path in retired:
            os.replace(str(path), str(archive / path.name))
except (OSError, ValueError) as error:
    print("Could not retire ExpSkill agent profiles: " + str(error), file=sys.stderr)
    sys.exit(1)
PY
            fail 'Codex plugin is installed, but agent profiles from an earlier ExpSkill release were not retired. Resolve the path error above, then retry this installer.'
        printf 'ExpSkill installed or updated successfully for Codex. Review and trust the plugin hook in /hooks, then start a new Codex session.\n'
        ;;
    OpenCode)
        target=''
        for delay in 0 2 2 2 2; do
            sleep "$delay"
            plugins=$(opencode plugin list) ||
                fail 'Cannot inspect OpenCode plugins. Check the error above, then retry.'
            # OpenCode lists ID, VERSION, SOURCE. Retain a configured version spec
            # as the update target and match the package name exactly.
            while IFS=$' \t' read -r plugin_id version source rest; do
                case "$source" in
                    opencode-expskill|opencode-expskill@*) target=$source; break 2 ;;
                esac
            done <<< "$plugins"
        done
        if [ -n "$target" ]; then
            opencode plugin update "$target" ||
                fail 'OpenCode update failed. Check the error above and npm access, then retry.'
        else
            opencode plugin add opencode-expskill ||
                fail 'OpenCode installation failed. Check the error above and npm access, then retry.'
        fi
        # The background server keeps serving the previously loaded plugin
        # copy until it reloads; a new session alone still gets the old code.
        # Keep only the first output line: a reload failure is usually stale
        # server state (for example a tracked directory deleted since), and
        # the full trace buries the action the user must take.
        reload_output=$(opencode reload 2>&1) || {
            reload_line=${reload_output%%$'\n'*}
            [ -n "$reload_line" ] || reload_line="the background server did not respond"
            printf 'Note: OpenCode did not reload (%s). Restart OpenCode (or run: opencode reload) to activate the updated plugin.\n' "$reload_line"
        }
        printf 'ExpSkill installed or updated successfully for OpenCode. Start a new OpenCode session.\n'
        ;;
    Hermes)
        resolve_release hermes-dist
        # Hermes update refuses pinned installs. --force replaces an existing
        # package with the latest release and also works for a first install.
        hermes plugins install "$remote" --ref "$sha" --force ||
            fail 'Hermes installation or update failed. Check the error above and network access, then retry.'
        printf 'ExpSkill installed or updated successfully for Hermes. Start a new Hermes session.\n'
        ;;
    Claude)
        resolve_release claude-dist
        # Claude Code marketplace sources pin a branch with a #ref suffix
        # (the CLI has no --ref flag). The claude-dist branch moves on each
        # release, so installs track the latest published marketplace.
        source="$remote#claude-dist"
        marketplaces=$(claude plugin marketplace list --json) ||
            fail 'Cannot inspect Claude Code marketplaces. Check the error above, then retry.'
        registered=$(python3 - "$marketplaces" <<'PY'
import json
import sys

try:
    entries = json.loads(sys.argv[1])
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or not isinstance(entry.get("name"), str)
        for entry in entries
    ):
        raise ValueError("expected a marketplaces list with named entries")
    print("true" if any(entry["name"] == "expskill" for entry in entries) else "false")
except ValueError as error:
    print("Cannot read Claude Code marketplace list: " + str(error), file=sys.stderr)
    sys.exit(1)
PY
        ) || fail 'Cannot inspect Claude Code marketplaces. Update the Claude Code CLI, then retry.'
        if "$registered"; then
            printf 'Refreshing the ExpSkill marketplace for Claude Code...\n'
            claude plugin marketplace update expskill ||
                fail 'Cannot refresh the Claude Code ExpSkill marketplace. Check the error above, then retry.'
        else
            claude plugin marketplace add "$source" ||
                fail 'Claude Code marketplace registration failed. Check the error above and network access, then retry this installer.'
        fi
        installed_json=$(claude plugin list --json) ||
            fail 'Cannot inspect Claude Code plugins. Check the error above, then retry.'
        present=$(python3 - "$installed_json" <<'PY'
import json
import sys

try:
    entries = json.loads(sys.argv[1])
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or not isinstance(entry.get("id"), str)
        for entry in entries
    ):
        raise ValueError("expected a plugins list with identified entries")
    print("true" if any(entry["id"] == "expskill@expskill" for entry in entries) else "false")
except ValueError as error:
    print("Cannot read Claude Code plugin list: " + str(error), file=sys.stderr)
    sys.exit(1)
PY
        ) || fail 'Cannot inspect Claude Code plugins. Update the Claude Code CLI, then retry.'
        scopes=$(python3 - "$installed_json" <<'PY'
import json
import sys

try:
    entries = json.loads(sys.argv[1])
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or not isinstance(entry.get("id"), str)
        for entry in entries
    ):
        raise ValueError("expected a plugins list with identified entries")
    seen = []
    for entry in entries:
        if entry.get("id") != "expskill@expskill":
            continue
        scope = entry.get("scope") or "-"
        if scope not in seen:
            seen.append(scope)
    print("\n".join(seen))
except ValueError as error:
    print("Cannot read Claude Code plugin list: " + str(error), file=sys.stderr)
    sys.exit(1)
PY
        ) || fail 'Cannot inspect Claude Code plugins. Update the Claude Code CLI, then retry.'
        if "$present"; then
            # Refresh every scope holding the plugin. An unscoped update
            # reaches only one scope and leaves the others stale.
            while IFS= read -r scope; do
                [ -n "$scope" ] || continue
                if [ "$scope" = "-" ]; then
                    claude plugin update expskill@expskill ||
                        fail 'Claude Code update failed. Check the error above and network access, then retry.'
                else
                    claude plugin update expskill@expskill -s "$scope" ||
                        fail "Claude Code update failed for scope $scope. Check the error above and network access, then retry."
                fi
            done <<< "$scopes"
        else
            claude plugin install expskill@expskill ||
                fail 'Claude Code installation failed. Check the error above and network access, then retry.'
        fi
        printf 'ExpSkill installed or updated successfully for Claude Code. Start a new Claude Code session.\n'
        ;;
    Antigravity)
        resolve_release antigravity-dist
        # Antigravity clones a GitHub branch URL and replaces an existing
        # installation in place when re-run.
        agy plugin install "${remote%.git}/tree/antigravity-dist" ||
            fail 'Antigravity installation or update failed. Check the error above and network access, then retry.'
        printf 'ExpSkill installed or updated successfully for Antigravity. Start a new Antigravity session.\n'
        ;;
    esac
done
