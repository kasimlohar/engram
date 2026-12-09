---
type: Entity
title: "CDC Relay"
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
depends_on:
  - /wiki/decisions/0003-cdc-streaming.md
  - /wiki/entities/ledger-service.md
sources:
  - id: rfc21
    resource: /_sources/2026-10-15-cdc-migration.md
    sha256: 2eca108762d32be4bf0826e6abb0a51c511738019b49b8690bb0bdbb08b249a4
---

# CDC Relay

Logical-replication consumer tailing PostgreSQL WAL slots at p99 latency under 45 ms per [/wiki/decisions/0003-cdc-streaming.md](/wiki/decisions/0003-cdc-streaming.md).[^rfc21]
