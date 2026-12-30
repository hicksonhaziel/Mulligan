# The hosted guest stopped at processor verification

**No successful hosted rewind.** The [manual workflow](../../.github/workflows/try.yml)
builds the worker in release mode, independently tests KVM's clock and
installs virtax 0.1.25. The [third run](https://github.com/hicksonhaziel/Mulligan/actions/runs/52858288559/job/163642732589)
at [292fa2e](https://github.com/hicksonhaziel/Mulligan/tree/292fa2e7dd181d1c3268c44a4e0d496c7eedc7d7)
reached the small control without the sale. The VM monitor refused
the return. There is no pytest verdict. The shop never ran.

[Runner](logs/worker3.log) · [Demo log](logs/hosted-failure3.log) ·
[Verified installation on a different host](../causes/README.md)

The worker had two vCPUs (Intel Xeon Platinum 8370C) on GitHub's
`ubuntu-26.04` runner with kernel 7.0.0-1024-azure. The active clock
was TSC. The clock test ran once on that host with no skip. The
nested guest used `python:3.12-slim`, one CPU, 1 GiB and no network
device. It never supplied an accepted guest kernel record.

At 23:24:47 UTC on 30 December 2026, the controller saw end of stream.
The VMM logged `the local run ended` and `checking processor`. The
[readback](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/vmm/src/vm/rewind.rs#L610-L617)
runs after restoring the processor and before arming clocks. Both
a failed read and an unequal value can fail [that check](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/vmm/src/vm/rewind/prove.rs#L23-L72).
The [outer error](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/vmm/src/orders/run.rs#L95-L102)
and [published labels](../../install/try/diagnose.py) cannot identify
a particular field. The runner discarded private diagnostics. The
earlier two attempts lack enough evidence to attribute their failures
to this check.

The control exited 2. All 18 completed CLI calls match the repaired
offline trace below. Machine, disk and setting inventories stayed
unchanged. The installer put back both original programs and verified
their hashes. This confirms cleanup on the failure path. The
[worker gate](../../install/worker.sh) and processor check still apply.

## Check the record

From the repository root with Python 3.11 or newer, run the command below.
It checks the failed runs against their logs. It runs no VM.

```sh
python3 evidence/try/scripts/check.py
```

The measurements used manual dispatch of `try` at the revisions shown,
without inputs. The [worker script](../../install/try/run.sh) requires
an ephemeral GitHub-hosted runner. Use the [installed worker guide](../../docs/install.md)
for a disposable server of your own. Hosted trials stopped after the
refusal.

## Two earlier attempts

GitHub's manual [clock pilot](https://github.com/hicksonhaziel/Mulligan/actions/runs/52842096184)
on [975b26c](https://github.com/hicksonhaziel/Mulligan/tree/975b26cc4c3e82ca1aaadeabdeedb40f4479fc90)
found TSC and [ran the clock test](logs/pilot-clock.log). It requests
one real KVM test. The workflow rejects a skipped test or `LACKING`.
A clock pass alone says nothing about a whole rewind.

* [First attempt](https://github.com/hicksonhaziel/Mulligan/actions/runs/52843604882),
  [b69334a](https://github.com/hicksonhaziel/Mulligan/tree/b69334adb32cb2f64f6ff4352cd31a3ef2608c27).
  [AMD worker](logs/worker1.log). The shop audit [stopped](logs/hosted-failure1.log).
  Both original programs were restored. The log cannot tell us why it stopped.
* [Second attempt](https://github.com/hicksonhaziel/Mulligan/actions/runs/52848322314),
  [b545c16](https://github.com/hicksonhaziel/Mulligan/tree/b545c1617fb0edfb5adad3048d280e3f5b7241fc).
  [Intel worker](logs/worker2.log). The small control ran first. The
  [machine and disk lists changed](logs/hosted-failure2-excerpt.log).
  Memory inventory also disagreed. The installer refused to replace
  the running worker. GitHub disposed of that runner.

These are excerpts from the demo jobs, including selected host and
clock lines. One temporary runner path is omitted from the second
failure. Both used the same [virtax build](https://github.com/hicksonhaziel/virtax/tree/86aaf6015c126653d98b6a36d05c5e0c23f10d75)
and requested a nested one-CPU guest with 1 GiB. Neither attempt
produced an accepted guest kernel record or verdict.

## Why the second run left a machine and disk

The [old audit](https://github.com/hicksonhaziel/Mulligan/blob/b545c1617fb0edfb5adad3048d280e3f5b7241fc/evidence/causes/scripts/watch.sh)
wrapped `vx machine stop --force`. It tried to run `uname` in the guest
**before** forwarding the stop. The [monitor can park a guest](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/vmm/src/orders/run.rs#L199-L222)
when a controller loses its run. A parked guest cannot answer.
A blocked probe can consume the worker's 120-second stop deadline. Removal of
the still-attached disk then failed and obscured the original error.

The saved trace shows the ownership read, creation of `guest-errors` in
the stop branch, no completed guest command or force stop after that
read, then disk removal with status 4. The audit lasted 144 seconds.
We can account for the cleanup failure. The earlier error that put
the run on this path was lost. Zero captured return lines cannot tell
us how many returns had actually happened.

[The regression](../../pytest-mulligan/tests/test_worker.py) runs both
real wrappers locally on Linux with a stand-in CLI. It injects a
controller disconnect and a guest that blocks on `uname`. Only the force
stop timeout is shortened to one second. The [old trace](logs/red-hosted-steps.txt)
matches all 16 completed actions and exit codes from GitHub. With
[292fa2e](https://github.com/hicksonhaziel/Mulligan/tree/292fa2e7dd181d1c3268c44a4e0d496c7eedc7d7)
the [same test](logs/green-hosted-steps.txt) retains the controller error
and retires just the owned machine and disk. No guest verdict or
successful kernel check is allowed in that test.

```sh
cd pytest-mulligan
uv run --locked --extra mcp python -m pytest -q tests/test_worker.py -k parked
```

The [collector](../causes/scripts/watch.sh) now inspects the guest
after teardown, with bounded reads. The stop path reads local files
only. A missing kernel check still fails the audit. The inventory
checks are unchanged.
