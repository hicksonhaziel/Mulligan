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
and tracing-clock choice. The first visit’s kernel warning count stays constant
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

The [second 10,000](logs/default.log) runs on the later build after
[another preflight](logs/preflight3.log). The driver leaves the mark's
default policy in place. This transcript also retains all 10,010
result and boundary pairs for replay. There are 111 full proofs.
The 9,899 other times give 3.123 / 4.925 ms. The retained set ranges
from 261 to 270 after the first two ordinary jobs.

## Time to the next answer

The optimized [one-processor load](../../docs/lab.md#run-under-load)
uses 512 MiB and one boot per policy. Each sees the same 120 requested
delays below 8 ms, seed 1374496523. The 114 ordinary samples include
the initial learning period. Each time ends when the guest answers a
fresh challenge through two sockets and a direct disk read.

| Policy | Rewind p50 / p99, ms | Through reply p50 / p99, ms |
|---|---:|---:|
| [Full release](logs/speed-all.log) | 20.307 / 24.802 | 62.100 / 72.090 |
| [Held ranges](logs/speed-runs.log) | 3.966 / 6.940 | 48.955 / 61.924 |
| [Hot pages](logs/speed-hot.log) | 3.567 / 7.331 | 9.639 / 14.829 |

Do held ranges delay the reply **after** rewind? Across the two
separate boots, the median difference at matching delays is +4.758 ms.
The [paired test](logs/speed-pair.log) alternates policies on one mark.
Each pair has the same requested delay but different nonces. The order
reverses each pair. Of 120 pairs, 109 have no full proof in either
half. Here held ranges are slower in 50 of 109, with a median paired
difference of −0.264 ms. The earlier penalty does not persist in this
control. The data cannot identify the source of the inter-boot
variation. The [host diagnostics](logs/kernel3.log) and clock check
cover this last visit.

## Scaling the write set

![Rewind time at five write sizes](data/curve.svg)

Each case boots once with two processors and 768 MiB. Before the mark
the guest touches a 100,000-page allocation. After each return it reads
and changes one byte per requested page, runs a child, then reports the
result. Zero means no extra writes. The guest still does its usual work.
Each policy learns through the same increasing sequence of sizes.

| Extra 4 KiB pages | Timed / total | [Full release](logs/curve-all.log) | [Held ranges](logs/curve-runs.log) | [Hot pages](logs/curve-hot.log) |
|---:|---:|---:|---:|---:|
| 0 | 19 / 20 | 29.768 / 50.857 | 5.568 / 10.504 | 3.498 / 8.873 |
| 100 | 20 / 20 | 29.845 / 62.909 | 5.850 / 16.911 | 4.204 / 5.756 |
| 1,000 | 20 / 20 | 32.291 / 42.100 | 6.423 / 10.976 | 5.947 / 8.519 |
| 10,000 | 20 / 20 | 34.935 / 69.907 | 13.642 / 31.443 | 20.328 / 36.468 |
| 100,000 | 4 / 5 | 91.397 / 116.393 | 84.459 / 103.559 | 89.272 / 93.224 |

Rewind p50 / p99 in ms. In these small groups p99 is the maximum.
The [summary](data/summary.txt) also gives the release step, all-sample
quantiles including full RAM checks, and each of the five largest
measurements. The full checks on jobs 1 and 85 are excluded above.
Ten additional controls follow the measurements.

The full cases including boot, checks and controls took 597.19, 612.61
and 407.59 seconds respectively. The [benchmark notes](../../docs/benchmarks.md#write-size-and-reuse)
explain why a faster individual rewind can still cost time overall.

## Why the hot curve ran twice

The [first run](logs/curve-hot-before.log) has 95 correct results.
The reader then prints `KERNEL run=95 TOUCHED seq=96 pages=0` after the
final boundary. Sequence 96 is the host's Stop command. It has no result
to trigger another boundary. The last drain reused the previous label.

- [Plain QEMU](logs/stop-control.log) prints the same sequence and page
  count for Stop. Run `python3 -c 'import dry; dry.one(6, b"DRY stopped", 96)'`
  in the plain guest directory with the current [dry.py](scripts/dry.py).
- Feeding just those two lines to the reader reproduces the
  [wrong label](logs/reader-before.log). The [reader change](https://github.com/hicksonhaziel/virtax/commit/5db947c6d)
  advances the label before the next job can start. The [same test](logs/reader-after.log)
  now shows 95 then 96. Run `cargo test --locked -p virtax-vmm --test rewind_lab stop_output_belongs -- --nocapture`.
- The host also logged one [4,767,461 ns timer interrupt](logs/kernel2.log).
  [Linux](https://codebrowser.dev/linux/linux/kernel/time/hrtimer.c.html#1925)
  emits this when repeated timer reprogramming runs late. The cause on
  this host is unknown. The [existing monitor](../phase-2/closing/scripts/host.sh)
  permits that diagnostic. Replay now checks its exact format and count.
  It still [rejects the original transcript](scripts/test_check.py) on
  the extra mislabeled line.

Only the fresh run from zero contributes to the curve. Capture replaces
the local home directory prefix in Rust test output with `~/`.

## Reproduce

The [process loop](logs/offline.log) and [format tests](logs/unit.log)
use Mulligan `2f573ca` on x86-64 Linux 7.3.11, Rust 1.91.1.
Use Mulligan `41fa768` and
[Virtax `e41d7bd03`](https://github.com/hicksonhaziel/virtax/tree/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b)
for the paired guest and [optimized tests](logs/build.log) through the
first hot curve. For the accepted hot curve and default tests, build
[Virtax `a124be43e`](https://github.com/hicksonhaziel/virtax/tree/a124be43ed527ef82bfc73d491628013defcab97)
with the same flags. The [release binary checksums](logs/default-build.log)
match on the build machine and the test host. The
[lab commands](../../docs/lab.md#measure-retained-pages) cover building,
dry runs, placement and the TSC check. Reuse the same binaries across
cases on each revision. The [outer VM](logs/dry.log) runs Linux 6.18.0-boxd6 with 8 vCPUs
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
bash run.sh curve all 85
bash run.sh curve runs 85
bash run.sh curve hot 85  # first build, original transcript above

# Repeat the preflight at the later revision, using the same guest image.
cd ~/phase5-default
bash run.sh curve hot 85
bash run.sh notebook hot 10000
bash run.sh speed-all
bash run.sh speed-runs
bash run.sh speed-hot
bash run.sh speed-pair
```

From the record directory, replay with Python 3.10 or newer.

```bash
python3 scripts/test_check.py
python3 scripts/check.py | diff - data/summary.txt
python3 scripts/plot.py | diff - data/curve.svg
```

The capture filter masks machine addresses and also matches the dotted
Ubuntu package suffix in the PostgreSQL banner. The kernel build identity
is part of the public guest image. Each guest boots once per case.
The host checks for new kernel diagnostics across the entire case.
