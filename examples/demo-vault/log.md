# engram Demo Vault Log

Append-only. New entries go at the bottom; never edit or reorder prior entries.

## 2026-03-05T10:00:00Z — ingest

- Ingested synthetic RFC-014 (`/_sources/2026-01-10-aurora-architecture-rfc.md`),
  AUD-029 (`/_sources/2026-02-04-cache-invalidation-audit.md`), and SEC-007
  (`/_sources/2026-03-01-rbac-tenant-isolation-spec.md`).

## 2026-03-05T12:00:00Z — canonicalize

- Compiled 12 canonical nodes under `wiki/` (including domain MOCs, entities,
  concepts, and bi-temporal decisions) plus 1 draft research note under `research/`.
- Flagged open `> CONFLICT:` in [/wiki/concepts/cache-invalidation-strategy.md](/wiki/concepts/cache-invalidation-strategy.md).
- Bound `.claims/` source-span hashes and logged quarantined sample write under `_quarantine/`.
