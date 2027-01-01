# Returning to the pytest session

## Run and explain a suite

On the [installed single worker](install.md), from the source tree with
the [Python package](python.md) installed, run this one command.

```bash
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent
```

The [controller](../pytest-mulligan/mulligan/worker.py) creates a disk and a
one-CPU guest with 1 GiB of memory. It copies in the agent, pytest, the
plugin and the test tree. It boots again with rewinds enabled, collects
once and runs in collection order. It runs each failure again from the
mark and asks [why](why.md) about each one that stops failing. It checks
session teardown and retires its resources before printing a verdict.

Use a trusted directory and an image with Python 3.11+, sh, tar, sync
and your project's dependencies. The image must let the supplied command
run as root. No network is attached. Use a small, clean tree of regular
files without symlinks. [What gets copied](security.md#sending-a-suite).

- `--prove` [tests a state change in both directions](changes.md) and
  tries cleanup over the original order. `--file PATH` adds a relative
  file to the comparison. Repeat it for more files.
- `--verify-every N` asks virtax to [compare all guest RAM](state.md)
  on every Nth return. It costs extra time and memory. This tests the VM
  return independently of the pytest explanation. Use `1` for every job.
- `--json` prints one report, including the number of jobs answered
  across the order, controls and search. A run with fewer than N jobs
  never reaches the comparison. Exit 0 means no failures in order, 1 means
  at least one failure, 2 means a usage or infrastructure error and 130
  means interrupted.
- `--order FILE` selects an ordered subset, a JSON array of distinct
  collected pytest node IDs. Try `["test_shop.py::test_price","test_shop.py::test_receipt"]`
  to leave out the sale.
- `--seed 17` shuffles the entire collection. Use the same seed and the
  same collection to repeat that order. Choose either a seed or an order
  file. [Long orders](python.md#a-whole-suite-the-short-way) can travel
  as slices of the collection or of the shuffle.
- `--why NODE` asks about just that test. `--timeout` is seconds per trial.
  `--agent` defaults to `MULLIGAN_AGENT` or `./mulligan-agent`.

[Process tests](../pytest-mulligan/tests/test_worker.py) stand in for
`vx` and the host controller. They exercise creation, a lost answer,
two kinds of interruption, cleanup and refusal on a changed identity.

## Without a machine

Run this from the repository root after installing the package. The
receipt is supposed to fail. That gives exit 1.

```sh
.venv/bin/mulligan local examples/leaky-suite
```

The [process control](../pytest-mulligan/mulligan/local.py) accepts the
same directory, order and explanation options. It runs **trusted code on
your computer**, without root. It collects once in a temporary copy, with
automatic plugin loading disabled. Each order runs in a fork with its
own copy of the prepared tree. It keeps the original paths inside this
temporary directory, so both relative paths and files next to a test
refer to the new copy. Teardown runs once in the parent.

Use small trees and single-threaded Linux sessions. Symlinks can lead
outside the copy. Open files, other directories, subprocesses and database
connections can still be shared. A pass here says nothing about a rewind.
The [process tests](../pytest-mulligan/tests/test_local.py) exercise file
and memory isolation, timeouts, missing results and failed teardown.

### Run each test in its own process

Install the local plugin in a Linux environment with Python 3.11 or
later and pytest 9. Enable it explicitly for a trusted, single-threaded
suite.

```bash
python -m pip install ./pytest-mulligan
python -m pytest -p mulligan.plugin --mulligan-fork --junitxml=results.xml tests/
```

The [plugin](../pytest-mulligan/mulligan/plugin.py) collects once. It
opens statically requested session fixtures in session scope before the
loop, then forks one child per collected item. Pytest owns their cache
and finalizers. A normal child tears down its function,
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

### A first session in a guest

Here are the individual steps for readers building their own launcher.

This runs [the leaky suite](../examples/leaky-suite) on a
[server with Mulligan](install.md). The guest has no network, so pytest and
the plugin are copied in. Collect them with the Python version of the guest,
here 3.12, which is also Ubuntu 24.04's.

```bash
cd ~/mulligan-src
.venv/bin/python -m pip install --target ~/guest/site ./pytest-mulligan
mkdir -p ~/guest/suite && cp examples/leaky-suite/test_shop.py ~/guest/suite/
tar c -C ~/guest site suite > ~/guest.tar
```

Save this as `~/start.sh`. It opens the session, waits until the tests are
collected and hands over to the agent. The mark follows.

```sh
#!/bin/sh
export PYTHONPATH=/opt/site PYTHONDONTWRITEBYTECODE=1
cd /opt/suite
python3 -m pytest -p mulligan.plugin -p no:cacheprovider -q \
    --mulligan-listen /tmp/session.sock >/tmp/pytest.log 2>&1 &
until [ -s /tmp/session.ready ]; do
    kill -0 $! || { cat /tmp/pytest.log; exit 1; }
    sleep 0.1
done
sync
exec /mulligan-agent serve
```

Make the machine. It sleeps until `/start.sh` is there.

```bash
vx disk from-image docker.io/library/python:3.12-slim --name leaky-boot
vx disk wait DISK
vx machine create DISK --name leaky --cpus 1 --memory 1G -- \
  sh -c '[ -x /start.sh ] || exec sleep 3600; exec /start.sh'
vx machine wait MACHINE running
vx machine fs write MACHINE /mulligan-agent --mode 755 --input ~/mulligan/mulligan-agent
vx machine fs write MACHINE /tmp/guest.tar --input ~/guest.tar
vx machine exec MACHINE -- tar x --no-same-owner -C /opt -f /tmp/guest.tar
vx machine fs write MACHINE /start.sh --mode 755 --input ~/start.sh
vx machine exec MACHINE -- sync
vx machine stop MACHINE
vx machine wait MACHINE stopped
```

Select it, start it and copy out the list of tests. Go on within
three minutes, or the agent gives up.

```bash
echo commands | sudo tee /run/virtax/rewind/MACHINE
vx machine start MACHINE
vx machine wait MACHINE running
until vx machine fs read MACHINE /tmp/session.ready > names.json; do sleep 1; done
sudo .venv/bin/python -m mulligan.suite MACHINE names.json \
  --why test_shop.py::test_receipt
```

```text
no failure from the mark: test_shop.py::test_receipt
3 tests, 1 failed, 1 not from the mark, 2.1 s
test_shop.py::test_receipt: reproduced
  after test_shop.py::test_sale
```

### What a return repeats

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
