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

## Database and eviction

The [second preflight](logs/preflight2.log) uses the same kernel,
binaries and module. Both PostgreSQL guests start from the same template
with one processor and 512 MiB. Each round inserts its own number,
checkpoints, rewinds, then checks the table is empty and runs
`pg_amcheck`. The backing writes and flushes stay at zero after the
mark. Each frozen backing file matches its **own** marked digest and
passes a read-only filesystem check.

| 47 timed returns of 50 | Rewind p50 / p99, ms | Through verification p50 / p99, ms |
|---|---:|---:|
| [Release all](logs/disk-all.log) | 26.264 / 31.406 | 905.843 / 1,006.034 |
| [Retain](logs/disk-hot.log) | 9.910 / 12.726 | 93.931 / 922.976 |

Full proofs run on 1, 25 and 50. The samples of private
pages [taken before the timer](https://github.com/hicksonhaziel/virtax/blob/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b/worker/vmm/tests/support/disk.rs#L294-L321)
share 2,315 pages across all 50 full releases. These pages are held
at sampling time. A later guest write can add more before parking.
Retention changes the meaning of that count. The new policy keeps up
to 2,588 pages here under a 4,096-page cap. Its slowest timed database
check is round 2, before any page qualifies.

[Forced eviction](logs/pressure.log) uses the real VMM copy routine on
a 64 MiB mapping in an empty stock module. The host puts all 1,024
private pages away twice, including 1,008 retained pages. On the first
eviction the verifier reads a retained page before its copy and detects
the old last byte. The next eviction runs without that read. All five
restores match every byte and the exact set of private pages.
The [test](https://github.com/hicksonhaziel/virtax/blob/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b/worker/vmm/src/vm/rewind/hot/pressure.rs)
runs alone. The VMM still refuses a live mark with global put-away
enabled.

## Ten thousand jobs

The [long transcript](logs/soak.log) stays intact despite its size
so that each result can be matched to a single return. In one boot
all 10,000 ordinary jobs and all ten special cases have their expected
outcomes. Full RAM verification runs 111 times. Among 9,899 ordinary
returns without full hashes, rewind takes 3.242 ms at the median and
5.461 ms at p99. After the first two jobs, 272 to 291 private pages
stay hot. No return drops the entire set to retrain it.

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

# Repeat the clock and module preflight in a fresh boot.
bash run.sh disk-all
bash run.sh disk-hot
bash run.sh pressure
bash run.sh notebook hot 10000
```

From the record directory, replay with Python 3.10 or newer.

```bash
python3 scripts/test_check.py
python3 scripts/check.py | diff - data/summary.txt
```

The capture filter masks machine addresses and also matches the dotted
Ubuntu package suffix in the PostgreSQL banner. The kernel build identity
is part of the public guest image. Each guest boots once per case.
The host checks for new kernel diagnostics across the entire case.
