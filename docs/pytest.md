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
