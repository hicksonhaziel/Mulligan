# A receipt that needs four changes

[The guest example](test_prices.py) exercises a price in Python memory,
a file, a committed PostgreSQL row and a session setting. A second
connection reads the committed price. For the joint victim to fail, all
four must change. Undoing **any one** suffices for a pass. Replaying one,
two or three changes should still pass. This is why the search needs to
test both directions.

Use a disposable guest with Python, Psycopg 3 and a local PostgreSQL
server. The example requires the Unix socket in `/opt/db`, a fresh
database selected by `PGDATABASE` and a role allowed to create a table
in `public`. Use the [listening session](../../docs/pytest.md#inside-a-disposable-vm).
The suite creates its table and file before the mark. The registered
connection stays open and idle. With a prepared `suite` on the worker,
run the following.

```python
order = ("test_prices.py::test_joint_change", "test_prices.py::test_joint_read")
answer = suite.explain(order[-1], order, files=("price.txt",))
print(answer.changes, answer.repair)
```

The other pairs use `row` or `setting` in place of `joint`. A
[process control](../../docs/pytest.md#without-a-machine) cannot restore
the server. The [adapter limits](../../docs/changes.md#postgresql) apply.
