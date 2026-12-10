# Aurora API Gateway Architecture RFC (RFC-014)

Date: 2026-01-10
Author: Platform Architecture Working Group
Status: Approved Baseline

## 1. Overview
Aurora Gateway is the unified ingress proxy and rate-limiting tier sitting in front
of the Ledger Service and Webhook Dispatcher. Every external tenant request enters
through Aurora Gateway, which enforces per-tenant quotas, idempotency keys, and
request signing before forwarding traffic to internal gRPC backends.

## 2. Rate Limiting Baseline
Initial production traffic uses a fixed-capacity Token Bucket limiter configured at
1,200 requests per minute with a burst ceiling of 200 requests. Each tenant bucket
state is stored in Redis with a 60-second TTL window.

## 3. Caching & Invalidation Recommendation
RFC-014 recommends deterministic TTL-based cache expiration (TTL = 300 seconds) for
routing policy tables to avoid pub/sub fanout storms during multi-zone failover.

## 4. Ledger Service & Idempotency
The Ledger Service processes double-entry settlement postings over PostgreSQL 16.
Webhook deliveries require an `X-Aurora-Idempotency-Key` header persisted for 24 hours
so duplicate retries from upstream payment rails never double-post ledger entries.
