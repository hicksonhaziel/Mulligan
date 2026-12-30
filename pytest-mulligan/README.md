# pytest-mulligan

Mark a running [virtax](https://github.com/boxd-sh/virtax) machine, run
tests on it and take it back to the marked instant. The Python side of
[Mulligan](https://github.com/hicksonhaziel/Mulligan).

[Client](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/python.md) ·
[pytest plugin](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/pytest.md) ·
[`why`](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/why.md)

## Install

From a checkout of the repository. It is not on PyPI.

```sh
pip install ./pytest-mulligan
```

It needs Linux, Python 3.11 or later and pytest 9.

The optional [MCP server](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/mcp.md)
uses the official Python SDK. Install it with `pip install './pytest-mulligan[mcp]'`.
Run `python examples/agent/try_shop.py --local` for a process control.

## Quick start

On the [installed worker](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/install.md)
as root, with the agent in the current directory, give Mulligan an image
and a trusted test directory.

```sh
mulligan run docker.io/library/python:3.12-slim examples/leaky-suite --prove
```

To control an existing machine from Python instead, use its ID.

```python
from mulligan import Machine

machine = Machine("mch_...")

with machine.mark() as mark:
    ...  # break the guest
    mark.rewind()  # memory, processors, devices and disk are back
```

`Machine.run` gives every job the same marked instant, and `Suite` finds
which of a suite's failures an earlier test caused.

## Failures

| Class | Meaning |
|---|---|
| `MachineLost` | An order failed or went unanswered. Throw the machine away |
| `TrialError` | A trial gave no usable verdict. Never a test failure |

Both are a `MulliganError`, which is a `RuntimeError`.

## Without a machine

`mulligan local examples/leaky-suite --prove` runs the order search with process
forks and copies of the test tree. Run only trusted, single-threaded tests.
Files outside that tree and database connections can still be shared.

`--mulligan-fork` runs each test in a fork of the prepared pytest
process. That undoes changes to process memory, not to files or
databases.

```sh
python -m pytest -p mulligan.plugin --mulligan-fork
```

## License

Apache-2.0
