# Can private pages survive a rewind safely?

The [VMM](../../docs/design.md#retaining-frequently-written-pages)
learns which private pages recur, copies the marked bytes back into
them and releases the rest. The kernel module is unchanged.

| Workload | Checks | Rewind p50 / p99, ms |
|---|---|---:|
| [Release everything](logs/baseline.log), two processors | 1,000 jobs + 10 special cases, 21 full proofs | 22.539 / 28.822 |
| [Retain hot pages](logs/hot.log), two processors | Same tasks and proof schedule | 3.162 / 5.898 |
| [Interrupt under load](logs/two.log), two processors | 100/100 matching replies | 2.769 / 4.467 |
| [Recover from power-off](logs/fall.log), two processors | 20/20 parked and answered, full proof each time | — |
| [Interrupt over 0–300 ms](logs/wide.log), one processor | 1,000/1,000 matching replies, 985 with more completed forks than at the mark | 3.001 / 5.224 |

The [summary](data/summary.txt) reports milliseconds, median and
nearest-rank p99. Each notebook timing spans the rewind, including the
host exchange. It excludes the child process. The 989 ordinary samples
exclude the first job, every hundredth job and the ten special cases.
The load cases exclude the first, last and every 25th return. Excluded
rounds hash all RAM twice. Every return checks retained bytes, ownership,
devices and processor state. These are built-in jobs on a nested VM.

The [kernel log](logs/kernel1.log) includes the boot-time module taint
and tracing-clock choice. The kernel warning count stays constant
across the cases. The TSC check runs before testing.

## What the tests catch

The [two-processor agent](../../docs/notebook.md#two-processors) needs
both mappings back and progress on CPU 1 each time. Remapping exercises
page tables. It does not tell us which page tables stayed private.
The [VMM controls](logs/build.log) drive the restore and proof routines on
test memory. They detect a skipped page, its neighbour's bytes, half a
synthetic page table, a late reference, an unreleased eviction, an
unlisted private page, an active device and an excessive hot set.
The active-device test supplies a false quiescence flag. It does not
race a real device.

The [KVM counter](logs/flush.log) measures the processor restore used by
the VMM in isolation. After one guest entry the count rises by one.
With the forced flush omitted it stays flat and the test fails. Guest
answers alone cannot establish that this instruction ran.

## Reproduce

The [process loop](logs/offline.log) and [format tests](logs/unit.log)
use Mulligan `2f573ca` on x86-64 Linux 7.3.11, Rust 1.91.1.
Use Mulligan `41fa768` and
[Virtax `e41d7bd03`](https://github.com/hicksonhaziel/virtax/tree/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b)
for the paired guest and [optimized tests](logs/build.log). The
[lab commands](../../docs/lab.md#measure-retained-pages) cover building,
dry runs, placement and the TSC check. Reuse the same binaries across
cases. The [outer VM](logs/dry.log) runs Linux 6.18.0-boxd6 with 8 vCPUs
and 32 GiB. The [KVM host](logs/preflight.log) is a nested Ubuntu VM
with 7 vCPUs, 24 GiB, Linux 7.0.0-56-generic and the stock module.
The inner guest runs Linux 6.18.66. Notebook jobs use 512 MiB and two
processors unless stated otherwise.

Run in order in Ubuntu. Stop on an unexpected difference.
The second probe in `flush` deliberately fails. Its wrapper requires
exit 101 and replay checks the actual counter and message.

```bash
cd ~/phase5
set -e
bash run.sh notebook all 1000
bash run.sh two
bash run.sh fall
bash run.sh flush
bash run.sh wide
bash run.sh notebook hot 1000
```

From the record directory, replay with Python 3.10 or newer.

```bash
python3 scripts/test_check.py
python3 scripts/check.py | diff - data/summary.txt
```

The capture filter masks machine addresses. The kernel build identity
is part of the public guest image. Each guest boots once per case.
The host checks for new kernel diagnostics across the entire case.
