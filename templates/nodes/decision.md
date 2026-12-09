---
type: Decision
title: "0001 — Decision Title"
status: draft
generated:
  by: agent-name
  at: 2026-01-01T00:00:00Z
valid_from: 2026-01-01
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-01-01
sources:
  - id: src1
    resource: /_sources/2026-01-01-source-slug.md
    sha256: "0000000000000000000000000000000000000000000000000000000000000000"
depends_on:
  - /wiki/entities/example-entity.md
---

# 0001 — Decision Title

## Context

Problem statement and constraints.[^src1]

## Decision

Chosen architecture or policy and why alternatives were ruled out.[^src1]

[^src1]: [Source description](/_sources/2026-01-01-source-slug.md)
