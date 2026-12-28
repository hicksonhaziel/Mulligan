# Timing a replacement

A test can use the guest when its saved contents are readable. Measure to
that point. The [nested machine record](../evidence/phase-0/README.md)
identifies the source revisions, kernels, commands and sample counts.

| Milestone, median ms | [Immediate stop](../evidence/phase-0/data/rollback-forced.jsonl) | [Graceful stop](../evidence/phase-0/data/rollback-settled.jsonl) |
|---|---:|---:|
| Stop completes | 117.939 | 10193.296 |
| Example returns | 143.705 | 10216.321 |
| API reports running | 202.248 | 10283.361 |
| Guest reads saved value | 771.036 | 10800.170 |
| Read after running, per-run difference | 556.124 | 491.907 |

The [runner](../evidence/phase-0/scripts/rollback.ts) captures a synced file
once. Before each replacement it changes the value, syncs it and reads it back.
It starts timing before an explicit stop, waits for that stop, and calls the
unchanged example, including its own stop. Each new machine must have a new ID
and return the saved value. The [live attempt](../evidence/phase-0/logs/rollback-live-error.log)
shows why the explicit wait matters.

The first four rows use cumulative time. The last row includes observation
delay and guest command execution. Compute it by subtracting within each run
before taking the median. The [summary script](../evidence/phase-0/scripts/summarize.py)
uses nearest ranks. With 30 observations p99 is the maximum. The immediate
stop is the tougher comparison. The graceful series includes the
[shutdown grace period](../evidence/phase-0/logs/release-worker.log).

Only compare a rewind to this baseline after an equivalent in-guest check.
The [save timer](../evidence/phase-0/logs/vmm.log) uses a memfd and ends before
resume. Its seven samples per condition describe pause and save only.
