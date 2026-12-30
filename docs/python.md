# Python client

[client.py](../pytest-mulligan/mulligan/client.py) marks, rewinds and
runs jobs on one prepared machine. It starts the two local tools, so it
runs on the machine's own worker with their rights. [The install page](install.md)
builds both and puts them on the `PATH`, `mulligan-host` from this repository and
the [rewind example](https://github.com/hicksonhaziel/virtax/blob/a7f950580/worker/vmm/examples/rewind.rs)
from the virtax fork as `virtax-rewind`. [Select the machine](notebook.md#installed-command-mode)
as `manual` for single marks or as `commands` for jobs.

```python
from mulligan import Machine

machine = Machine("mch_...", control="virtax-rewind")

with machine.mark() as mark:      # manual
    ...                           # change the guest, look at it
    mark.rewind()                 # back to the mark

with machine.run(["/bin/sh", "/job", "{test}"]) as jobs:   # commands
    reply = jobs.request("7")     # one job, from the mark
```

The end of a `with` block unmarks. The machine keeps what it did since
the last rewind, so rewind first to leave it clean. A machine takes one mark or
one run each time it starts. Stop and start it before the next. If an order fails,
goes unanswered or gets a wrong reply, the call raises and the mark
counts as lost. Throw that machine away. The [tests](../pytest-mulligan/tests/test_client.py)
plant each of these faults.

| Error | Meaning |
|---|---|
| `MachineLost` | An order failed, went unanswered or got a wrong reply. Every further call on that mark or run raises too |
| `TrialError` | A trial of a suite gave no usable verdict. Never a test failure |

Both are a `MulliganError`, which is a `RuntimeError`. The package is typed.
The [examples](../examples/python) are small programs for both modes.

## A whole suite, the short way

A return before every test is slow when tests share expensive setup.
[Suite](../pytest-mulligan/mulligan/suite.py) runs the order once
without a return and goes back to the mark only for its failures.

```python
from mulligan import Suite
from mulligan.suite import COMMAND

with machine.run(COMMAND, timeout=1200) as jobs:
    suite = Suite(jobs, names)    # the list in /tmp/session.ready
    found = suite.triage(order)
    for test in found.leaks:      # fail only in the suite, by a leak or timing
        print(test, suite.why(test, order))
    print(found.steady)           # fail both ways
```

As one command, with a copy of the guest's `/tmp/session.ready`:

```bash
python -m mulligan.suite mch_... names.json --order order.json \
  --why 'tests/test_a.py::test_b'
```

On [all 2,579 Tortoise ORM tests](../evidence/phase-6/logs/limit/new/command-17-198.log)
in one shuffled order this took 122 seconds. It split 29 failures into
14 that no longer fail from the mark, one of them normally skipped, and
15 that fail there too.

This needs a [session prepared with the plugin](pytest.md#a-first-session-in-a-guest).
It misses tests that pass only because an earlier one ran. Only a
return before every test finds those. `why` first runs the victim
alone twenty times, so ask about one test at a time.
