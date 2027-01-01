# Try three repairs from one instant

The receipt fails after the sale. Replacing the discount with the normal
price can make the receipt pass. What happens to the sale?

The [example client](../examples/agent/try_shop.py) asks a local MCP
server to explain that failure. It chooses three edits from the measured
prices and checks the complete order for each. It then runs the original
order again and closes the session. The example uses a fixed decision
rule. No account, model API or editor configuration is needed.

[See the recorded trial](../evidence/repairs/README.md). One proposed
edit makes the receipt pass five times. The sale fails all five times.
A `finally` block passes the entire order, then the original failure
reappears when the client asks for the untouched suite.

## Run the review on GitHub

In a fork that you can write to, enable Actions and open **Actions →
review → Run workflow** on the default branch. Pick the edit you expect
to pass. All three run regardless of your choice. A wrong guess still
gets a report.

[The job](../.github/workflows/review.yml) runs the client on Linux
using process forks. It verifies [the VM recording](../evidence/repairs/README.md)
and compares the cause, order, edits and decisions. It then applies each
verified diff to a temporary copy and runs plain pytest in a fresh
interpreter for every possible order of the three tests. The summary
shows how often each edit preserves the sale and the receipt. Download
`shop-review` and open `shop.html` to step through the recorded returns.
The artifact also includes the live answers, diffs and each order's failures.

The workflow needs no server or secrets. It starts no virtual machine.
A separate [`try` workflow](../.github/workflows/try.yml) runs a VM
on GitHub's own machine without the MCP client. The review summary
links to the [Intel and AMD runs](../evidence/try/README.md), including
the ones that stopped.

## Try it on Linux

From the repository root, install the optional extra in a virtual
environment. Use an unprivileged account for the process control.

```sh
python3 -m venv .venv
.venv/bin/pip install './pytest-mulligan[mcp]'
.venv/bin/python examples/agent/try_shop.py --local
```

To run the same review locally, use the virtual environment above with
Git, Bash and Python 3.11 or newer. Give it a new output directory.

```sh
out=$(mktemp -d)
.venv/bin/python tools/review.py "$out/shop-review" --pick replace
echo "$out/shop-review/shop.html"
```

The process control shares the operating system and external state.
For real returns, run on the [installed disposable worker](install.md)
where the local `vx` is configured. The example uses the Python 3.12
slim image and requests a complete RAM comparison every tenth return.

```sh
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/python examples/agent/try_shop.py --agent ~/mulligan/mulligan-agent
```

Add `--json` to stream each answer, or `--record PATH` to keep a private
record with the underlying test verdicts. PATH must be new and outside
the suite. The example explicitly opts in to returning a diff. Its
[tests](../pytest-mulligan/tests/test_mcp.py) use the
[official Python SDK](https://py.sdk.modelcontextprotocol.io/) on both
ends of a real pipe.

## Connect a client

Use [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
over standard input and output. Have your client start one of these
commands in the checkout. Both wait for protocol messages.

```sh
.venv/bin/mulligan-mcp local examples/leaky-suite
.venv/bin/mulligan-mcp run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --verify-every 10
```

The first `run_suite` prepares the session. Allow time for image
preparation and many trials. The worker command needs the same local
rights as [the CLI](pytest.md). Select an order at launch with
`--seed N` or `--order FILE`. Add `--file NAME` to observe a small
relative file, or `--include-patch` to return source context.

| Tool | Example arguments | What to check |
|---|---|---|
| `run_suite` | `{}` | Which tests failed in order, and which also failed alone. This clears prior explanations. |
| `explain_failure` | `{"test":3}` | Earlier tests, result of undo and replay, and a separate cleanup at the test boundary. Only `proved` names an experimentally confirmed change. |
| `list_changes` | `{"test":3}` | Observed changes, proved changes, noise, unreadable values and limits. Reuses the last explanation. |
| `try_patch` | `{"test":3,"mode":"replace","value":3}` | Receipt passes, other changed verdicts and a separate whole-order decision. Also accepts `append` with an integer, or `restore` without one. |
| `finish` | `{}` | Wait for `closed`. Another order needs a new server. |

Use the one-based `test` number returned by `run_suite`. Shortened labels
are for display. Responses carry the backend, a session label, a digest
of the order, cumulative trials, status and a report. The session label
only groups calls. The [trial receipts](changes.md) identify the orders
and outcomes. A list displays at most 32 test labels per category and
32 observed differences. The record retains complete lists.

An unsupported request produces a tool error. A failed trial ends the
session. A refusal, drift or missing measurement can leave a verdict
`unknown`. Treat the output as data and check the
[trust boundary](security.md#mcp-on-standard-input-and-output).

## What counts as a repair

A [source comparison](changes.md#try-an-edit-in-the-same-interpreter)
requires one proved dictionary change and a supported test function.
Each candidate starts with the same prepared state as its unedited
control. Require five matching pairs. The victim must pass and all other
verdicts must stay the same. The result covers this order in this
interpreter. Apply the diff separately to a fresh tree and run pytest
again. The [three independent checks](../pytest-mulligan/tests/test_repair.py)
do that for the shop.
