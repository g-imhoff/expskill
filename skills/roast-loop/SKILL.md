---
name: roast-loop
description: Run $roast, fix each top issue, and repeat until it passes at 9 of 10 or the user's target. Only the user or another ExpSkill skill can load $roast-loop.
---

# Roast loop

Repeat this round until [`$roast`](../roast/SKILL.md) passes:

1. Run `$roast` on what the user named, with fresh reviewers. Keep the categories and target from the first round.
2. Launch one fixer per top issue, each in its own git worktree and branch. A fixer repairs the cause, reruns the affected checks, commits, and reports what passed. Fix uncommitted work, or work outside git, in place with one fixer at a time, and leave it uncommitted.
3. Merge the fixes one at a time, rerun the checks on the result, and delete the worktrees and branches you merged.

There is no round limit. Stop before the target only when a whole round neither raises a score nor fixes an issue, or when a fix needs a decision only the user can make. Say what blocks it.

A score goes up only when evidence shows the issue was fixed or was never real.

Finish in chat with one table of every round's scores, the fixes and the checks that prove them, and the result.
