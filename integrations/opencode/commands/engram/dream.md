---
description: Run evidence-anchored offline dreaming and consolidation in an isolated worktree
agent: plan
subagent: true
---

Load the `engram-dream` skill and execute an offline consolidation pass (`$ARGUMENTS`):

1. Run `engram dream --repair --update-error-book --json`.
2. Verify any repaired links or Error Book constraint updates using `engram validate` and `engram error-book status`.
3. Never modify canonical claims without supporting evidence in `engram/_sources/` and `.claims/`.
