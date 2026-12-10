---
description: Ingest evidence into engram/_sources/ and compile verified OKF v0.2 nodes
agent: build
---

Load the `engram-ingest` skill and process the requested source: `$ARGUMENTS`.

1. Route external input through `engram ingress --source-uri <uri> --slug <slug> --input <file>` (never read untrusted sources directly or edit `engram/_sources/` manually).
2. Draft synthesis in `engram/research/` with `sources[].sha256` and `.claims/` span hashes.
3. Gate canonical promotion to `engram/wiki/` with `engram write-gate`, append to `engram/log.md`, and run `engram validate`.
