# A patch can turn the receipt green and break the sale

The [shop](../../examples/leaky-suite/test_shop.py) sells tea for 2.
The regular price is 3. After the sale, the receipt still sees 2.
A [client](../../examples/agent/try_shop.py) uses the MCP server to
explain the failure and try three edits. It chooses them from the two
observed prices using a fixed rule. No language model took part.

| Edit to the sale | Sale passes | Receipt passes | Decision |
|---|---:|---:|---|
| Charge 3 instead of discounting | 0/5 | 5/5 | Reject. The sale itself now fails. |
| Leave 4 at the end | 5/5 | 0/5 | Reject. The receipt still fails. |
| Save the price, restore it in `finally` | 5/5 | 5/5 | Accept for this order. |

[Client answers and exact diffs](logs/virtax/result.jsonl) ·
[Server trials](logs/virtax/trials.jsonl) ·
[96 VM returns](logs/virtax/returns.raw) · [Worker audit](logs/virtax/audit.log)

Each edited order has an unedited control from the same mark, five
pairs per edit. All 15 controls fail on the receipt. Each proposal
changes only the compiled body of the already collected sale test.
The last suite call uses the original body and reproduces the failure.
The server acknowledges close. The worker checks all RAM every tenth
return, nine times in this run.

## Replay the recording

![Seven recorded trials from one mark. The sale changes the price. Undo and replay explain the failure. One proposed edit passes the receipt by breaking the sale. Restoring the price in finally passes both.](../../.github/assets/receipt.svg)

Jobs 44 to 47 are the first set of four checks in the
[trial log](logs/virtax/trials.jsonl). All four started from one mark.

![From one mark. Job 44 passes alone, 45 fails after the sale, 46 passes on undo and 47 fails on replay.](../../.github/assets/mark.svg)

The first picture shows seven selected returns. The five balls are the five
matching trials of a scene. They reach the green when the whole order
passes and the pond when it fails. The return number is the fifth trial.
The time runs from the first logged return. The scenes hold for reading.
The price follows the [shop code](../../examples/leaky-suite/test_shop.py),
the observed change and the three actual diffs. The test verdicts come
from the server. Each long bar marks a full RAM check.

To pause and inspect the records offline, run these commands from the
repository root, then open the path printed below in a browser.

```sh
replay=$(mktemp -d)/shop.html
python3 tools/receipt.py --html >"$replay"
echo "$replay"
```

Use the arrows to step through the scenes and P to play or pause.
**Inspect the recorded trial** shows the matching VMM line without
terminal colours, the test verdicts and any proposed patch. The
[renderer](../../tools/receipt.py) checks the recording before drawing.
Run `python3 tools/receipt.py --check` to check the SVG too. With reduced
motion enabled the picture shows the failure as a still.
The letters come from [National Park](https://github.com/benhoepner/National-Park),
under the [SIL Open Font License](../../tools/glyphs.LICENSE).

## Every order on GitHub

[Start your own review](../../docs/mcp.md#run-the-review-on-github) or
[open the run](https://github.com/hicksonhaziel/Mulligan/actions/runs/52863438218/job/163650518284).
The [client](logs/github/result.jsonl) ran the shop against a
[process server](logs/github/trials.jsonl). The cause and all three
patch decisions matched the recording. The job started no VM.
[Another workflow](../try/README.md) rewinds a real one on GitHub's machine.

We also tested whether a patch works after collecting the edited file
from scratch. The [review script](../../tools/review.py) applied each
verified diff in a temporary directory and checked the resulting file
hash. Each order then ran in a separate interpreter with plain pytest.
[All 24 orders](logs/github/orders.jsonl) include the failing test names.

| Source | Whole orders passing | What went wrong |
|---|---:|---|
| Unchanged | 2/6 | Only putting the sale last hid the bug. |
| Charge 3 | 0/6 | The sale always failed. |
| Leave 4 | 2/6 | Putting the sale last still hid the bug. |
| Restore in `finally` | 6/6 | No failure in this shop. |

One manual dispatch of `review` with `pick=restore` at
[13b14bb](https://github.com/hicksonhaziel/Mulligan/tree/13b14bb590cafdf265cb439087703fb484448925)
ran on GitHub's Ubuntu 24.04 image 20261129.29.1 with CPython 3.12.3,
pytest 9.2.0 and MCP 2.4.1. The [job excerpt](logs/github/job.log)
includes the artifact digest. This process run did not collect a kernel
version. The prediction only highlights one row.

## Check the result without a VM

Run from the repository root with Python 3.11 or later.

```sh
python3 evidence/repairs/scripts/check.py
```

The [checker](scripts/check.py) constructs the three diffs from the
source, checks the source hashes, compares eight client answers with
the server, and checks individual verdicts. It also checks the VMM
sequence and the [two directions of the price proof](../causes/README.md).
The [summary](data/summary.txt) counts 2 initial orders, 33 to find the
earlier test, 29 to test the change, 30 for the pairs and 2 to check the
untouched suite again. Reading the explanation and closing cost no trials.

The [process client](logs/process/result.jsonl) and [its server](logs/process/trials.jsonl)
agree on the same outcomes. A separate check [applies each diff to a
fresh tree and runs pytest](../../pytest-mulligan/tests/test_repair.py).
A successful trial covers the measured order. An edit that changes
collection or setup needs a new run.

## Repeat

Mulligan [0a13006](https://github.com/hicksonhaziel/Mulligan/tree/0a13006f2a6a67164448ed889a335ebe92a9eaa1),
[virtax 0.1.25 with rewind](https://github.com/hicksonhaziel/virtax/tree/86aaf6015c126653d98b6a36d05c5e0c23f10d75).
Use the [optional package](../../docs/mcp.md) with pytest 9.2.0 and MCP
2.4.1. On the [Fedora host](../causes/plain/host.txt) the process run
used Python 3.12.13. An early attempt with the package only on the
parent's import path failed to start the server. Install it in the venv.

```sh
out=$(mktemp -d)
.venv/bin/python examples/agent/try_shop.py --local --json \
    --record "$out/trials.jsonl" >"$out/result.jsonl"
python3 evidence/repairs/scripts/check.py "$out" process
```

On a [disposable installed worker](../../docs/install.md), with the
[controller and guest agent](../../docs/pytest.md) built, use the same
checkout as the test suite. The [outer VM](../causes/outer.txt) ran
one [Ubuntu worker](logs/host.txt) under nested KVM with 7 CPUs and
24 GiB. The worker ran one 1 CPU, 1 GiB guest without a network device
from `python:3.12-slim`. The image tag can change. Its kernel was
6.18.66. The [audit driver](../causes/scripts/run.sh) uses the same
agent command as the measurement. The [log collector](../causes/scripts/watch.sh)
has since moved the guest check out of the stop path.

```sh
out=$(mktemp -d)/virtax
bash evidence/causes/scripts/run.sh agent "$out" \
    "$HOME/mulligan/mulligan-agent" "$PWD/.venv/bin/python"
sudo -n cat "$out/private-trials" >"$out/trials.jsonl"
python3 evidence/repairs/scripts/check.py "$out" virtax
```

## Why a fresh interpreter matters

One plain VM processes [six requests](plain/orders.json), each in a new
pytest session. The [answers](plain/answers.jsonl) at
[ca12e84](https://github.com/hicksonhaziel/Mulligan/tree/ca12e8456012ca5d4863855b340173c49b0bc407)
and the [repeat](plain/repeat.jsonl) at
[27d0f8b](https://github.com/hicksonhaziel/Mulligan/tree/27d0f8b4de05bd2915e51d62800860ad57b3a5ce)
agree on which tests fail. Even the three unedited controls have
different failure digests within a boot. They establish which test fails.
The messages can vary. The paired comparison within
a mark requires an exact failure match.

Use the [QEMU payload](../phase-6/README.md#prepared-pytest-session)
on the [same Fedora host](../causes/plain/host.txt), CPython 3.13.14,
Alpine 3.24, guest kernel 6.18.66, one CPU, 1 GiB, no network. Give
[the script](scripts/plain.py) the kernel, the directory with the Alpine
layer named by digest, and a base tree with `lib64`, `opt/python` and
`opt/work/boot.sh` from the payload. Each output line is a guest reply.

```sh
.venv/bin/python evidence/repairs/scripts/plain.py vmlinuz alpine base \
    target/x86_64-unknown-linux-musl/release/mulligan-agent \
    examples/leaky-suite evidence/repairs/plain/orders.json \
    "$(mktemp -d)/answers.jsonl"
```
