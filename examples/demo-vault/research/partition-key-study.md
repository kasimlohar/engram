---
type: ResearchNote
title: "Partition Key Study Draft"
status: draft
generated:
  by: process:demo-compiler
  at: "2026-12-01T10:00:00Z"
stale_after: "2099-01-01"
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-admin
related:
  - /wiki/entities/cdc-relay.md
  - /wiki/entities/ledger-service.md
sources:
  - id: rfc21
    resource: /_sources/2026-10-15-cdc-migration.md
    sha256: 2eca108762d32be4bf0826e6abb0a51c511738019b49b8690bb0bdbb08b249a4
---

# Partition Key Study Draft

> CONFLICT: RFC-021 notes canary hotspots when sharding purely by `merchant_id` versus composite `account_month` keys; hold shard-key migration pending throughput replay.[^rfc21]

Evaluating synthetic partition skew across [/wiki/entities/cdc-relay.md](/wiki/entities/cdc-relay.md) and [/wiki/entities/ledger-service.md](/wiki/entities/ledger-service.md).[^rfc21]
