---
type: Decision
title: "ADR-0003 CDC WAL Streaming"
status: stable
generated:
  by: process:demo-compiler
  at: "2026-12-01T10:00:00Z"
verified:
  - by: human:demo-maintainer
    at: "2026-12-01T10:00:00Z"
stale_after: "2099-01-01"
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-admin
valid_from: "2026-10-15"
supersedes:
  - target: /wiki/decisions/0001-polling-outbox.md
    valid_from: "2026-10-15"
depends_on:
  - /wiki/concepts/outbox-pattern.md
sources:
  - id: rfc21
    resource: /_sources/2026-10-15-cdc-migration.md
    sha256: 2eca108762d32be4bf0826e6abb0a51c511738019b49b8690bb0bdbb08b249a4
---

# ADR-0003 — CDC WAL Streaming

Replaces the 500 ms polling worker in [/wiki/decisions/0001-polling-outbox.md](/wiki/decisions/0001-polling-outbox.md) with PostgreSQL WAL logical replication delivering p99 latency under 45 ms via [/wiki/entities/cdc-relay.md](/wiki/entities/cdc-relay.md).[^rfc21]
