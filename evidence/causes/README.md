# When the price changed

[Three tests](../../examples/leaky-suite/test_shop.py) pass individually.
A sale leaves tea at 2. The receipt expects a total of 3.

The [installed worker](host.txt) took one mark with pytest waiting.
The [report](logs/shop/result.jsonl) names `test_sale` and
`test_shop.prices["tea"]`. Here is what each of the last five cycles
did, each row starting again at that same mark.

| Run | Result |
|---|---|
| Receipt alone | 5 passes |
| Sale, then receipt | 5 failures |
| Sale, restore just that price, then receipt | 5 passes |
| Set just that price to 2, then receipt | 5 failures with the same site and message |

Restoring the price after the sale in the original three-test order
also passed. The [VMM](logs/shop/returns.raw) logged 64 returns,
including six comparisons of all guest RAM. A [second run](logs/control/result.jsonl)
omitted the sale. Both tests passed in one job with
[one full comparison](logs/control/returns.raw).

## Four changes, one failure

The [installed example](../../examples/postgres/test_prices.py) opens
PostgreSQL in the guest before the mark. A second connection sees the
committed price. The same session that changed `enable_seqscan` reads
that setting back.

| [Order](logs/postgres/result.jsonl) | What had to change to reproduce the failure | Detailed trials |
|---|---|---:|
| Row | `public.mulligan_prices[1].value` from 3 to 2 | 29 |
| Setting | `enable_seqscan` from on to off | 29 |
| Joint | Both above, `prices["tea"]` and `price.txt` | 57 |

In the last order, **each of the 15 nonempty subsets repaired the
failure** when undone. Replaying any of the 14 proper subsets passed.
Only the set of four reproduced it. This is why a successful undo on
its own would be misleading. All three cases confirmed both directions
five times and passed their two-test cleanup checks. One mark, three
searches, [208 returns, ten full RAM checks](logs/postgres/returns.raw)
and [no new host warnings](logs/postgres/audit.log).
The example uses [small, registered integer tables](../../docs/changes.md#postgresql).

## The cases that must fail

The [eleven planted orders](../../examples/leftovers) include an unrelated coffee
price change. Replaying the tea price sufficed. Another order required
two flags together. All seven other supported cases, including a class
attribute, a context variable, a relative file and a changed working
directory, passed the repeated controls. See the [exact targets](data/summary.txt)
and [orders](logs/leftovers/result.jsonl).

Two refusals and a rejected repair matter as much as a successful one.

- The observer could not see a change inside a custom object.
- In another order the visible flag fixed the failure when undone.
  Applying the flag alone hit a different assertion. Mulligan declined
  to explain both orders.
- Undoing a discount before the receipt worked. Moving the cleanup to
  the end of the earlier test broke `test_repair_depends`. Mulligan
  kept the explanation and rejected the cleanup.

[622 returns, 31 full checks](logs/leftovers/returns.raw) on one mark.

## A package in the wrong temporary directory

Two [Tortoise ORM tests](https://github.com/tortoise/tortoise-orm/blob/a09273419a66e92aff1a98156e465b13536c4cb1/tests/cli/test_cli.py)
can each make `test_init_creates_migrations_package` fail. They create
different packages with the same name in temporary directories.
Changing the import search path leaves an already imported package in
`sys.modules`.

| [Earlier tests](logs/tortoise/result.jsonl) | Original result | After removing just `sys.modules["cli_app"]` |
|---|---|---|
| `test_migrate_accepts_dotted_target` | Init fails | Both pass |
| `test_makemigrations_writes_file` | Init fails | Both pass |
| Both in reverse order, init, then the other 13 CLI tests | Init fails | All 16 pass |

In every row, replaying **only a module with the earlier package search
path** also brought back that exact failure five times. The observer
does not copy or execute module bodies. In the last order, the cleanup
runs immediately after `test_makemigrations_writes_file`. I expected
the next test to reintroduce the failure. A separate boot in plain QEMU
also passed the file after the same edit. The checker requires all 16
passes.

## A model shared by database tests

[Default observation](logs/tortoise/result.jsonl) found no explanation
for two other orders. Restoring either or both timezone environment
variables left the PostgreSQL failure intact. The SQLite query order
starts with a skip. It cannot establish a passing setup.
[269 returns, 13 full checks](logs/tortoise/returns.raw) cover these
two orders and the three CLI orders above.

Then a [session fixture](scripts/model_slot.py) registered one existing
field, `tests.testmodels.Tournament._meta.default_connection`. We held
a passing setup test constant on every return, including the clean
controls. The [two new orders](logs/given/result.jsonl) give **conditional**
explanations. The second uses a passing asyncpg setup in place of the
skipped SQLite test. It cannot explain the skipped setup.

| Passing setup | Earlier test | Connection label | Victim |
|---|---|---|---|
| `test_explain_option_false` | `test_schema` | `"models"` to `None` | `test_explain_format_text` fails |
| `test_rows_affected_select_asyncpg` | `test_execute_pypika_empty_result` | `"models"` to `"default"` | `test_rows_affected_update` errors in setup |

Restoring just the label after the middle test gave three passes in
each order. Replaying just the changed label after the setup reproduced
the same failure or error, five times each. [120 returns and six full
RAM checks](logs/given/returns.raw). The fixture names the field and
allowed labels. It never changes a value. Mulligan tests the edits in
separate trials. [What a given test means](../../examples/shared-fixture/README.md).

## A good explanation can still leave a repair in doubt

The [seed 17 order](logs/seed/result.jsonl) has all 2,579 collected tests.
Item 285 writes migrations. Item 286 fails to create its own migrations
package. Narrowing the 285 earlier tests found the same predecessor
and the same cached package as the pair. The repeated undo and replay
checks all passed. The [80 returns](logs/seed/returns.raw) include
four full RAM checks.

| Order | Pass | Call failure | Fixture error | Skip | Expected failure |
|---|---:|---:|---:|---:|---:|
| Original | 2,469 | 16 | 13 | 80 | 1 |
| Clear the binding after 285 | 2,470 | 15 | 13 | 80 | 1 |

**Mulligan rejected the cleanup over the full order.** Item 286 passed,
but [a timing test](https://github.com/tortoise/tortoise-orm/blob/a09273419a66e92aff1a98156e465b13536c4cb1/tests/migrations/test_state_performance.py#L51-L65)
at position 24 failed with a different digest. It runs **before** the
edit. The two reports disagree there, so they cannot certify the repair.
The `regressions` field in this recording lists the disagreement. It
does not show that the edit caused it. There is no elapsed time in the
digest. The other 2,577 results agree, including the expected failure.

The [plain QEMU control](plain/host.txt) uses one fresh boot per order,
without virtax. [The pair](plain/pair.json) supplies the exact search
path to undo. Compare the [file](plain/file.json) and
[cleanup](plain/file-cleanup.json), then [all 2,579](plain/17.json) and
[their cleanup](plain/17-cleanup.json). The timing test passed both
times in plain QEMU. The remaining 2,578 outcomes in each boot match
the corresponding worker run. The checker compares them one by one.

## Repeat

From the root of this checkout, run the independent check with Python 3.11+
on any machine. It uses no worker or project imports.

```sh
python3 evidence/causes/scripts/check.py
```

The seven completed recordings contain [1,364 VMM returns and 71 full
RAM comparisons](data/summary.txt).
The [checker](scripts/check.py) reads the public receipts, reconstructs
the order identifiers from the collection, checks the proposed changes
and all smaller subsets tried, compares the failures and accounts for
the requested full RAM checks. The VMM counts all jobs, including order
search. The detailed receipts start with the two-way experiment.
[What the comparison covers](../../docs/changes.md).

Use a dedicated [installed server](../../docs/install.md), with the
agent in `~/mulligan` and a Python environment containing pytest 9.
Set the usual `vx` environment on the worker. For the live result
without the extra logging, run the following. Expect exit 1.

```sh
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove --verify-every 10 --json
```

The [recording script](scripts/run.sh) uses the same command through
`python -m mulligan`. It also checks the inventory, kernel messages,
worker and storage service lifetimes. It puts a [recorder](scripts/watch.sh)
in front of `vx` to read the guest kernel and VMM log before the
last stop. Each command needs a fresh output directory.

```sh
out=$(mktemp -d)
record() {
    bash evidence/causes/scripts/run.sh "$1" "$out/$1" \
      ~/mulligan/mulligan-agent .venv/bin/python "$HOME/orm.tgz"
}
record shop
record control
python3 evidence/causes/scripts/check.py "$out/shop" "$out/control"
```

The PostgreSQL and Tortoise runs need a local copy of the
[offline payload](../phase-6/README.md#prepared-pytest-session)
at `~/orm.tgz`. Use the second form of
[the payload builder](../phase-6/scripts/live/bundle.py) with
[Tortoise ORM](https://github.com/tortoise/tortoise-orm/tree/a09273419a66e92aff1a98156e465b13536c4cb1)
and a PostgreSQL 18.3 installation. [The driver](scripts/cases.py)
starts from Alpine 3.24 and puts the current plugin and pytest ahead
of the old ones on the import path. In the same shell run

```sh
record postgres
record leftovers
record tortoise
record given
record seed
python3 evidence/causes/scripts/check.py "$out"/*
```

The checker expects the recorded outcomes, including the disagreement
in the timing test. A new measurement may differ. Inspect that change
before drawing a conclusion. A different digest for another failure
is enough to block a repair.

To run the plain comparison, use the same [kernel and Alpine
layer](../phase-6/README.md#prepared-pytest-session) on a Linux x86-64
host with QEMU, KVM and the package installed. Give the script the
directory with the layer named by its digest, the uncompressed payload
root (containing `opt/`) and an unused output path. It runs five fresh
boots, with a 4 GiB virtual disk, one CPU, 1 GiB RAM and no network.

```sh
.venv/bin/python evidence/causes/scripts/plain.py vmlinuz alpine orm-base \
  target/x86_64-unknown-linux-musl/release/mulligan-agent plain-out
```

## Conditions and a missed log

Mulligan [7a91528](https://github.com/hicksonhaziel/Mulligan/tree/7a91528cbf9e1079d15f7be7b32beb0db4015193),
[virtax 0.1.25 with rewind](https://github.com/hicksonhaziel/virtax/tree/86aaf6015c126653d98b6a36d05c5e0c23f10d75).
An [eight-CPU Boxd VM](outer.txt) ran QEMU with nested KVM. The
[Ubuntu worker](host.txt) in QEMU had seven CPUs and 24 GiB.
It ran one guest with one CPU, 1 GiB and no network device. The
[shop audit](logs/shop/audit.log) and [control audit](logs/control/audit.log)
include the guest release. All runs used a separate disk and guest.
The image tags can move. The logs keep the VMM's original colour codes.

The first shop run produced the [same conclusion](missed-log/result.jsonl)
and a [clean inventory](missed-log/audit.log). The [collector failed](missed-log/failure.log).
It read the log after stopping the VM. A [requested stop](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/bin/src/vmm.rs#L295-L305)
removes that log. The [offline control](scripts/capture-test.sh)
models the removal. The counts above come only from fresh recorded runs.

The audit reads the guest kernel after pytest finishes, or after a project
reports a collection failure. It requires a successful check. If the
controller loses the run, the [VMM can park the guest](https://github.com/hicksonhaziel/virtax/blob/86aaf6015c126653d98b6a36d05c5e0c23f10d75/worker/vmm/src/orders/run.rs#L199-L222).
The stop path now reads only worker files. It can still stop that guest.
[The regression test](../../pytest-mulligan/tests/test_worker.py)
runs the two demo wrappers against a controller that disconnects and a
guest that would hang on `uname`. It requires the original error, no
kernel receipt, and removal of just the owned machine and disk.

The exact message digest can differ across marks. In particular, pytest
can include an object's memory address. We compare it within a mark.
