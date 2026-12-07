# Benchmark metrics

| Metric family | Definition and units |
|---|---|
| Event count parity | Exact equality of each update's ordered ENTERED/EXITED counts across the two admitted complete runs of a pair |
| Digest parity | Same version and per-update count, sum and XOR digest across that pair. Parity is probabilistic evidence. M0 exact tuple/missing/extra/duplicate qualification belongs to the owner. |
| Result stability | Equality of count sequences and digest sequences across admitted repetitions of one fixed workload, engine and effective mode |
| Time | IF-4 loading, initialization, stream sum and each update latency in ns. Runner fresh-process end-to-end elapsed in ns. Reporting time in ns when endorsed by the owner observation. P50/P95/P99 use linear interpolation at (n−1)p. Also break latency out by insert and delete. |
| Efficiency | Updates/s = completed updates ÷ stream seconds. Paired speedup = E1 ns ÷ E2 ns, separately for stream and end-to-end. Require a completed pair with compatible mode, timing and parity. |
| Memory | Peak sampled simultaneous process-tree RSS in bytes. IF-4 fields for RSS are exported separately and can have engine-specific meanings. |
| Outcomes | Completion and resource failure rates use recorded executions as denominator and display expected and missing slots separately. Timeout rate is available only when a run timeout is configured. Failure and interruption history is retained. |
| Volume | ENTERED + EXITED per run. Optional candidate, DFS, decomposition and orbit details are diagnostic unless owners certify common definitions. |

Per fixed workload, engine, effective mode and numerical metric, report mean, median, sample variance, sample standard deviation, CV%, min, max and IQR. Separate paired speedup by time basis and both effective modes. Sample variance uses n−1. CV% uses 100 × sample SD / mean. Variance and SD are unavailable for n < 2, CV is unavailable when the mean is zero, and unavailable observations remain blank in CSV and null in JSON. Always show actual n and expected n. Preserve legitimate zero values, raw observations and outliers.
