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

The [runner](../evidence/phase-0/scripts/rollback.ts) captures a file in
`/tmp` once. Before each replacement it changes the value, syncs it and reads it back.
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

## Installed comparison

On the [same virtax install](../evidence/phase-6/README.md#same-boot-comparison),
with the same image and size, going back to a known state and reading
a file took [649 ms with virtax’s rollback example](../evidence/phase-6/logs/compare/replacement.log)
and [23 ms with a rewind in place](../evidence/phase-6/logs/compare/rewind.log).
The [final build on a clean install](../evidence/phase-6/README.md#the-final-build-on-a-clean-install)
gives 641 and 23 ms.
These are medians of 30 runs each in one boot. **About 28 times faster
for this check.**

This nested lab used one CPU, 1 GiB of RAM, Alpine and one small file
in `/tmp`, which virtax keeps in RAM. No disk contents were compared.
The first three rewinds took 207 to 238 ms. The maximum was 238 ms.
The timing includes the checked SDK read and excludes setup and marking.
Replacement can restore any saved point on another compatible server
and attach network devices. Rewind returns to the current mark on the
same server and requires a guest without a network device.

The [earlier attempt](../evidence/phase-6/README.md#replacement-interruption)
stopped during the write before replacement 23. The 22 completed
rows cannot support a speed comparison. The installed command batch
uses its own notebook for replies. The comparison requires an SDK
read of the saved file on both paths.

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

## Where the time goes

The [100 reports](../evidence/phase-1/logs/gate.log) split each checked
rewind into steps. The [checker](../evidence/phase-1/scripts/check.py)
computes nearest ranks, summing within each run before ranking the last row.

| Step | Median ms | p99 ms |
|---|---:|---:|
| Park | 0.079 | 0.170 |
| Quiesce | 0.814 | 1.605 |
| Validate | 0.088 | 0.183 |
| Release | 18.778 | 25.716 |
| First RAM check and ownership | 205.047 | 221.227 |
| Processor | 0.166 | 0.245 |
| Second RAM check | 163.180 | 178.575 |
| Clocks | 0.034 | 0.067 |
| Resume | 0.627 | 0.994 |
| Sum excluding both RAM checks | 20.643 | 28.553 |

Both RAM checks still run in every sample. Removing their time from the
sum cannot account for their effect on later memory accesses.

The [guest timestamps](../evidence/phase-1/data/summary.txt) show where
to look next. From the marked report to the restored report the median
is 3,450.590 ms for a 64 MiB scan. Four warm checks of those same bytes
take 10.854–12.068 ms after subtracting the measured sleep. The first
write and checksum take 4,229.450 ms and the next 99 take a median
8,071.769 ms. The intervals include command and serial handling. The
first scan also includes the gap from the initial report to the mark.
These estimates cannot isolate the cost of one page fault.

## Cost of the extra VM

The [same static executable](../evidence/phase-2/logs/anon.log) writes
one byte to each of 16,384 new 4 KiB pages of anonymous memory, then
repeats the loop on those pages. It verifies every byte it set. The
[timer](../evidence/phase-2/scripts/first.c) spans a KVM entry through
the guest's next port write. Each host runs the test once in this pair.

| KVM host | First pass, ms | Second pass, ms |
|---|---:|---:|
| Boxd 6.18.0-boxd6 | 595.549 | 0.174 |
| Ubuntu 7.0.0-56-generic inside Boxd | 2,158.138 | 0.280 |

The first pass takes 3.62 times as long inside Ubuntu. An
[earlier pair](../evidence/phase-2/logs/first.log) during other lab work
gives 4.40. Both pairs use the [same hosts](lab.md) and one bare vCPU.
The kernel and nesting depth change together. A first store to anonymous
RAM differs from a scan through module-backed pages after release. Neither
ratio predicts a rewind time on a different host.

## Rewind without the RAM hashes

The [same binary](../evidence/phase-2/logs/checks.log) runs the
[256 MiB counter guest](../evidence/phase-2/README.md) in both cases.
The VMM still checks page ownership, devices and processors. Each sample
starts after a 64 MiB write and ends when the restored guest reports
its checksum. The [checker](../evidence/phase-2/scripts/check.py) takes
the median of each column separately.

| Case | Samples | Sum of VMM steps, ms | Guest scan interval, ms | Host through checksum, ms |
|---|---:|---:|---:|---:|
| [Hashes off](../evidence/phase-2/logs/nohash.log) | 5 | 21.492 | 3,287.413 | 3,313.194 |
| [Both hashes on](../evidence/phase-2/logs/smoke.log) | 3 | 385.823 | 3,131.113 | 3,516.173 |

The guest interval starts at the report just before marking and ends at
the restored report. It includes serial handling. The guest clock goes
back with the mark. The host interval includes the rewind itself. Both
cases retain a multi-second first scan. These small, sequential samples
cannot settle whether hashing warms the pages. Only the hash-on case
also performs two immediate rewinds before dirtying memory.

## Release policy and the first reply

In the [small-write experiment](../evidence/speed/README.md) the median
rewind takes 20.930 ms with a full walk, 5.155 ms releasing held runs
and 3.989 ms keeping frequently written pages in place. Timing through
the guest reply gives 69.456, 61.767 and 8.842 ms. The latter has a
57.852 ms p99 including relearning. Each measurement covers 114 fast
rounds with the same delay seed on the nested lab. That experimental build
defaults to full release.

The [optimized load test](../evidence/phase-5/README.md#time-to-the-next-answer)
measures a 9.639 ms median through the reply with rotating retention.
The [paired control](../evidence/phase-5/logs/speed-pair.log) finds no
consistent post-rewind penalty for held ranges at a single mark.

## Write size and reuse

In the [two-processor experiment](../evidence/phase-5/README.md#scaling-the-write-set),
the guest changes a block of memory before starting a child.
[The logs](../evidence/phase-5/data/summary.txt) show two different costs.
At 10,000 extra pages, restoring retained bytes takes enough work to
raise median rewind from 13.642 ms for held ranges to 20.328 ms for hot
pages. The guest can reuse those mappings.

The kernel reports its uptime at child exit. Relative to each boot's
zero-extra-page median, the median child exit moves 7.356 seconds later
with held ranges and 0.130 seconds later with retention. These are guest
clock differences. They exclude the host's time restoring the VM.
At 100,000 pages the corresponding differences are 75.255 and 67.603
seconds. A mark in this configuration can retain at most 12,288 pages.
Most of the large working set still faults back in.

The cases run separately on a nested host. The hot curve uses a later
boot and the corrected console reader. Each size follows the previous
one in the same guest. This includes learning time and gives few tail
observations. It does not predict the performance of arbitrary test suites.

## Postgres before and after learning

In the [hot disk run](../evidence/phase-5/logs/disk-hot.log), round 1
includes a full proof. The next three rounds take 922.976, 246.571
and 130.929 ms through verification. From round 5 onward, excluding
full proofs, the median is 92.9 ms and the maximum is 117.3 ms. The
first rounds include the cost of learning which pages to keep.

## Parallel pytest jobs

[One fork finished 500 jobs in 28.868 seconds](../evidence/phase-6/logs/forks/one.log)
and [eight took 53.979 seconds](../evidence/phase-6/logs/forks/eight.log).
Each time covers controller start, cold marks, checked items and
unmark. Including restore and launch, the respective times were
30.515 and 61.396 seconds. Both exclude teardown and removal.
The [experiment](../evidence/phase-6/README.md#one-fork-against-eight)
uses one run per arm on a nested seven-vCPU worker and one CPU per
fork. Most jobs are short pytest items. One drops a disposable
database. A [host package upgrade](../evidence/phase-6/logs/forks/stop/system.log)
overlaps the eight-fork arm. This setup shows no parallel speedup.

Later controls [separate waiting from new memory](../evidence/phase-6/README.md#when-do-more-forks-pay).
64 items that wait one second finish in 27.1 seconds on eight forks and
70.5 on one. Eight machines storing to new pages do 1.65 times the work
of one on stock virtax and 1.55 times on marked forks. Page faults on
the nested host set that limit with or without a mark.

## A return before every test of a real suite

One shuffled order of 2,579 Tortoise ORM tests takes
[72 seconds in one process](../evidence/phase-6/README.md#the-whole-tortoise-orm-suite)
and [15 minutes](../evidence/phase-6/README.md#a-higher-limit-for-hot-pages)
with a return before each test on six forks of the nested lab. Before
the VMM kept enough pages in place it took 48 to 55. Most tests recreate their database after the return and
fault their pages back in. This buys verdicts that do not depend on the
order. It does not buy time.
