# A missing directory and three shared rows

Two published pairs reproduced in the [original sample](README.md)
without a two-way explanation. We ran each once more with a change
to the observer. The original score stays at three proofs. The later
runs explain one more pair and leave the other open.

| Run | What changed | Result | Returns | Full RAM checks |
|---|---|---|---:|---:|
| [mdutils](logs/followup/mdutils/result.jsonl) | Detect an unlinked working directory | Proved | [64](logs/followup/mdutils/returns.raw) | 21 |
| [ljson](logs/followup/ljson/result.jsonl) | Group paths to the same write | Different failure on replay | [54](logs/followup/ljson/returns.raw) | 18 |
| [Small example](logs/followup/rows/result.jsonl) | Three shared dictionaries | Proved | [74](logs/followup/rows/returns.raw) | 24 |

Check the [results](data/followup.txt) offline with the standard library.

```sh
python3 evidence/projects/scripts/followup.py
```

## mdutils

[`test_append_end`](https://github.com/didix21/mdutils/blob/2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb/tests/test_fileutils/test_fileutils.py)
changes into a temporary directory. On exit Python removes the
directory. The process is still inside it. The next test,
[`test_create_md_file`](https://github.com/didix21/mdutils/blob/2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb/tests/test_mdutils.py),
tries to write a relative path.

The [first run](logs/mdutils/result.jsonl) could see a class attribute.
Undoing that change left the failure intact. The new
[observer](../../pytest-mulligan/mulligan/ambient.py) checks for a
missing path and zero links on the open directory. Returning to the
original directory made the victim pass **5/5**. From clean, entering
a fresh empty directory and removing it while still inside brought
back the same failure **5/5**. The directory's identity and contents
can differ. Restoring the working directory between the two tests
let both pass in their original order.

## ljson

The [first search](logs/ljson/result.jsonl) exhausted its budget.
Three modules could see the same three edits to `lname`. Treating
each path as independently writable asked for changes that could
not be made in isolation. [Grouping the aliases](../../docs/changes.md)
left seven nonempty subsets to try.

Undoing **any** of those seven made `test_contains` pass. Starting clean
and applying one or two edits also passed. Applying all three failed
with a **different fingerprint**. Even though the earlier test was
confirmed, the cause stays unknown. No repair was scored.

## The same shape with a known answer

In [this example](../../examples/shared-rows/test_rows.py), `b` refers to
`a` and `c` is a shallow copy. All three names lead to the same
dictionaries. The first test changes each `x` from 0 to 1.
The second test needs at least one zero.

All seven undos passed. The six partial replays passed, too. Only
the full replay reproduced the failure. Confirmation passed five
times in each direction, then the cleanup passed in the original
order. A separate plain guest ran [18 requests](plain/rows-orders.json)
with fresh collections. The [answers](plain/rows-answers.jsonl) include
the three groups of paths and the digest of every applied edit.

## Repeat

Use the [sample setup](repeat.md) and the same [installed worker](logs/host.txt).
All three runs used the same pinned virtax build, one CPU, 1 GiB and no
guest network. Each had a separate machine, disk and mark. The
[mdutils](logs/followup/mdutils/audit.log), [ljson](logs/followup/ljson/audit.log)
and [example](logs/followup/rows/audit.log) audits record kernel 6.18.66
and unchanged inventories. Every third return checked all RAM.

- [mdutils controller](https://github.com/hicksonhaziel/Mulligan/tree/e23f0231df1c8af008ec2483f2c67d27d8d244bd)
  and [manifest](logs/d2.manifest).
- [ljson controller](https://github.com/hicksonhaziel/Mulligan/tree/27d0f8b4de05bd2915e51d62800860ad57b3a5ce)
  and [manifest](logs/d3.manifest). The [example manifest](logs/rows.manifest)
  has the same Python client hashes and the hash of the test file.

For the two projects, run the [installed command](repeat.md#installed-worker)
with `project=mdutils` and `project=ljson`. The example uses
`python:3.12-slim` instead of the Alpine project image. From the
current checkout on the worker, use the same `agent` and a fresh output
directory. Exit 1 from Mulligan is the expected test failure.

```sh
out=$(mktemp -d)
bash evidence/causes/scripts/run.sh rows "$out/rows" "$agent" .venv/bin/python
```

For the [plain QEMU control](../causes/plain/host.txt) use the
[Alpine files](repeat.md#plain-guest) with the current Python client.
This boots once without a mark or network and runs each request in a
fresh interpreter. The output file must be new.

```sh
PYTHONPATH=pytest-mulligan python3 evidence/repairs/scripts/plain.py \
    "$kernel" "$alpine" "$work/base" "$agent" examples/shared-rows \
    evidence/projects/plain/rows-orders.json "$work/rows-control.jsonl"
cmp "$work/rows-control.jsonl" evidence/projects/plain/rows-answers.jsonl
```
