# Benchmark Note: Query Traversal Budgeting

Multi-hop graph queries must stay bounded at <= 3 hops and inspect only top-5 retrieved nodes before escalation.
Single-fact lookups align with lexical BM25/grep baselines, while compiled typed edges improve cross-service dependency tracing.
