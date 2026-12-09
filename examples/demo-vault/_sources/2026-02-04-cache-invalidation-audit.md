# Cache Invalidation & Rate Limiter Audit (AUD-029)

Date: 2026-02-04
Author: Reliability Engineering Review
Scope: Post-incident load testing of Aurora Gateway and Redis state

## 1. Adaptive Sliding Window Upgrade
Fixed Token Bucket limits caused boundary burst spikes of 2.4x nominal QPS during
tenant batch settlements. Effective 2026-02-04, Aurora Gateway replaces the Token
Bucket limiter with an Adaptive Sliding Window algorithm capped at 1,500 requests
per minute and a smoothed 10-second sub-window decay.

## 2. Cache Invalidation Conflict with RFC-014
Load testing revealed that 300-second TTL-only expiration leaves revoked tenant API
keys active for up to 5 minutes. AUD-029 recommends event-driven Redis Pub/Sub
invalidation with a 15-second fallback TTL, directly contradicting RFC-014 Section 3's
300-second TTL-only rule.

## 3. Multi-Region Failover Notes (Provisional)
Preliminary chaos tests show active-active regional failover requires asynchronous
idempotency-key replication across regions within 250ms before promoting standby
gateways.
