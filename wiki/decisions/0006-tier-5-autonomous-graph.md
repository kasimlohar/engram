---
type: Decision
title: "Adopt experimental Tier 5 self-evolving consolidation, active defense, attested computation, merge queue, and no-wiki benchmark"
status: stable
generated:
  by: antigravity
  at: 2026-12-09T22:55:00Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T22:55:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
valid_from: 2026-12-09T22:55:00Z
stale_after: 2027-06-09
sources:
  - id: brief
    resource: /_sources/2026-12-09-tier-5-autonomous-graph.md
    sha256: dd40e7ed0f9780ae687993739827ace1c83e20efbdcf63789adb2a773979488f
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
depends_on:
  - /wiki/decisions/0005-tier-4-governed-enterprise.md
  - /wiki/decisions/0002-validator-gate.md
related:
  - /wiki/concepts/token-economics.md
  - /wiki/concepts/compilation-first-memory.md
  - /wiki/mocs/provenance-and-validation.md
  - /wiki/mocs/retrieval-and-qmd.md
  - /wiki/mocs/memory-design.md
---

# Adopt experimental Tier 5 self-evolving consolidation, active defense, attested computation, merge queue, and no-wiki benchmark

## Context

Tier 4 established LinkML governance, Ingress/Write/Egress boundaries, and RBAC
enforcement, yet long-lived agent graphs also decay from Mapmaker bloat, repeat
untracked extraction mistakes, remain exposed to dormant query-only memory
injections (`MINJA`), lack ephemeral runtime verification receipts, risk merge
races across concurrent worktrees, and need empirical ROI validation against a
stateless no-wiki control.[^brief][^research]

## Decision

Upgrade `engram/` to experimental Tier 5 while keeping Git-tracked OKF v0.2
Markdown as the sole canonical store and preserving all Tier 4 gates:

1. **Evidence-anchored offline dreaming.** Run `scripts/dream.py` inside
   isolated Git worktrees to audit claims strictly against `_sources/` and
   `.claims/` hashes, detect/repair broken links and missing hubs, run entity
   duplicate analytics, and enforce anti-Mapmaker size budgets.[^brief][^research]
2. **Five-stage Error Book.** Maintain `_errors/error_book.yaml` via
   `scripts/error_book.py` (`Discover -> Attribute -> Constrain -> Inject ->
   Verify & Close`), separating deterministic vs. factual errors and retiring
   temporary constraints after N consecutive clean runs.[^brief][^research]
3. **A-MemGuard runtime consensus defense.** Extend `scripts/egress.py` with
   `--high-stakes` parallel multi-path consensus checks, logging confirmed
   anomalies to `_quarantine/lessons.md` and tracking added latency and
   false-positive overrides in `metrics.jsonl`.[^brief][^research]
4. **OKF v0.2 runtime Attested Computation.** Emit runtime
   `type: Attested Computation` receipts under `_attestations/` via
   `scripts/attest.py` so execution verification stays separate from reviewed
   `wiki/` prose.[^brief][^research]
5. **Serialized multi-agent merge queue.** Replace ad-hoc worktree merges with
   `scripts/merge_queue.sh` (`acquire lock -> enforce single-writer partition
   -> rebase -> validate.py + write_gate.py -> fast-forward/merge -> release lock`).[^brief]
6. **Continuous no-wiki control benchmark & instruction budget.** Evaluate 18
   tasks in `eval/golden_tasks.yaml` via `eval/benchmark.py` against plain
   `grep` and Decomposition-RAG, while guarding `AGENTS.md` strictly below 150
   instructions in `scripts/validate.py`.[^brief][^research]

## Consequences

- **Positive:** offline consolidation, error constraints, high-stakes consensus,
  and ROI benchmarking operate deterministically without loosening Tier 4 RBAC
  or write gates.[^brief]
- **Negative:** high-stakes consensus adds parallel checking latency and
  potential false-positive friction, requiring `metrics.jsonl` tracking and
  authorized override support.[^brief][^research]

## Ruled out

- **Plausibility-driven dreaming edits.** Consolidation may never alter prose
  without recorded `_sources/`, transcript, or `.claims/` evidence.[^brief][^research]
- **Unbounded rule accumulation.** Both `AGENTS.md` (<150 instructions) and
  `_errors/error_book.yaml` (automatic retirement) bound prompt growth.[^brief][^research]

[^brief]: [Tier 5 autonomous graph upgrade brief](/_sources/2026-12-09-tier-5-autonomous-graph.md)
[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
