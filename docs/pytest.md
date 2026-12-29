# Returning to the pytest session

Install the local plugin in a Linux environment with Python 3.11 or
later and pytest 9. Enable it explicitly for a trusted, single-threaded
suite.

```bash
python -m pip install ./pytest-mulligan
python -m pytest -p mulligan.plugin --mulligan-fork --junitxml=results.xml tests/
```

The [plugin](../pytest-mulligan/mulligan/plugin.py) collects once. It
opens statically requested session fixtures before the loop, then forks
one child per collected item. A normal child tears down its function,
class and module fixtures. The parent owns session teardown and runs
it once. Parametrized session fixtures need more than one starting state
and are refused. Dynamically requested fixtures can start in the child.

The child returns pytest's serialized reports. The parent checks the
item number and every node ID before emitting log hooks. JUnit sees
the normal setup, call and teardown reports. A failure stops dispatch
with `-x`. A missing or misdirected packet stops the run. A child has
60 seconds. The plugin refuses tracing and pytest-cov collection because
process-local coverage cannot be combined here.

A fork only resets process memory. Files, open connections and remote
services can still be shared. With `--mulligan-tree DIR` the child runs
in a private copy of DIR. Absolute paths and symlinks can still point
outside the copy. The [process tests](../pytest-mulligan/tests/test_plugin.py)
use a local SQLite file in this directory and intentionally reuse one
copy to detect a missing return. This harness does not exercise VM state.

## Inside a disposable VM

With `--mulligan-listen /tmp/session.sock` the same plugin opens
the session fixtures, lists the collected nodes in `/tmp/session.ready`
and waits for one [order](../pytest-mulligan/mulligan/session.py).
Mark here. Each job starts a short command that asks this Python process
for one item or an ordered prefix and a victim. Indices start at one.
The process runs pytest's normal protocol, including reporting hooks.
The last item releases its non-session fixtures. Each trial ends with
the captured stdout and one line of JSON verdicts. A long prefix can set
`"last": true` to receive only the victim's verdict. A cut or missing
verdict is a broken trial. With `"bad": true` a whole suite reports how
many tests ran and only the failed ones. The [client](python.md#a-whole-suite-the-short-way)
uses this to return only for those. The caller checks the index, node ID and
outcome, including setup and teardown errors.

A return before every test also repeats whatever setup a test needs
after the mark. Module fixtures run again for each item. In the
[Tortoise ORM suite](../evidence/phase-6/README.md#the-whole-tortoise-orm-suite)
that means creating a database for most tests. Open expensive fixtures
before the mark where the suite allows it, or run the suite plain first
and return only for its failures. Tests that rely on an earlier one fail in every order.

The next return discards the job and brings back the waiting Python
process. After unmark the [launcher](../evidence/phase-6/scripts/live/boot.sh)
sends `stop` there, waits for session teardown and records completion.
The controller owns results across returns. A guest JUnit file cannot
accumulate them. This mode refuses tracing and coverage. With `-x`,
a failure ends the current order. The controller decides whether to
send any more orders. [Process controls](../pytest-mulligan/tests/test_session.py)
exercise this socket without a VM.
