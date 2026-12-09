---
type: MOC
title: "Northstar Architecture MOC"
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
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
  - id: rfc21
    resource: /_sources/2026-10-15-cdc-migration.md
    sha256: 2eca108762d32be4bf0826e6abb0a51c511738019b49b8690bb0bdbb08b249a4
---

# Northstar Architecture MOC

Core domain hub linking services, storage concepts, and streaming decisions.[^rfc14][^rfc21]

## Services & Concepts

- [/wiki/entities/ledger-service.md](/wiki/entities/ledger-service.md)
- [/wiki/entities/gateway-api.md](/wiki/entities/gateway-api.md)
- [/wiki/entities/cdc-relay.md](/wiki/entities/cdc-relay.md)
- [/wiki/concepts/outbox-pattern.md](/wiki/concepts/outbox-pattern.md)
- [/wiki/decisions/0001-polling-outbox.md](/wiki/decisions/0001-polling-outbox.md)
- [/wiki/decisions/0003-cdc-streaming.md](/wiki/decisions/0003-cdc-streaming.md)
