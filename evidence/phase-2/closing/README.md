# Can rewind undo completed forks and discarded mappings?

The load guest exchanges messages on a Unix socket and loopback TCP,
checks a direct disk read, and exercises a timer. Every sixteenth loop it
drops a mapping and forks. A locked, shared page records completed work
after the parent checks the child and its own copy. The lab reads the
page before release and compares it with the mark. This measures work
undone even when the serial port has no pending message.

[Source 2dbc5cb54](https://github.com/hicksonhaziel/virtax/tree/2dbc5cb547d04d5db928cf9ae48ee569c81d9b80)
uses the [same lab](../README.md). Boxd Linux 6.18.0-boxd6 hosts
[Ubuntu 7.0.0-56-generic with the stock module](logs/t27-preflight.log),
which runs [Linux 6.18.66](logs/root-framed.log) with 512 MiB, one CPU
unless noted, and a read-only disk. The [test build](logs/checks.log)
is unoptimized. The delay is xorshift32 with seed 1374496523 modulo
300,000 µs. The interrupted instruction can vary.

| Case | Observed |
|---|---|
| [Sample](logs/sample-framed.log) | 10 returns, eight after a completed fork and mapping drop |
| [Poweroff](logs/fall-framed.log) | Both CPUs park, unmark is refused and all 20 returns succeed |
| [Panic](logs/panic-framed.log) | 20 deliberate SysRq crashes, 20 resets and successful replies |
| [Wide](logs/wide-framed.log) | 1,000 ordered replies, 41 full RAM checks, 910 returns after a completed fork and mapping drop. No guest diagnostics after the mark or partial records |
| [Regression](logs/regress.log) | Four KVM state tests, both pending-access and partial-start tests, two save cases and three carry cases passed |

Across 959 fast rounds, the [median rewind](data/summary.txt) takes
21.454 ms, including a 17.907 ms median release. The median from the
start of rewind through the next reply is 85.922 ms. That includes
the guest's first accesses, socket exchanges, disk work and the reader.
The write set varies. These nested measurements do not predict
first-level performance.

## Why the earlier run stopped

At [round 453](logs/trial-wide.log#L1825), a partial kernel message precedes
the correct nonce 3325934478 on the same line. The old reader discards
the line. The [ten-round trial](logs/sample.log) and that failed run use
[d1a2d52c3](https://github.com/hicksonhaziel/virtax/tree/d1a2d52c358f8b60615960fb15051d4a26cb3207),
[the original progress patch](scripts/progress.patch) and
[the first image](logs/root-wide.log). Neither contributes to the new run.

The reader now drains queued bytes on each return, records partial lines
as `CUT` and reports other guest lines after the mark as `KERNEL`.
A complete reply needs three decimal numbers. A malformed record and a
wrong nonce fail separately. The lab checks for unexpected guest shutdown
before each load rewind. The [guest patch](scripts/load.patch) starts
messages on a new line and disables info-level console messages in init.
Host warning checks compare the saved ring contents before and after,
print every new line and accept only [four named diagnostics](scripts/host.sh).
Capture filters replace network addresses and Boxd hostnames. The archived
logs retain kernel build identifiers and public upstream credits.

## Reproduce

From this directory, with the fork beside `evidence` at the repository root,
run [`bash scripts/offline.sh`](logs/offline.log). It checks the reader
fixture against the failed line and tests altered transcripts. Use the
[lab instructions](../../../docs/lab.md#run-under-load) to build the test
executables at the revision above. Copy [load.c](../scripts/load.c),
[load.patch](scripts/load.patch), [wide.sh](scripts/wide.sh),
[host.sh](scripts/host.sh), [run.sh](scripts/run.sh) and
[regress.sh](../scripts/regress.sh) to `~/phase2` inside Ubuntu.
Keep the separate regression guest and writable test volume in `~/phase0`.

```bash
cd ~/phase2
bash wide.sh
bash run.sh sample
bash run.sh fall
bash run.sh panic
bash run.sh wide
bash regress.sh
```

From this directory, `python3 scripts/check.py | diff -u data/summary.txt -`
checks the archive offline. The [clock controls](clock.md) have their own
traces and checker.
