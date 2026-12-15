---
name: roast
description: Score any work with one adversarial reviewer per category and report each category's top issue. Only the user or another ExpSkill skill can load $roast.
---

# Roast

Roast whatever the user names: a diff, a branch, a whole project, a design, a running server. With nothing named, roast the current branch's changes, including uncommitted work.

1. Look at the target, then pick five to eight categories that fit it. Say in one line what good looks like for each.
2. Launch one fresh reviewer per category, in parallel, on the models the user names. Reviewers leave the target unchanged. Each one tries to prove the work is bad from its angle, with evidence it gathered itself: files and lines, command output, measurements, screenshots.
3. Each reviewer returns a score from 0 to 10, the single most important fix or "none", and its evidence. 0 is broken and 9 is ready for a person to review. Use decimals when the user asks for them or names a decimal target. A missing or incomplete reply scores 0.

Report in chat: a table of category, score, top issue, and evidence, then the average as the overall score, the commit reviewed, and pass or fail. It passes when every category reaches the target. The target is 9 unless the user names another, and it applies to the overall score when the user says overall.

Stop at the report. Keep it in chat, and delete the builds, renders, and other files the reviewers made.
