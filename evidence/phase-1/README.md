# Can the same process return to its mark?

The [VMM under test](https://github.com/hicksonhaziel/virtax/commit/2072fe5831fdff80d1d40b5da2e0d74bb1e814ba)
runs on the [unchanged stock module](logs/prepare.log) from
[144ec78e8](../phase-0/logs/ubuntu-setup.log). An [AMD Boxd VM](../phase-0/logs/host-check.log)
with 8 vCPUs, 32 GiB and Linux 6.18.0-boxd6 hosts [Ubuntu](../phase-0/logs/ubuntu-check.log)
with 7 vCPUs, 24 GiB and 7.0.0-56-generic. This adds one virtualization
level. Ubuntu uses TSC and runs one 256 MiB, single-vCPU Virtax guest
with the [0.1.25 kernel](logs/root.log), Linux 6.18.66 and kvm-clock.

The [counter](scripts/counter.c) changes all 64 MiB of its tmpfs file
before each dirty rewind. It then reads all of it back over the same
mapping. Root stays read-only. The test reads the PID, count, sum and
monotonic time from serial. The VMM hashes all RAM immediately after
release and again after processor restore.

| Test | Observations |
|---|---|
| [Clock preflight](logs/prepare.log) | Stock clock test runs without a capability skip |
| [Module read](logs/memory.log) | One changed 256 MiB region returns to its marked digest |
| [Counter](logs/gate.log) | PID 53 returns to count 1 with the marked sum and RAM digest on 100/100 dirty rewinds. Two immediate RAM checks also match |
| [One-second sleeps](data/summary.txt) | After rewinds 1, 2, 3 and 100, sleep takes 1.002–1.007 s in the guest and 1.006–1.011 s on the host |
| [Host kernel](logs/kernel.log) | No new warnings or errors. Nine pre-existing lines before and after each case |
| [Release cost](logs/release.log) | 1 GiB range, ten runs each. Median 34.549 ms empty and 38.104 ms with 1,000 held pages |

## Fault experiments

Each case boots a fresh guest. An expected Rust failure must contain
the right refusal, rewind number and parked state.

| Change | Observation |
|---|---|
| [Skip the first held page](logs/page.log) | Hash matches, writable layer check refuses rewind 1 |
| [Fail the release ioctl](logs/release-error.log) | EINVAL, still parked after trying resume and another rewind |
| [Replay the pause clock](logs/still.log) | TSC exceeds the measured host interval on rewind 1 |
| [Use the saved offset](logs/offset.log) | Rewind 1 succeeds, rewind 2 exceeds that interval |
| [Flip one bit in RAX](logs/register.log) | Register readback refuses rewind 1 |
| [Write the wall-clock MSR](logs/wall.log) | Second RAM digest differs on rewind 1 |
| [Omit the forced translation flush](logs/tlb.log) | **Undetected** in three rewinds |

The last case cannot establish whether translations are stale. Releasing
pages can itself invalidate mappings. The [state inventory](../../docs/state.md)
lists the remaining limits, including live device queues and writable disks.

## Reproduce

Follow [the build and VM commands](../../docs/lab.md#run-the-rewind-test).
Run `python3 scripts/check.py` here offline to recompute the
[summary](data/summary.txt). It checks serial order and derives the expected
sum from the pattern. See [timing boundaries](../../docs/benchmarks.md).

[The library tests](logs/lib-missing-erofs.log) initially lacked fsck.erofs.
[Two carry cases](logs/carry.log) initially failed on a second logger
initialization. These are diagnostics from development builds. With
erofs-utils installed and one logger per process, see the [crate checks](logs/checks.log)
and [three carry tests](logs/carry-current.log). The default crate suite
runs on the outer host with 284 passed and 146 ignored. Carry uses the
upstream Ubuntu 6.8.0-147 guest separately. The release microbenchmark
runs without a guest. Capture filters private network addresses and SSH
hostnames. The failure log includes the lab image's generic account path
and the guest logs include public kernel credits.
