---
type: Decision
title: "{{title}}"
status: stable
generated:
  by: "{{agent_id}}"
  at: "{{timestamp}}"
verified:
  - by: "human:{{reviewer}}"
    at: "{{timestamp}}"
stale_after: "{{stale_after}}"
sources:
  - id: src1
    resource: /_sources/{{source_file}}
    sha256: "{{source_sha256}}"
supersedes: []
depends_on: []
---

# {{title}}

## Context

Problem statement and constraints.[^src1]

## Decision

Chosen architecture and trade-offs.[^src1]

## Consequences

Operational impact and verification requirements.

## References

[^src1]: [/_sources/{{source_file}}](/_sources/{{source_file}})
