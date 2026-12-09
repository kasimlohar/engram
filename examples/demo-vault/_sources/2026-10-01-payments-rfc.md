# RFC-014: Northstar Payments Reliability Baseline

The Ledger Service uses a PostgreSQL transactional outbox table (`outbox_events`) polled every 500 ms before emitting settlement events.
Every mutating Gateway API call requires a client-generated `Idempotency-Key` UUID stored with a 24-hour replay TTL.
On retryable 503 downstream responses, Gateway API executes bounded exponential backoff (base 100 ms, factor 2, max 4 attempts).
Note: Updated replay window policy extended idempotency retention from 24 hours to 72 hours on 2026-11-15.
