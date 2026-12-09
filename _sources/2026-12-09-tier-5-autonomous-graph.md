# Tier 5 Upgrade Brief: Self-Evolving & Active-Defense Autonomous Graph

Upgrade the existing Markdown knowledge graph in `engram/` from Tier 4 to an experimental Tier 5 (Self-Evolving & Active-Defense Autonomous Graph). Keep Git-tracked OKF v0.2 Markdown as the sole source of truth and preserve all Tier 4 security gates while adding offline consolidation, closed-loop error learning, active runtime poisoning defense, multi-agent merge serialization, and continuous ROI benchmarking.

### 1. Build Evidence-Anchored Offline "Dreaming" (`engram/scripts/dream.py`)
- Implement a scheduled offline consolidation pass (runnable via cron or CI) that executes inside an isolated Git worktree and opens a PR for human review:
  - Audit canonical `wiki/` nodes strictly against recorded evidence (`_sources/`, raw session transcripts, and `.claims/` span hashes)—never revise claims based on plausibility alone.
  - Detect and repair broken links, missing hub pages, and entity duplicates using Tier 3 graph analytics.
  - Enforce **anti-Mapmaker size budgets**: flag or split bloated pages, defragment sprawling directories into focused nodes, and alert if total `wiki/` size exceeds a configurable ratio relative to `_sources/`.

### 2. Implement the Five-Stage Error Book (`engram/_errors/`)
- Create `engram/_errors/error_book.yaml` and `engram/scripts/error_book.py` implementing the `Discover → Attribute → Constrain → Inject → Verify & Close` self-correction loop:
  - **Discover & Attribute:** Log deterministic failures (broken links, hash drift, schema errors) separately from factual/extraction errors surfaced in PR reviews or audits.
  - **Constrain & Inject:** Convert recurring failure root causes into short, scoped temporary constraints injected into ingestion/consolidation prompts.
  - **Verify & Close:** Automatically retire constraints once validated clean across N subsequent runs so temporary fixes never accumulate into permanent prompt bloat.

### 3. Layer Runtime Consensus Defense (`A-MemGuard` Pattern)
- Extend `engram/scripts/egress.py` with a `--high-stakes` flag for sensitive or shared multi-user queries:
  - Run parallel reasoning-path consensus checks across independent retrieval/reasoning paths over recalled nodes to catch dormant memory-poisoning payloads (e.g., query-only MINJA injections) before final output.
  - Log confirmed anomalies to `engram/_quarantine/lessons.md` (read-only warning patterns) and quarantine implicated nodes for human audit.
  - Track added latency and false-positive overrides in `engram/metrics.jsonl`.

### 4. Add OKF v0.2 Runtime `Attested Computation` (`engram/scripts/attest.py`)
- Support OKF v0.2 `type: Attested Computation` runtime verification records (`executor.receipt`, `attester.resource`, timestamp, and linked canonical node paths) stored outside static `wiki/` prose (e.g., `engram/_attestations/`).
- Use these receipts to attest dynamic query or tool-execution outputs per run without polluting human-reviewed Markdown pages.

### 5. Enforce Serialized Multi-Agent Merge Queues (`engram/scripts/merge_queue.sh`)
- Replace ad-hoc worktree merges with a deterministic serialized integration queue for concurrent agents:
  - Enforce strict single-writer file partitioning (one agent per entity file; never allow parallel edits to shared summary tables).
  - Execute atomically: `acquire lock → rebase worktree branch on main → run validate.py + write_gate.py → fast-forward/merge → release lock`.

### 6. Build a Continuous No-Wiki Control Benchmark (`engram/eval/`)
- Create `engram/eval/golden_tasks.yaml` (15–20 realistic single-fact, multi-hop, and contradiction queries over your corpus) and `engram/eval/benchmark.py`.
- Compare the full `engram/` stack against a stateless no-wiki control baseline (plain `grep` and Decomposition-RAG over `_sources/`), logging:
  - Task accuracy and claim-citation alignment rate.
  - Query latency, total token spend, and break-even query amortization against ingest + dreaming costs.
  - Claim staleness rate over time.

### 7. Guard `engram/AGENTS.md` Budget & Verify End-to-End
- Enforce a hard instruction ceiling in `engram/scripts/validate.py` keeping `engram/AGENTS.md` strictly under **150 instructions** (every rule retaining an inline *why* comment and optional retirement condition to prevent catastrophic remembering).
- Verify end-to-end by running:
  1. One `dream.py` pass inside a worktree that detects a simulated dead link and size-budget violation.
  2. One full Error Book cycle (`Discover` → `Inject` → `Verify & Close`).
  3. One `--high-stakes` consensus query in `egress.py` and one `attest.py` receipt.
  4. A baseline run of `engram/eval/benchmark.py` writing results to `engram/metrics.jsonl`.
