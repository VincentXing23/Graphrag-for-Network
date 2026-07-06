# Three-Minute Demo Script

1. Goal: show a minimal BGP-backed network digital twin loop.
2. Topology: four routers with two paths from `r1` to `r4`: `r1 -> r2 -> r4` and `r1 -> r3 -> r4`.
3. Prefix: `r4` announces `10.4.0.0/24`.
4. Before: `r1` selects `r1 -> r2 -> r4`.
5. Event: link `r2-r4` changes from `up` to `down`.
6. After: `r1` selects `r1 -> r3 -> r4`.
7. Snapshot v2: the route table keeps all candidates, BGP attributes, best-path reason, timestamps, freshness, and collection status.
8. Digital twin point: the system keeps observed network state, computes deterministic path impact, and explains the change from structured evidence.
9. Live point: the same shape can be collected from FRR/containerlab, with partial-success snapshots when a router or data section fails.
10. Scale point: the same path and diff model runs against a deterministic 100-device scenario.
11. GraphRAG point: LLM output explains retrieved evidence; it does not decide reachability.
