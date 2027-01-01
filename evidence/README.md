# Evidence index

Each record links the raw observations to the environment that produced them.
`./replay` in this directory recomputes the results from the raw logs, in a few
seconds and without a virtual machine.
The [film guide](film/README.md) matches the two terminals by timestamp
and links each result to its log.
Run the commands from the record directory. The two rollback rows use the same
[release, guest and nesting](phase-0/README.md). Times include a checked guest read.

| Claim | Conditions | Raw evidence | Reproduce |
|---|---|---|---|
| [102 stock tests pass](phase-0/README.md) | Eight workers, no test hooks | [Test log](phase-0/logs/memory-stock.log) | `python3 scripts/audit.py` |
| Four mappings lose coverage with seven workers | 16,384 pages per mapping | [Failed test](phase-0/logs/memory-hooks.log) | `python3 scripts/stripes.py` |
| The guest resumes after state transfer | Two CPUs, module memory | [Console](phase-0/logs/vmm.log) | `bash scripts/vmm.sh` in the [lab](../docs/lab.md) |
| Immediate stop, median 771.036 ms | 30 replacements | [Rows](phase-0/data/rollback-forced.jsonl) | `python3 scripts/summarize.py < data/rollback-forced.jsonl` |
| Graceful stop, median 10800.170 ms | 30 replacements | [Rows](phase-0/data/rollback-settled.jsonl) | `python3 scripts/summarize.py < data/rollback-settled.jsonl` |
| An early remove fails | First call from running | [Error](phase-0/logs/rollback-live-error.log) | `bash scripts/measure.sh live` in a fresh cluster |

## Why a test failed

[The installed worker](causes/README.md) tests a proposed change in both directions,
by undoing it after earlier tests and by replaying it from a clean mark.
[All the recorded verdicts](causes/data/summary.txt) include refusals
and a rejected repair. Run `python3 scripts/check.py` from `causes/`.

[Three source edits in one session](repairs/README.md) use the optional
MCP server. One hides the problem by breaking a different test.
[Every original and edited order](repairs/logs/virtax/trials.jsonl) is
paired. [GitHub also ran every order](repairs/README.md#every-order-on-github)
in plain pytest. Run `python3 scripts/check.py` from `repairs/`.

## Published pairs and release modules

[32 offline project samples](projects/README.md) include 20 published
iPFlakies pairs. Eleven reproduced and three had a two-way explanation
in the original run. [Every outcome](projects/data/summary.txt) includes
misses and collection failures. Run `python3 scripts/sample.py` from
`projects/` to compare the installed results with plain QEMU.

## GitHub-hosted worker

[The demo on GitHub's own machine](try/README.md), with every run that
passed or stopped. Run `python3 scripts/check.py` in `try/` to recount them.
It is separate from the installed measurements.

## Clean install

[The install page, followed on a new Ubuntu](clean-install/README.md), with what
it left out, a fault with new images that is now fixed, and KVM's flush counters. Run
`python3 scripts/check.py` from `clean-install/`.

## In-place rewind

These cases share the [counter lab](phase-1/README.md). Use the
[VM instructions](../docs/lab.md#run-the-rewind-test) for a new run.
From `phase-1/`, run `python3 scripts/check.py` to verify the existing logs.

| Claim | Conditions | Raw evidence | Reproduce in Ubuntu |
|---|---|---|---|
| 100/100 returns to the marked PID, count, checksum and RAM hash | Single processor, stock module, 64 MiB changed per run | [Guest and VMM](phase-1/logs/gate.log) | `bash run.sh gate the_same` |
| Releasing changes restores the marked bytes | Independent module read, 256 MiB | [Module read](phase-1/logs/memory.log) | `bash run.sh memory the_counter` |
| An invalid release keeps the VM parked | Real ioctl returns EINVAL | [Refusal](phase-1/logs/release-error.log) | `bash run.sh release-error the_same` |
| The saved TSC offset fails on rewind two | Same mark, two mutations | [Clock readback](phase-1/logs/offset.log) | `bash run.sh offset the_same` |
| Median release takes 34.549 or 38.104 ms | 1 GiB with 0 or 1,000 private pages | [20 calls](phase-1/logs/release.log) | `bash run.sh release release_walks` |
| Skipping the forced TLB flush escapes detection | Three rewinds with stock page release | [Missed fault](phase-1/logs/tlb.log) | `bash run.sh tlb the_same` |

## Devices, clocks and guest shutdown

The [load lab](phase-2/README.md) records the inputs, expected failures
and limits. Run `python3 scripts/check.py` from `phase-2/` to verify
the [summary](phase-2/data/summary.txt) without a VM.

| Claim | Conditions | Raw evidence | Reproduce in Ubuntu |
|---|---|---|---|
| 910 of 1,000 returns undo a completed fork and mapping drop | 512 MiB, one CPU, 0 to 300 ms delay | [Wide](phase-2/closing/logs/wide-framed.log) and [method](phase-2/closing/README.md) | `bash run.sh wide` |
| Private clock page checked after processor restore | Two distinct fast-path refusals and 20 two-CPU recoveries | [Clock controls](phase-2/closing/clock.md) | `python3 scripts/clock.py` |
| 1,000 verified returns, 41 full checks | Seed 1374496523, one CPU, Unix and loopback TCP | [Load](phase-2/logs/load.log) | `bash run.sh load` |
| Ten returns with two processors | Same seed, same read-only disk | [Two CPUs](phase-2/logs/two.log) | `bash run.sh two` |
| 20 recoveries per shutdown path | SysRq, forced reboot, triple fault and poweroff | [All four runs](phase-2/README.md) | `bash run.sh CASE` for panic, reboot, triple and power |
| First queue test missed a fault | Delay alone versus a completed read | [Miss](phase-2/logs/trial-held.log) and [refusal](phase-2/logs/held.log) | `bash run.sh held` |
| Counter detects missing flush | No releases, one entry after restore | [KVM probe](phase-2/logs/probe.log) | `bash probe.sh` |
| Partial release leaves processors parked | 8,298 private pages dropped before EINVAL | [Half release](phase-2/logs/half.log) | `bash run.sh half` |
| 21.492 ms VMM median, 3,313.194 ms through read | Five counter rewinds with RAM hashes disabled | [Counter](phase-2/logs/nohash.log) | `bash run.sh nohash` |
| 3.989 ms rewind, 8.842 ms through reply, medians | 114 fast rounds with retained pages in the nested lab | [Comparison](speed/README.md) | `python3 speed/scripts/compare.py` |

## Writable root

The [disk lab](phase-3/README.md) records 227 returns. Run
`python3 scripts/check.py` from `phase-3/` to check the archived output.

| Claim | Conditions | Raw evidence | Reproduce |
|---|---|---|---|
| One million operations match a flat disk | Seed 0x51ed270b, ten faults detected separately | [Model](phase-3/logs/model-t28.log) | [Storage tests](../docs/lab.md#exercise-a-writable-root) |
| 200 committed inserts disappear, deletion, replacement and exhaustion recover | PostgreSQL 16 on one disposable ext4 disk | [Full run](phase-3/logs/disk.log) | `bash run.sh disk` |
| 20 returns restore the running database and dirty file | Live root, unchanged backing digest | [Live](phase-3/logs/disk-unfrozen.log) and [control](phase-3/logs/control.log) | `bash run.sh disk-unfrozen` |
| The original formatter blocked on its own frozen root | Plain QEMU | [Stack](phase-3/logs/plain-hang.log) and [reproduction](phase-3/format.md) | `python3 dry-run.py vmlinuz template.ext4 vm` with the reconstructed guest |

## Guest-requested rewinds

The [notebook lab](phase-4/README.md) gives build instructions and limits.
Run `python3 phase-4/scripts/check.py` from this directory to replay the evidence.

| Claim | Conditions | Raw evidence | Reproduce |
|---|---|---|---|
| The host rejects a torn result, a missing bell and a double bell | One shared file, a fresh child per job | [Process test](phase-4/logs/offline-drained.log) and [guard tests](phase-4/logs/guards.log) | [Offline commands](../docs/notebook.md#run-without-a-vm) |
| Refusing a mark leaves the guest responsive | Ordinary writable disk, PostgreSQL 16 | [Control](phase-4/logs/ordinary-resume.log) | `bash run.sh ordinary` |
| 1,000 results arrive in order, then three failures each precede a pass | One guest, one vCPU, 512 MiB RAM, 17 full RAM checks | [Run](phase-4/logs/notebook.log) and [summary](phase-4/data/summary.txt) | `bash run.sh notebook 1000` |

## Retained pages

See the [paired guest and optimized VMM](phase-5/README.md) for the
machine and commands. Replay from `phase-5/` with `python3 scripts/check.py`.

| Claim | Conditions | Raw evidence | Reproduce in Ubuntu |
|---|---|---|---|
| Median rewind falls from 22.539 to 3.162 ms | Two processors, 989 ordinary timings per policy | [Release](phase-5/logs/baseline.log), [hot](phase-5/logs/hot.log) | `bash run.sh notebook all 1000`, then `bash run.sh notebook hot 1000` |
| 985 runs cross a fork | One processor, 1,000 returns with hot pages | [Progress](phase-5/logs/wide.log) | `bash run.sh wide` |
| Omitting the flush leaves the counter flat | Live KVM processor | [Both cases](phase-5/logs/flush.log) | `bash run.sh flush` |
| 50 PostgreSQL checks per policy | One CPU, 2,315 private pages in common on full release | [Release](phase-5/logs/disk-all.log), [hot](phase-5/logs/disk-hot.log) | `bash run.sh disk-all`, `bash run.sh disk-hot` |
| 1,024 pages put away twice | Isolated mapping, 1,008 retained | [Eviction](phase-5/logs/pressure.log) | `bash run.sh pressure` |
| 10,000 jobs and ten controls in order | Two processors, 111 full checks | [All boundaries](phase-5/logs/soak.log) | `bash run.sh notebook hot 10000` |
| Default policy, 3.123 / 4.925 ms p50 / p99 | 9,899 timed returns of 10,000 jobs on the later build | [Default](phase-5/logs/default.log) | `bash run.sh notebook hot 10000` |
| [Rewind curve](phase-5/data/curve.svg) | Two CPUs, 768 MiB, 0 to 100,000 extra pages | [Full release](phase-5/logs/curve-all.log), [held](phase-5/logs/curve-runs.log), [hot](phase-5/logs/curve-hot.log) | [Cases and revisions](phase-5/README.md#reproduce) |
| Median time through reply 62.100 to 9.639 ms | One CPU, 114 timings per policy | [Full release](phase-5/logs/speed-all.log), [hot](phase-5/logs/speed-hot.log) | `bash run.sh speed-all`, `bash run.sh speed-hot` |
| 109 pairs without full hashes | Full release and held ranges alternate on one mark | [Both orders](phase-5/logs/speed-pair.log) | `bash run.sh speed-pair` |

## Command runner

The [local record](phase-6/README.md) gives the commands for repeating
the [process tests](phase-6/logs/commands.log), [VMM socket tests](phase-6/logs/socket.log),
[plain QEMU checks](phase-6/logs/qemu.log) and
[PostgreSQL suite screen](phase-6/README.md#postgresql-suite-screen).

The [installed trial](phase-6/README.md#installed-trial) checks
[100 exact outputs](phase-6/logs/installed/results.xml), [100 rewinds](phase-6/logs/installed/jobs.raw),
capture after unmark and [empty module inventory](phase-6/logs/installed/inventory.log).
Run `python3 scripts/check_installed.py` from `phase-6/`.

The [replacement attempt](phase-6/README.md#replacement-interruption)
ends at the dirty step of round 23. Run `python3 scripts/compare.py`
from `phase-6/` to check the interruption.

[Runner boundary checks](phase-6/README.md#runner-boundary-checks)
include each of five failing controls and their replays. Run
`python3 evidence/phase-6/scripts/boundaries.py` after the static build
to exercise the three process cases.

The [same-boot repeat](phase-6/README.md#same-boot-comparison)
has 30 checked replacements and 30 checked rewinds. From `phase-6/`
run `python3 scripts/compare.py logs/compare/replacement.log logs/compare/rewind.log`
and `python3 scripts/check_pool.py logs/compare`.

The [restart attempt](phase-6/README.md#worker-restart-with-a-live-mark)
ended with an unreachable SDK call while the mark was held. No
post-restart rewind was attempted.
The [repeat](phase-6/README.md#restart-and-capture) verifies the dirty
file across restart, two returns, a restored point and deletion. A
second guest keeps running after the VMM refuses capture.

The [live pytest loop](phase-6/README.md#live-pytest-loop) matches all
three permutations and catches the deliberately omitted boundary.
Run `python3 scripts/live/replay.py logs/session` from `phase-6/`.

[Two restored guests](phase-6/README.md#what-broke-the-later-test)
ran 272 trials, including three reduced Tortoise orders. For 500
independent items, [one fork finished before eight](phase-6/README.md#one-fork-against-eight).
A [longer attempt](phase-6/README.md#storage-stopped-during-a-rewind)
stopped when storage restarted. Run `python3 scripts/live/check_forks.py logs/forks`
from `phase-6/` to check the completed runs and the interrupted trace.
The later [page and waiting controls](phase-6/README.md#when-do-more-forks-pay)
show where the limit lies, and [four recovery trials](phase-6/README.md#four-recovery-trials)
passed. Run `python3 scripts/live/check_controls.py logs/forks/controls`.

The [whole Tortoise ORM suite](phase-6/README.md#the-whole-tortoise-orm-suite)
changes 19 results in each of two shuffled orders. With a return before
each test both orders agree on all 2,579 verdicts, at a much longer
running time. [A higher limit for hot pages](phase-6/README.md#a-higher-limit-for-hot-pages)
cuts that time to about a quarter with the same verdicts. A thousand
returns above the old limit passed the full comparison. Run
`python3 scripts/live/check_limit.py logs/limit logs/suite/names.json`.

The [final build on a clean install](phase-6/README.md#the-final-build-on-a-clean-install)
repeats the 30 replacements and 30 rewinds and follows the install page
to a first rewind. Run `python3 scripts/compare.py logs/final/replacement.log logs/final/rewind.log`.

[Plain once, then only the failures](phase-6/README.md#plain-once-then-only-the-failures)
sorts the 29 failures of one order through the Python client. Run
`python3 scripts/live/check_client.py logs/client logs/suite`. Both
need `PYTHONPATH=../../pytest-mulligan`.

[Phase 7](phase-7/README.md) plants nine mistakes in our own code and
writes down who notices each. One cannot show in this lab, and
[a test of its own on GitHub's machines catches it](translations/README.md). It also returns to a
mark 21,016 times, and ruins one PostgreSQL guest 100 times in five ways.
Run `python3 scripts/check.py logs` from `phase-7/`.
