# What happens between 57 and 29?

The [guest](logs/r1-break-it-guest.cast) and [host](logs/r1-break-it-host.cast)
recordings share a clock. Run `python3 scripts/check.py` here to read the
output without running any of the commands. The deletion belongs inside
a disposable guest.

![Guest counter rises to 57, then resumes at 29 on the same boot.](../../.github/assets/counter.svg)

| Time in the take | Host | Guest |
|---|---|---|
| 16.514 s | Confirms the mark | Counter shows 28 |
| 24.589 s | | After deletion, the shell cannot find `ls` |
| 30.820 s | | Counter shows 57 |
| 31.078 s | Confirms rewind | |
| 31.267 s | | Next count is 29 |
| 34.585–38.115 s | | The root listing and boot ID match the originals |

The host shows the same process ID before and after. The [checker](scripts/check.py)
reads each counter update at its last byte, including those split across
reads. These are output times. Their difference does not measure rewind
latency. The film magnifies parts of both terminals and marks holds and
changes of speed.

The [shop recording](logs/r3-tea-shop.cast) includes the
[three tests](../../examples/leaky-suite/test_shop.py), the command and the
answer. `test_sale` leaves `prices["tea"]` at 2 instead of 3. The receipt test
passes alone and fails after the sale. Undoing that change makes it pass.
Starting clean and replaying just the change brings back the same failure.
Each check agrees five times. The terminal reports the counts together.
[Separate trial logs](../repairs/logs/virtax/trials.jsonl) let you check the
same example one verdict at a time.

## Recordings

On 31 December 2026 a script typed into real terminals and saved their
output as asciinema v2, 100 columns by 28 rows. The files here are uncut.
Both takes used [virtax `b273f3592`](https://github.com/hicksonhaziel/virtax/tree/b273f3592f638126a77d538a1ad0b5312adf512f)
in the [nested lab](../../docs/lab.md). The lab adds one Ubuntu host inside
the boxd VM. See its [host inventory](../causes/host.txt) and the
[guest kernel build](../phase-0/README.md). The lab uses Linux
7.0.0-56-generic and the release guest kernel 6.18.66. These takes did
not record kernel versions or the Mulligan checkout.

- One Alpine guest, one CPU, 1 GiB, no network. A program draws the
  counter every half second. Three rehearsals used the earlier build.
  A flood of errors from `/sys` stopped one script and a misread prompt
  stopped another. The third finished.
- One shop take on `python:3.12-slim`. The tag can change. The two API
  environment variables were set before recording.

## Where the other numbers come from

These are separate experiments. The drawings show their results. Each
linked report gives the setup, revision and commands. Run
[`../replay`](../replay) to check the logs together.

| Result | Record |
|---|---|
| 100 recoveries | [Five kinds of damage, 20 each](../phase-7/fixed/scenes.log) on the [fixed core](../phase-7/README.md#again-on-the-fixed-core) |
| Three proposed repairs | [A script calls the MCP server](../repairs/logs/virtax/result.jsonl) and checks the same order [with and without each edit](../repairs/README.md) |
| The third passes six orders | [All permutations in fresh pytest processes on GitHub](../repairs/logs/github/orders.jsonl), [separate from the VM](../repairs/README.md#every-order-on-github) |
| 2,579 Tortoise ORM tests, 29 red | [Seed 17](../phase-6/logs/suite/plain-17.json), [PostgreSQL, excluding benchmarks](../phase-6/README.md#the-whole-tortoise-orm-suite). 16 failures and 13 errors |
| 14 stop failing | [One retry per red test](../phase-6/logs/client/triage-17-198.log) gives [13 passes and one skip](../phase-6/README.md#plain-once-then-only-the-failures). This alone cannot establish a cause |
| 2,099 earlier tests reduced to two | [55 trials](../phase-6/logs/suite/explain-17-169.log) in [469 s on one fork](../phase-6/README.md#one-failure-from-its-full-history). [Both tests, in that order](../phase-6/logs/suite/alone-qemu.log), reproduce the failure |
