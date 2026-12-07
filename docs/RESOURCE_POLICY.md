# Resource policy

The proposed common envelope is 24 GiB per entire engine tree. Preflight requires that amount plus a 2 GiB notebook/runner/system reserve in available host and cgroup memory. A lower policy requires an approved shared config. Admission remains blocked when the shared requirement fails. Filesystem free space is checked before execution and archive creation.

The current enforcement estimates simultaneous process-tree RSS every 0.1 s on Linux using process groups and visible descendants. It terminates the group and observed descendants on a sampled breach. Reporting uses the maximum sample and records the sampling interval. Spikes between samples and very short-lived detached descendants may escape observation. Shared resident pages can appear in multiple RSS readings. This is a sampled supervisor and does not implement a kernel-enforced cgroup cap. Preflight records visibility into the cgroup controller. D4 must evaluate real enforcement and the host's OOM behavior.

The policy leaves run timeout, thread limit, logical work, file-size and tuple limits unset. No RLIMIT_AS is applied. Record any limits already present in the released engine and qualify their effects in D4. IF-4 native resource limits and the external sampled RSS supervisor are distinct. A session deadline is recorded as SESSION_INTERRUPTED and excluded from timeout rates.
