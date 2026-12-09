Upgrade the existing Markdown knowledge graph in `engram/` from Tier 3 to Tier 4 (Governed Enterprise Knowledge Layer). Keep Git-tracked OKF v0.2 Markdown as the canonical source of truth while adding formal ontology validation, deterministic Ingress/Write/Egress security gates, code-enforced RBAC, CI governance, and enterprise catalog export.

### 1. Formalize the Ontology & Schema (`engram/schema/`)
- Define canonical node types (`Concept`, `Entity`, `Decision`, etc.) and allowed typed edge predicates in a formal **LinkML** model (or strict JSON Schema + optional SHACL shapes) under `engram/schema/` to prevent cross-team vocabulary drift.
- Require governance frontmatter fields on `wiki/` and `research/` nodes: `trust_tier` (`trusted` | `semi-trusted` | `untrusted`), `tenant`, and `acl` (allowed roles/groups), alongside OKF v0.2 `verified` and `stale_after` fields.
- Generate strict JSON Schemas from `engram/schema/` and wire schema validation into `engram/scripts/validate.py`.

### 2. Build the Deterministic Ingress Gate (`engram/scripts/ingress.py`)
- Route all external or untrusted inputs through `ingress.py` before saving to `engram/_sources/`:
  - Enforce a configurable source allowlist (`engram/schema/allowlist.yaml`).
  - Redact PII and secrets deterministically.
  - Strip zero-width characters, Unicode bidirectional overrides, HTML comments, hidden CSS (`display:none`), and suspected Base64 smuggling; record any triggered flags.
  - Assign `trust_tier` by source URI rule with weakest-level propagation when combining sources.
  - Emit sanitized payloads wrapped in per-run random nonce delimiters explicitly tagged as untrusted data for downstream extraction.

### 3. Enforce the 5-Stage Write Gate & Quarantine (`engram/scripts/write_gate.py`)
- Create `engram/_quarantine/` for rejected or flagged writes.
- Require every write or promotion into `engram/wiki/` to pass five deterministic checks:
  1. Zero unresolved sanitization flags from `ingress.py`.
  2. Valid provenance URI and matching SHA-256 hash in `_sources/` and `.claims/`.
  3. **Trust monotonicity:** Lower-trust sources cannot overwrite or weaken higher-trust canonical pages.
  4. **Fail-closed 4-eyes review:** A separate review pass (using a distinct model from extraction) returns a strict JSON verdict checking for prompt injection or unauthorized rule/policy edits; any unparseable response fails closed into `_quarantine/`.
  5. **Conflict escalation:** Contradictions against existing canonical claims route to a human-reviewed PR rather than auto-merging.

### 4. Add Code-Enforced Egress RBAC & Read-Time Delimiters (`engram/scripts/egress.py`)
- Build a unified retrieval wrapper (`egress.py`) over `qmd`, `graph_query.py`, and file reads that filters all results by caller `tenant` and `acl` roles **in deterministic code** before any text enters an LLM prompt—never rely on prompt rules for confidentiality.
- Partition derived indexes (`qmd` collections and Neo4j labels/properties) by `tenant` namespace.
- Wrap all recalled Markdown snippets in read-time nonce delimiters to prevent dormant memory-poisoning payloads from executing as instructions.

### 5. Wire CI Governance, Catalog Export & Telemetry
- Add CI checks (`.github/workflows/engram-ci.yml`) enforcing `validate.py`, `write_gate.py`, `gitleaks`, link/Markdown linting (`lychee` and `mdsmith` or `markdownlint-cli2`), and strict separation between read-only agent jobs and PR-gated writers requiring human CODEOWNERS approval on `engram/wiki/`.
- Create `engram/scripts/export_catalog.py` to package `verified` OKF v0.2 nodes into a portable bundle for external enterprise catalogs (e.g., Cloud Knowledge Catalog) or downstream dynamic-archive RAG pipelines.
- Instrument `engram/metrics.jsonl` to log four operational metrics: cost per ingest, query cost & latency, claim staleness rate, and quarantined write count.

### 6. Update `engram/AGENTS.md` & Verify End-to-End
- Keep `engram/AGENTS.md` under 120 lines (retaining inline *why* comments on every rule) and add rules for:
  - Mandatory Ingress → Write Gate → Egress boundaries (never read raw untrusted sources or bypass `egress.py`).
  - Model tiering (use smaller/cheaper models for classification, linking, and linting; reserve frontier models for cross-document synthesis and 4-eyes review).
  - Escalation of quarantined items and `trust_tier` conflicts to human PR review.
- Verify end-to-end by testing:
  1. An `untrusted` source containing an HTML-comment injection and zero-width chars is sanitized, flagged, and blocked by `write_gate.py` from modifying a `trusted` canonical node (routed to `_quarantine/`).
  2. `egress.py` hides restricted nodes from an unauthorized role across both `qmd` and `graph_query.py`.
  3. All schema, secret, link, and `.claims/` checks pass in CI and `export_catalog.py` outputs a valid OKF v0.2 bundle.
