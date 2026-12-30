# A connection that goes missing in the middle

[These tests](test_connections.py) use a module fixture. The fixture
chooses a connection on the first request. It does not choose again when
a later test resets that field. At collection and just before the
failure, the field is `None`. Comparing only those instants misses the
change.

Run this at the repository root after installing the
[Python package](../../docs/python.md). The process control works here
because the example only needs the Python object.

```python
from pathlib import Path
from mulligan.local import local

with local(Path("examples/shared-fixture")) as (suite, names):
    opened, reset, reuse, skipped = names
    print(suite.explain(reuse, (opened, reset, reuse)).verdict)
    result = suite.explain_after((opened,), reuse, (reset, reuse))
    print(result.given, result.before, result.changes, result.repair)
```

The [control](../../pytest-mulligan/tests/test_slots.py) expects the
unconditional verdict to be unknown. With `test_open` as the fixed
setup, it expects `test_reset` to change `options.connection` from
`"models"` to `None`. A skipped setup invalidates the experiment.
