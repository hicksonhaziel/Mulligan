# What can be put back

A difference can suggest an experiment. It cannot, on its own, explain
a failure. The [observer](../pytest-mulligan/mulligan/observe.py) records
values, changes selected ones **inside a disposable trial**, then reads
back the full set of visible differences. A change through an alias
can affect more than the requested value. An extra or missing effect
invalidates the experiment.

## Try it

From a checkout with the [package installed](pytest.md), use a process
control, or run on the single [installed worker](install.md).

```sh
.venv/bin/mulligan local examples/leaky-suite --prove
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove
```

Both commands should exit 1. They report the original suite's failure
even if a repair works. `--json` includes the controls, edits and verdicts.
A process fork cannot reset a database or the operating system. See the
[process limits](pytest.md#without-a-machine).

See the [installed trials](../evidence/causes/README.md) for the price,
a four-change PostgreSQL case, real Tortoise failures and refusals.
Run `python3 evidence/causes/scripts/check.py` from the project root
to check the saved results without a machine.

## When a change earns an explanation

1. [Narrow the order](why.md). Run the original order and the shortened
   one without observing state. Require the same pytest phase, failure
   location and message. The [guest](../pytest-mulligan/mulligan/probe.py)
   returns their digest. A failure at another assertion is a different
   outcome. A skip or expected failure cannot establish a pass.
2. Measure twice with no test before the victim, then twice with the
   shortened prefix. Observe before the order and just before the victim,
   without changing pytest's next item. Drop differences seen with no
   prefix and differences that did not repeat.
3. [Try subsets](../pytest-mulligan/mulligan/proof.py) in increasing size.
   Restore just those values after the prefix. Require a pass. From a
   clean start, apply just those changes and require the original failure.
   Stop at one set that works in both directions, or after 128 subsets.
   This can find joint causes. Unreadable values and refused edits limit
   the search. A result only covers the tested order and observations.
4. Repeat four trials five times each, starting clean every time. Require
   a pass alone, the same failure after the prefix, a pass after undo
   and the same failure after replay. **One disagreement withholds the
   explanation.** A broken trial is an error.
5. Test a suggested repair separately. Restore the values immediately
   after the last named predecessor in the **original order**. Check the
   victim passes and every other test keeps its verdict. If a different
   test needed the change, report it. This tests a cleanup at a pytest
   boundary. No source file is patched. A changed verdict before the
   cleanup, including the preceding test itself, makes the repair
   **unknown**. See the [timing test in the full Tortoise order](../evidence/causes/README.md#a-good-explanation-can-still-leave-a-repair-in-doubt).
   The original build rejected that cleanup. The current comparison
   lists the [earlier disagreement](../pytest-mulligan/tests/test_proof.py)
   separately, so it cannot be mistaken for a regression.

For Python callers, `suite.explain(victim, order, files=("note.txt",))`
returns the same report. The [receipts](../pytest-mulligan/mulligan/trials.py)
identify each order by the digest of its collected indices and node IDs.
In the result list, `p` means pass, `s` skip, `f` a call failure, `e` a
fixture error and `u` an outcome that cannot be compared reliably.
An expected call failure with passing setup and teardown gets `x`.
Only the repair check can compare it, and it must keep both its failure
and its expected-failure reason. An unexpected pass gets `u`.
A failure's digest follows its letter. It can change with a path, an
address or a message. The conservative answer in that case is unknown.

The [known orders](../examples/leftovers) include an unrelated price, a
pair of changes needed together, a different assertion after replay,
an opaque object and a repair that breaks another test.
[Tests](../pytest-mulligan/tests/test_proof.py) check those answers,
including the case where only the last replay disagrees.

## One write through several names

A shallow copy of a table can share its row dictionaries with the
original. Three imports of one table can make three changes look like
nine. The [guest](../pytest-mulligan/mulligan/observe.py) groups only
writes to the same live container and key, or the same mutable value
edited in place. The old and new values must agree. Equal values in
different containers stay separate. Only the positions in each group
leave the guest. Object addresses never enter the report.

The search counts a group as one write. It requires the same sharing
on both observations, checks it again before edits in **both**
directions, and reads back all visible names after every edit. A
missing alias or an extra effect invalidates the trial. The full list
of changes stays in the report. The [controls](../pytest-mulligan/tests/test_aliases.py)
cover three shared rows, equal values that are independent, a broken
alias and incomplete requests. [On the installed worker](../evidence/projects/followup.md),
the small example needed all three changes. A published pair with the
same sharing pattern produced a different failure on replay.

## What is visible

Use `--file PATH` for each file to observe. This implies `--prove`.
Changed values travel in the private command channel. Public reports
show numeric and boolean values, names, keys, types and presence. They
omit file contents and strings except for explicitly allowed slot labels
and on/off database settings. Treat names and test IDs as private if
they contain sensitive data.

| Place | What is measured | Limits |
|---|---|---|
| Loaded Python modules under the project root | Module variables and attributes declared on plain classes | No descriptors, inherited attributes, properties, custom metaclasses or object graphs |
| Containers | Individual string keys and list indices when possible | Changes of length or key order can require the entire container |
| Context variables referenced there | Current value including an explicit default | Cannot erase a binding back to an unbound variable. Setting the default restores the read value only |
| [Process](../pytest-mulligan/mulligan/ambient.py) | Environment entries, working directory, `sys.path` | One interpreter. A target path must exist inside the tree. A removed working directory has a separate representation. |
| Import cache | A missing entry, a `None` entry or a package binding with its search path | Replay installs an inert package with that path. It does not import the package, execute its initializer or reconstruct module contents |
| [Selected files](../pytest-mulligan/mulligan/files.py) | Contents or absence, up to 32 relative paths, each at most 4 KiB | No directory scan, links, special files or missing parents. Only bytes are compared. Permissions, times, inode identity and open descriptors can differ |

On Linux, a process can stay inside a temporary directory after the
test has removed it. Call that state `unlinked` only when `getcwd()`
reports a missing path **and** the open directory has zero links.
A permission error or a missing path alone is inconclusive. Undo changes
back to the original directory. Replay enters a new, empty temporary
directory inside the test tree and removes that directory while still
inside it. This tests the same condition. Inode identity, past contents
and parent directory timestamps can differ. The [controls](../pytest-mulligan/tests/test_directory.py)
include a different inode and an ambiguous lookup. See the
[mdutils trial](../evidence/projects/followup.md#mdutils) for a real pair.

The [value format](../pytest-mulligan/mulligan/value.py) admits exact
built-in booleans, numbers, strings, bytes, lists, tuples, sets,
string-keyed dictionaries and `None`. Absence has a distinct encoding.
Depth, element count and size are bounded. Type matters even when
Python equality would say that `True`, `1` and `1.0` are the same.

Inspection reads ordinary namespace dictionaries. It does not invoke
project-defined equality, rendering, copying, iteration or attribute
hooks to discover values. Unreadable values are recorded separately from
missing ones. Some private names are excluded. Treat the tree and the
environment as sensitive. Use only [trusted code](security.md) with a
single thread and ordinary Python runtime objects. A test that replaces
the interpreter's own functions can invalidate any observation.

The [controls](../pytest-mulligan/tests/test_observe.py) exercise changes
in both directions, opaque objects with inspection hooks, an aliased
list, a value that moved during an edit, and files that must stay closed.

## When the fixture must already be open

A module fixture may assign a value once. An intervening test clears it.
When both the mark and the failure show an empty field, try
[a fixed setup](../examples/shared-fixture).

```python
answer = suite.explain_after((opened,), victim, (reset, victim))
```

Every trial still starts from the mark. Every order now begins with
`opened`, even the controls with no intervening test. Each setup test
must pass. Measure just after setup and again before the victim.
Search only the suffix. Try cleanup on the entire supplied order,
including setup. The [receipts](../pytest-mulligan/mulligan/trials.py)
include those setup verdicts and the answer lists them in `given`.
The result is conditional on this setup. It makes no claim about the
same change applied immediately at the mark.

A session fixture can opt in one field of a specific object with
[Python slots](../pytest-mulligan/mulligan/slots.py).

```python
from mulligan.slots import watch

with watch(options, "connection", owner="options", labels=["models"]):
    yield
```

The fixture supplies the object before the mark, keeping it alive.
The owner is a display name. The observer only reads and writes the
directly declared native slot. It never resolves an attribute path
from a request. A slot may hold `None`, a boolean, an integer, or one of
the explicitly listed **public string labels**. Unbound fields, properties,
a changed descriptor and unexpected values stop the observation.
Use a distinct public owner for each of at most 16 fields. Keep the
object itself the same for the duration of the suite.

## PostgreSQL

The [example](../examples/postgres) registers a Psycopg 3 connection from
a guest session fixture. Supply a **disposable local test database**.
There is no connection string in the trial request.

```python
from mulligan.postgres import watch

with watch(conn, tables=["mulligan_prices"], settings=["enable_seqscan"]):
    yield conn
```

The [adapter](../pytest-mulligan/mulligan/postgres.py) uses
[Psycopg's libpq interface](https://www.psycopg.org/psycopg3/docs/api/pq.html)
to read byte results without calling project row factories, cursors or
type loaders. It requires one ordinary idle autocommit connection over
a Unix socket. Register it before the mark. A process fork cannot share it.

- Select up to eight ordinary tables in `public`, each with
  `id int PRIMARY KEY, value int NOT NULL` and at most 64 rows. Names
  must be simple lower-case identifiers. A row can be inserted, removed
  or changed. A write checks the table identity and the old value.
- The [catalog checks](https://www.postgresql.org/docs/18/catalog-pg-class.html)
  exclude views, custom types, triggers, rules, policies, inheritance,
  generated columns, extra indexes and check constraints. Use the stock
  search path, no concurrent writers or schema changes and no extensions
  that run code on a read.
- Select `work_mem`, `enable_hashjoin`, `enable_seqscan` or `TimeZone`.
  The setting is for this session. It uses
  [current_setting and set_config](https://www.postgresql.org/docs/18/functions-admin.html).
  Other connections can see committed rows and have their own settings.
- Inspection runs SELECT statements. Those reads can change statistics,
  caches and query history. The comparison covers selected row values and
  settings. Restoring a value commits a new write. The VM return resets
  the database between trials.

## Try an edit in the same interpreter

The earlier cleanup changes the value at a test boundary. Here the test
itself runs with a different body. This can expose a tempting mistake.
Changing the sale price back to 3 in the calculation helps the receipt.
The sale has its own assertion about the discount.

```python
from pathlib import Path
from mulligan.local import local
from mulligan.repair import compare

root = Path("examples/leaky-suite")
with local(root) as (suite, order):
    victim = "test_shop.py::test_receipt"
    proof = suite.explain(victim, order)
    for mode, value in [("replace", 3), ("append", 4), ("restore", None)]:
        result = compare(suite, root, order, victim, proof, mode, value)
        print(mode, result.verdict, result.fixed, result.regressions)
        if result.verdict == "passed":
            print(result.diff)
```

[Compare](../pytest-mulligan/mulligan/repair.py) requires one proved
integer change to a dictionary key, one earlier test and the original
order. The [edit](../pytest-mulligan/mulligan/edit.py) can replace the
assignment with a literal, append an assignment, or save the old value
and restore it in `finally`. It accepts a simple parameterless function
in a top-level `test_*.py` file of at most 4 KiB. An unsupported proposal
raises `mulligan.value.Unavailable`.

Every pair starts two fresh trials from the prepared session. Each
[trial](../pytest-mulligan/mulligan/recheck.py) checks the collection,
file digests and the original function's code. It compiles the source
with pytest's assertion rewriting when present. Only the edited trial
swaps in the new function body. Five matching controls must reproduce
the whole original result. Five matching edited orders must pass the
victim and preserve every other verdict. A different failure message
can change a verdict. A refusal or drift makes the comparison unknown.

No source file changes. Imports, fixtures, test identities and line
numbers in other functions stay as prepared. A test that reads its
own source can still see the old version. Review the diff and run
ordinary pytest on the patched tree before accepting it. The
[independent check](../pytest-mulligan/tests/test_repair.py)
does this in a fresh directory for each proposal above.

## Related work

[PolDet](https://mir.cs.uiuc.edu/~marinov/publications/GyoriETAL15PollutionDetection.pdf)
compares test state. [ODRepair](https://wenxiwang.github.io/papers/ICSE2022.pdf)
identifies polluted Java fields and builds reset sequences. Mulligan
uses pytest item boundaries to test restoration and clean replay, with
a whole guest available for each trial.
