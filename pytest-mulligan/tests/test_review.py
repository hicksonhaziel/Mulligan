"""The judge's report must agree with receipts and fresh collections."""

import json
import runpy
import shutil
from itertools import permutations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REVIEW = runpy.run_path(str(ROOT / "tools/review.py"))
PROCESS = ROOT / "evidence/repairs/logs/process"


def test_all_orders_and_the_bad_patch(tmp_path):
    answers = REVIEW["compare"](PROCESS)
    paired = REVIEW["scores"](PROCESS)
    assert paired == {
        "original": (15, 0, 15),
        "replace": (0, 5, 5),
        "append": (5, 0, 5),
        "restore": (5, 5, 5),
    }
    totals = REVIEW["check_orders"](tmp_path, answers)
    assert totals == {"original": 2, "replace": 0, "append": 2, "restore": 6}
    orders = list(
        map(json.loads, (tmp_path / "orders.jsonl").read_bytes().splitlines())
    )
    assert len(orders) == 24
    for edit in totals:
        actual = [tuple(t["order"]) for t in orders if t["edit"] == edit]
        assert actual == list(permutations(("price", "sale", "receipt")))
    text = REVIEW["summary"](answers, paired, totals, "replace")
    assert text.count("(your pick)") == 1
    assert "**(your pick)** | 0/5 | 5/5 | rejected | 0/6" in text
    assert "This job starts no VM" in text
    assert "separate `try` workflow" in text
    assert "github.com/hicksonhaziel/Mulligan/blob/main/evidence/try/README.md" in text


@pytest.mark.parametrize("mutation", ["patch", "verdict", "backend", "missing"])
def test_no_report_on_false_evidence(tmp_path, mutation):
    process = tmp_path / "process"
    shutil.copytree(PROCESS, process)
    results, trials = process / "result.jsonl", process / "trials.jsonl"
    answers = list(map(json.loads, results.read_bytes().splitlines()))
    records = list(map(json.loads, trials.read_bytes().splitlines()))
    if mutation == "patch":
        for response in (answers[5], records[5]["answer"]):
            response["report"]["diff"] = answers[3]["report"]["diff"]
    if mutation == "verdict":
        records[3]["trials"][1]["results"][1] = "p"
    if mutation == "backend":
        for rows in (answers, [r["answer"] for r in records]):
            for row in rows:
                row["backend"] = "virtax"
    if mutation == "missing":
        records.pop()
    results.write_text("\n".join(map(json.dumps, answers)))
    trials.write_text("\n".join(map(json.dumps, records)))
    with pytest.raises(AssertionError):
        REVIEW["compare"](process)
