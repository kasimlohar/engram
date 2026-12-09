# OpenCode — engram Memory Pointer

Follow the vault contract in `AGENTS.md` (strictly under 150 instructions) when reading or compiling memory.

- Search & read through code-enforced RBAC: `engram egress search "<query>" --tenant default --roles engram-reader`
- Graph traversal & analytics: `engram query analytics` / `engram query expand <path>`
- Ingest external sources: `engram ingress --source-uri <uri> --slug <slug> --input <file>`
- Gate canonical promotions: `engram write-gate --candidate <file> --target </wiki/...>`
- Verify provenance, `.claims/` spans, and links before commit: `engram validate`
