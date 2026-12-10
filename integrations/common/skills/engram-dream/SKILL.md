---
name: engram-dream
description: >-
  Run evidence-anchored offline consolidation (`engram dream`), isolated Git worktree
  entity resolution (`engram consolidate`), Error Book constraint lifecycle updates, and
  serialized multi-agent integration (`engram merge-queue`).
---

# engram Offline Consolidation & Dreaming

1. **Dream Audit:** Run `engram dream --repair --update-error-book` inside an isolated Git worktree (or `--no-worktree` for dry-run inspection) to check broken links, `.claims/` staleness, missing MOC hubs, and anti-Mapmaker size budgets.
2. **Evidence-Only Revisions:** Never revise canonical claims based on plausibility alone; anchor every change in `engram/_sources/` or `.claims/` hashes.
3. **Error Book Loop:** Review active constraints with `engram error-book inject` and advance clean-run retirement via `engram error-book verify`.
4. **Serialized Merge:** Integrate concurrent worktree branches strictly via `engram merge-queue --branch <branch> --owns <files>`.
