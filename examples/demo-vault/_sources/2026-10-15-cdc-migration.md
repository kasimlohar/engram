# RFC-021: CDC Relay Migration

Starting 2026-10-15, CDC Relay replaces polling outbox workers by tailing PostgreSQL WAL logical replication slots at p99 latency under 45 ms.
ADR-0001 polling interval (500 ms) is deprecated in favor of ADR-0003 CDC streaming.
During canary testing, team B reported partition hotspots when sharding strictly by merchant_id vs composite account_month keys.
