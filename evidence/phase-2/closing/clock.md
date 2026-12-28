# Which pages can restore leave private?

A writable mapping can cause a private copy even when every byte matches.
[Linux 7.0](https://github.com/torvalds/linux/blob/v7.0/arch/x86/kvm/x86.c#L2450-L2470)
activates the system-time mapping when restoring the MSR. The
[page cache](https://github.com/torvalds/linux/blob/v7.0/virt/kvm/pfncache.c#L155-L170)
requests write access. These runs test the effect of the register writes.
They do not trace individual kernel faults.

All cases run once in the [nested lab](../README.md) with the [stock module](logs/t26-preflight.log).
The base is [ec9ddf2d3](https://github.com/hicksonhaziel/virtax/tree/ec9ddf2d33091091e7a2fd5250215bfc45930406).
Two development builds predate the correction. Their exact binaries are
identified by SHA-256 in the logs. Neither temporary patch is in the fork.

* The strict check requires an empty layer after processor restore. Both
  [fast-wall](logs/trial-wall.log) and an [ordinary two-CPU poweroff](logs/trial-fall.log)
  fail identically. That first refusal cannot establish detection of the wall-clock write.
* The diagnostic build restores processors one at a time on their own
  threads. While parked, it records held runs after devices and after each
  processor, translates region offsets to guest pages, and compares held
  pages with the mark. For the omission case it skips only the writes to
  0x12 and 0x4b564d01. These commands describe the temporary instrumentation.

| Diagnostic command | After devices | After each CPU |
|---|---|---|
| [`bash run.sh fall`](logs/trace-fall.log) | Empty | Both CPUs name page 107278. Only that page is private, bytes equal |
| [`bash run.sh load`](logs/trace-load.log) | Empty | One CPU names page 55054. Only that page is private, bytes equal |
| [`bash run.sh omit-time`](logs/trace-omit.log) | Empty | Empty despite the enabled saved value. The guest answers |

The [corrected build](https://github.com/hicksonhaziel/virtax/tree/47720f28bb55c78fa269acc24a466ae3edfe91f3)
requires an empty layer immediately after release and checks
[identity and contents](../../../docs/state.md#clock-pages) after restore.
The [counter image](../../phase-1/logs/gate.log) has 256 MiB of RAM.
The poweroff case uses the [512 MiB load guest](../logs/root.log).

| Command | Result |
|---|---|
| [`bash run.sh fast-wall`](logs/fast-wall.log) | Fast check refuses wall page 45837, offset 8, while parked |
| [`bash run.sh clock-byte`](logs/clock-byte.log) | Fast check refuses changed byte 0 on allowed page 54030 while parked |
| [`bash run.sh fall`](logs/fall.log) | Both CPUs park before the rewind request. Unmark is refused and all 20 recoveries agree |

Run `python3 scripts/clock.py` here to check the recorded traces. The
[original launcher](../scripts/run.sh) uses the same commands. For the two
fast cases set `root=../phase1/root.ext4` as in the counter cases.
Capture filters replace network addresses and Boxd hostnames before writing logs.
