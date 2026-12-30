"""A short view of the validated demo. Only print labels we know."""

import json
import sys
from pathlib import Path


def report(root):
    def load(name):
        return json.loads((root / name / "result.jsonl").read_text())

    sale, receipt = ("test_shop.py::test_" + s for s in ("sale", "receipt"))
    run, control = load("shop"), load("control")
    proof = run["proof"][receipt]
    [effect] = proof["changes"]
    assert run["leaks"] == [receipt] and proof["before"] == [sale]
    assert proof["verdict"] == "proved"
    assert effect == {
        "kind": "global",
        "target": 'test_shop.prices["tea"]',
        "before": "3",
        "after": "2",
    }
    assert proof["repair"]["verdict"] == "passed"
    assert control["ran"] == 2 and not control["steady"] and not control["leaks"]
    assert run["backend"] == control["backend"] == "virtax"
    print("## Why did the receipt fail?")
    print()
    print('`test_sale` left `prices["tea"]` at **2**. The receipt expected **3**.')
    print()
    print("| Start again at the same mark | Outcome |")
    print("|---|---|")
    for key, trial, outcome in (
        ("alone", "Receipt alone", "passes"),
        ("after", "Sale, then receipt", "fails"),
        ("undo", "Sale, restore just the price, then receipt", "passes"),
        ("replay", "Change just the price, then receipt", "same failure"),
    ):
        count = proof["checks"][key]
        assert count == 5
        print(f"| {trial} | {outcome} {count}/5 |")
    print()
    print(
        "Cleanup after the sale passes the full order. Without the sale, both tests pass."
    )
    print()
    print(
        f"**{run['jobs'] + control['jobs']} recorded VM returns** across the two runs. "
        "Download the receipts and VMM lines in `evidence`."
    )


if __name__ == "__main__":
    report(Path(sys.argv[1]))
