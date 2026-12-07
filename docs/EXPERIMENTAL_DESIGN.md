# Gate D3 — Experimental design

D3 prepares the comparison of E1 (RapidFlow plus original-query decomposition and global reconciliation) and E2 (RapidFlow-APX) on the existing D2 NetFlow NewSP samples. The target is the same D-R-1.0 matching problem on the same G₀, original Q, k and ordered stream. The design gives the advisor a scalability study (EXP01) and independent repeated measurements on fixed workloads (EXP09). The study permits any relative performance outcome.

## Experiments

The default execution plan uses both engines and five alternating repetitions. Controlled experiment streams are exact XS prefixes of 1,000 updates replayed independently from each variant's G₀. Stress streams use native D2 retained order. The table lists workload counts before execution deduplication and the number of new owned workloads.

| ID | Scope and research question | Locked default inputs or evidence dependencies | Logical / owned workloads | Analysis |
|---|---|---|---:|---|
| EXP01 | Core · Does relative performance hold as graph variants grow? | XS/S/M/L/XL, CORE12, k=1, common Ninsertion | 60 / 60 | Initialization, stream and outer time, throughput, paired speedup, peak RSS, completion and stability |
| EXP02 | Core · What is the cost of increasing k? | M, APX35, k=0/1, common Ninsertion | 70 / 58 | Initialization, stream time, throughput, memory, event volume and paired speedup at each k |
| EXP03 | Analysis · Which query features are associated with cost? | Requires EXP02, optionally EXP07 | 0 launches | Vertex/edge count, density, topology, labels, connectivity, symmetry when available and event volume. Report by k and engine with descriptive correlations. |
| EXP04 | Core · How do stream characteristics relate to cost? | M, CORE12, k=1, all six common streams | 72 / 60 | Operation-specific latency, stream time, throughput, memory, speedup, actual operation mix and event volume |
| EXP05 | Analysis · How does processing time accumulate? | Requires EXP01 and EXP04, optionally EXP08 | 0 launches | Sum per-update times through 100/500/1,000 and, where recorded, 5,000/10,000 updates. These are cumulative measurements from the same run. |
| EXP06 | Optional · What happens at higher admissible budgets? | M, EXTENDED, all k below λ(Q), common Ninsertion | 10 / 4 | Compare by Q and k. Conclusions cover the three extended queries. |
| EXP07 | Optional · What is E2's cost in the exact case? | M, EXACT_ONLY25, k=0, common Ninsertion | 25 / 25 | Pair with EXP02's k=0 rows for MAIN60. E1 keeps its own exact-case setup. |
| EXP08 | Optional · Can engines finish longer native streams at scale? | M/L/XL, CORE12, k=1, native Ninsertion and Ndeletion50, 10,000 updates | 72 / 72 | Completion and resource outcomes, timing and prefix analysis. D4 and Lead approval gate execution. |
| EXP09 | Analysis · How stable are the results and timings? | Requires EXP01/02/04, optionally EXP06/07/08 | 0 launches | Performance dispersion, count and digest stability, paired-speedup variation within each fixed workload |

The common streams are Ninsertion and Ndeletion10/20/30/40/50. Analysis depends on coverage of logical slots, including owner results reused by another experiment. See [query suites](QUERY_SUITES.md) and the [machine-readable experiment configuration](../configs/experiments.json).

## Ownership and budgets

Canonical precedence is EXP01, EXP02, EXP04, EXP06, EXP07, EXP08. EXP02 and EXP04 each reuse 12 EXP01 workloads by exact identity. Core union is 178 workloads and 1,780 execution slots. Optional additions are 40 executions for EXP06, 250 for EXP07 and 720 for EXP08. EXP06 reuses six k=0/1 workloads already covered by the core schedule. EXP02 and EXP04 can start immediately on their owned slots. Reused slots stay pending until aggregation finds compatible owner evidence.

Switching `core_suite` to `APX35` gives EXP01/02/04 175/70/210 logical workloads, 385 unique core workloads and 3,850 slots. EXP08 stays CORE12. The Lead decides the core suite after D4. Rematerialize all plans and issue a new kit for a configuration change. Pilot executions have separate evidence and cannot satisfy official slots.

## Interpretation and D4 decisions

The graph samples are nested. Edge count, density, labels, degree and connectivity change alongside vertex count. For example, label-1 edges total 747, 747 and 747 in M/L/XL respectively. Consult `input_manifest.json` and the exported graph context for label and degree distributions. EXP01 cannot identify an isolated causal effect of vertex count. EXP04 also varies updated edges and label mix. Report the actual insertion/deletion distribution and treat EXP03 associations as descriptive. Speedup compares the same k, workload and output obligations. No pilot speedup claim or assumption about E2's advantage is made.

D4 supplies observed resource policy, timeout/thread policy decisions, common timing boundaries, effective DM-B treatment, qualified output mode, workload size and feasible optional experiments. Official selection and authorization remain with the Lead.
