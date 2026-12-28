# What does stock Virtax restore?

The [source](logs/source.log) is `144ec78e8db427b99caec6fc7e6348887ae7c5f0`.
A [Boxd AMD VM](logs/host-check.log) with 8 vCPUs and 32 GiB runs 6.18.0-boxd6.
It hosts [Ubuntu 24.04](logs/ubuntu-check.log) on QEMU/KVM with 7 vCPUs, 24 GiB
and Linux 7.0.0-56-generic. Virtax runs **inside Ubuntu**, one extra level of
virtualization. Memory tests run there without a further guest. The [VMM tests](logs/vmm.log)
boot Ubuntu 6.8.0-147-generic. The [single-node release](logs/install.log)
uses Virtax 0.1.25 (`b04059eb6d59dd6b3a74f2d1f6763a46e4064843`), its
[6.18.66 kernel build](https://github.com/boxd-sh/virtax/blob/v0.1.25/guest/linux/build)
and [Alpine 3.24](logs/release-worker.log). The release kernel version here
comes from the build recipe. The comparison did not record guest uname.

| Observation | Sample | Result |
|---|---|---|
| [Stock module](logs/memory-stock.log) | One suite, eight workers | 102 passed, [21 hook cases excluded](logs/audit.log) |
| [Hook build](logs/memory-hooks.log) | Seven workers | Page 8192 failed. The outer 600 s limit later interrupted locking |
| [Remaining sections](logs/memory-hooks-tail.log) | From locking onward, one overlap | 34 passed. The separate eight-worker diagnostic passed |
| [Pause through encode](logs/vmm.log) | Seven rounds each, memfd | Idle median 1.765 ms, busy 1.409 ms |
| [Module-backed carry](logs/vmm.log) | One transfer | Uptime, file hash, network and a further write passed in a new VM |
| [Live rollback](data/rollback-live.jsonl) | First attempt | [Remove raced stop](logs/rollback-live-error.log) |
| [Immediate stop](data/rollback-forced.jsonl) | 30 verified replacements | Median 771.036 ms, p99 900.797 ms |
| [Graceful stop](data/rollback-settled.jsonl) | 30 verified replacements | Median 10800.170 ms, p99 10972.236 ms |

The [range model](logs/stripes.log) reproduces the seven-worker failure without
a module. The last mapping gets one worker for two halves. All original
assertions remain enabled. The [clock check](logs/kvm-state.log) omits two
assertions on kvm-clock. [Selecting TSC](logs/kvm-tsc.log) exercises both.

## Reproduce

Keep the pinned checkout at `virtax/` in the project root. See the
[lab commands](../../docs/lab.md) and [timing boundaries](../../docs/benchmarks.md).
Run these checks from this directory without a VM.

```sh
python3 scripts/audit.py
python3 scripts/stripes.py
python3 scripts/summarize.py < data/rollback-forced.jsonl
python3 scripts/summarize.py < data/rollback-settled.jsonl
```

[The original transcript](data/rollback-settled.raw) includes the shell's
termination line. The client stayed open after the last stop and was
[terminated separately](logs/settled-cleanup.log). That line alone is absent
from the JSONL. The [immediate-stop variant](scripts/forced.patch) exits
explicitly after client close. The capture filtered host addresses, credentials
and private installer output. Committed logs retain the captured bytes.
