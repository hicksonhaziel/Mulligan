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

## Timing a checked in-place rewind

On the [nested counter lab](../evidence/phase-1/README.md), the
[100 dirty rewinds](../evidence/phase-1/logs/gate.log) take a median
**3,846.750 ms** and p99 **4,089.972 ms** through the checked guest read.
See the [computed summary](../evidence/phase-1/data/summary.txt). Each
sample starts after the guest reports its changed checksum. It includes
parking, release, two 256 MiB RAM scans, processor and clock restore,
resume, serial input and a fresh 64 MiB guest checksum. The one-second
sleep checks are outside that interval.

The replacement workload reads a short file. The counter workload reads
64 MiB on every check, in an isolated VMM. Dividing these times would
give a misleading speed comparison. The individual VMM step times in
`steps_us` end before the counter reports back.

## What an empty release costs

The [stock release test](../evidence/phase-1/logs/release.log) alternates
ten calls on an empty 1 GiB region with ten calls after writing one byte
on each of 1,000 evenly spaced pages. It times the release ioctl inside
Ubuntu. No Virtax guest runs in this case. The [nearest-rank medians](../evidence/phase-1/data/summary.txt)
are 34.549 ms and 38.104 ms respectively. Even the empty call takes time.
These two conditions alone cannot separate the cost of walking the range
from all other work in the ioctl.
