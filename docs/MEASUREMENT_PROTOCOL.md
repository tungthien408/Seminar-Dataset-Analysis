# Measurement protocol

Kaggle CPU is the target. Save the runtime CPU model, visible cores, CPU quota where available, RAM, cgroup context, OS, kernel, libc, Python, package versions, build provenance, binary SHA-256, session ID, sampled process/thread counts and relevant runtime overrides. New sessions may differ.

Launch E1 → E2 on odd repetitions and E2 → E1 on even repetitions. Use one engine tree at a time and a fresh process with the same immutable G₀, Q, S and k. Launcher preparation and teardown count toward outer wall time. Checking, ledger/report validation and archive generation lie outside engine measurement. Use the same output mode and limits for the pair. Retain verification timing separately.

Loading covers input intake. Initialization includes E1 Q′ setup and E2 query/orbit metadata setup. Per-update includes search, expansion, global E1 reconciliation, duplicate handling, commit and hashing. IF-4 stream time sums the IF-4 step intervals. Any E1 worker-time sum must be documented as a cumulative metric and qualified against the agreed IF-4 boundary. Outer elapsed time is an independent end-to-end measure. File reporting time is optional and requires a direct measurement. D4 must confirm equivalent timing and output boundaries before an official run. Capture requested and effective modes and fallback reason.
