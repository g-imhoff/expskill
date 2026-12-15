---
name: autonomous-run
description: Take an idea to a pull request ready for review without waiting for the user, ending with $roast-loop. Only the user can load $autonomous-run.
---

# Autonomous run

Read the code first. If a wrong guess would waste the run, interview the user now with [`$grill-me`](../grill-me/SKILL.md), and start as soon as its questions are answered. From then on work alone: decide for the user within their request, and keep a list of the decisions that mattered.

Use subagents for the work, on the models the user names.

1. Create a branch and implement the idea.
2. Launch fresh subagents to verify that it does what the user asked, review it for bugs, security, and speed, and test it in the real app. Fix what they find and repeat until nothing important is left.
3. Push the branch and open a draft pull request.
4. Run [`$roast-loop`](../roast-loop/SKILL.md) on the pull request and push its fixes.
5. Once the loop passes and the pull request's checks are green, write its description and mark it ready for review. Open with the problem in the user's words, then the fix, your decisions, what was tested, and what is still unproven.

Merge only if the user asked for it. If the run gets blocked, leave the pull request as a draft and say what is missing.

Finish with the pull request link, your decisions, and anything still open.
