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
mulligan local examples/leaky-suite --prove
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove
```

Both commands should exit 1. They report the original suite's failure
even if a repair works. `--json` includes the controls, edits and verdicts.
A process fork cannot reset a database or the operating system. See the
[process limits](pytest.md#without-a-machine).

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
   boundary. No source file is patched.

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

## What is visible

Use `--file PATH` for each file to observe. This implies `--prove`.
Changed values travel in the private command channel. Public reports
show numeric and boolean values, names, keys, types and presence. They
omit string and file contents. Treat names and test IDs as private if
they contain sensitive data.

| Place | What is measured | Limits |
|---|---|---|
| Loaded Python modules under the project root | Module variables and attributes declared on plain classes | No descriptors, inherited attributes, properties, custom metaclasses or object graphs |
| Containers | Individual string keys and list indices when possible | Changes of length or key order can require the entire container |
| Context variables referenced there | Current value including an explicit default | Cannot erase a binding back to an unbound variable. Setting the default restores the read value only |
| [Process](../pytest-mulligan/mulligan/ambient.py) | Environment entries, working directory, `sys.path` | One interpreter. Directories must exist and a change of directory must stay in the tree |
| Import cache | A missing entry, a `None` entry or a package binding with its search path | Replay installs an inert package with that path. It does not import the package, execute its initializer or reconstruct module contents |
| [Selected files](../pytest-mulligan/mulligan/files.py) | Contents or absence, up to 32 relative paths, each at most 4 KiB | No directory scan, links, special files or missing parents. Only bytes are compared. Permissions, times, inode identity and open descriptors can differ |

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

## Related work

[PolDet](https://mir.cs.uiuc.edu/~marinov/publications/GyoriETAL15PollutionDetection.pdf)
compares test state. [ODRepair](https://wenxiwang.github.io/papers/ICSE2022.pdf)
identifies polluted Java fields and builds reset sequences. Mulligan
uses pytest item boundaries to test restoration and clean replay, with
a whole guest available for each trial.
