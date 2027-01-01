# Which change matters?

These are deliberately order-dependent tests for a disposable copy.
Run from the repository root with the [package installed](../../docs/pytest.md).
Choose a pair and try the [experiment](../../docs/changes.md).

```bash
case_dir=$(mktemp -d)
printf '%s\n' '["test_counter.py::test_class_change","test_counter.py::test_class_read"]' >"$case_dir/order.json"
.venv/bin/mulligan local examples/leftovers --order "$case_dir/order.json" --prove
```

Expect exit 1. Both prices changed. Only the tea price should matter.

| Test names between `test_` and `_change` or `_read` | Expected observation |
|---|---|
| `class` | One nested dictionary value |
| `env`, `cwd`, `path`, `module`, `context` | An environment entry, directory, import path, import cache or context value |
| `file` | Contents of a file. Add `--file note.txt` |
| `joint` | Both flags together. Undoing either one suffices, replay needs both |
| `opaque` | Unknown. It would take a custom object |
| `wrong` | Unknown. Replay reaches a different assertion |
| `repair` | Insert `test_counter.py::test_repair_depends` between the two. Restoring the value repairs the victim and breaks that middle test |

[The checks](../../pytest-mulligan/tests/test_proof.py) run each order
independently. Ordinary pytest would run all cases in one process.
