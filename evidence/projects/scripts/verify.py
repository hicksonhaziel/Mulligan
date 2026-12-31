"""Independently match every controller receipt to its order and VMM return."""

import contextlib
import gzip
import io
import json
import re
import runpy
import sys
from collections import Counter
from pathlib import Path

from project import orders
from sources import PROJECTS

ROOT = Path(__file__).resolve().parents[1]
CAUSES = runpy.run_path(str(ROOT.parent / "causes/scripts/check.py"))
digest = CAUSES["digest"]


def valid(receipt, label, order, index, *, allow_edit=False):
    assert receipt["stage"] == label
    assert receipt["order"] == digest([(index[t], t) for t in order])
    if not allow_edit:
        assert not receipt["refused"] and not receipt["edits"]
    result = receipt["results"]
    if receipt["refused"]:
        assert not result and allow_edit
    else:
        assert len(result) == len(order)
        assert all(re.fullmatch("[psu]|[efx][0-9a-f]{64}", v) for v in result)
    return result


def search(row, names, order, failure, index):
    victim = order[row["index"]]
    position = order.index(victim)
    finding = row["finding"]
    before = finding["before"]
    proof = row["proof"]
    assert proof["given"] == [] and proof["before"] == before
    assert before == [x for x in order[:position] if x in before]
    short = before + [victim]
    clean = [victim]
    tests = row["search"]
    assert tests
    # Each published pair has only one predecessor to try. Refuse
    # to score a different crash or a search missing any confirmation.
    if len(order) == 2:
        for test in tests:
            seq = clean if len(test["results"]) == 1 else order
            valid(test, "search", seq, index)
    matched = finding["reason"] == "reproduced"
    if matched:
        assert before and len(tests) >= 31
        for test in tests[:20]:
            assert valid(test, "search", clean, index) == ["p"]
        assert valid(tests[20], "search", order[: position + 1], index)[-1] == failure
        for a, b in zip(tests[-10::2], tests[-9::2], strict=True):
            assert valid(a, "search", short, index)[-1] == failure
            assert valid(b, "search", clean, index) == ["p"]
        if len(order) == 2:
            assert len(tests) == 31
    else:
        assert not before and not proof["trials"]
    stages = {
        "order": order,
        "repair": order,
        **dict.fromkeys(("alone", "noise", "replay", "try replay"), clean),
        **dict.fromkeys(("short", "observe", "after", "undo", "try undo"), short),
    }
    for step in proof["trials"]:
        label = step["stage"]
        valid(step, label, stages[label], index, allow_edit=True)
    if proof["verdict"] == "proved":
        assert matched and proof["changes"]
        assert proof["trials"][0]["results"][position] == failure
        targets = [c["target"] for c in proof["changes"]]
        with contextlib.redirect_stdout(io.StringIO()):
            CAUSES["trace"](
                "sample",
                names,
                list(order),
                victim,
                proof,
                targets,
                repair=proof["repair"]["verdict"],
            )
    else:
        assert proof["verdict"] == "unknown" and proof["reason"]
        assert not proof["changes"] and proof["repair"] is None
    return len(tests) + len(proof["trials"])


def outcomes(entry, rows):
    names = rows[0]["collection"]
    assert rows[0]["verify_every"] == 3
    assert len(names) == len(set(names)) > 0
    index = {n: i for i, n in enumerate(names, 1)}
    runs = orders(entry, names)
    controls = rows[1]["controls"]
    read = iter(controls)
    statuses = {}
    alone = {}
    failures = {}
    for label, order in runs.items():
        statuses[label] = result = valid(next(read), label, order, index)
        if len(order) == 1:
            alone[order[0]] = result[0]
        for i, code in enumerate(result):
            if code[0] in "ef":
                failures[label, i] = code
    for label, i in failures:
        name = runs[label][i]
        if name not in alone:
            alone[name] = valid(next(read), f"alone {index[name]}", [name], index)[0]
    assert next(read, None) is None
    jobs = len(controls)
    assert jobs == rows[1]["jobs"]
    wanted = {key for key in failures if key[1] and alone[runs[key[0]][key[1]]] == "p"}
    diagnoses = {}
    for row in rows[2:]:
        key = row["order"], row["index"]
        assert key in wanted and key not in diagnoses
        jobs += search(row, names, runs[key[0]], failures[key], index)
        assert jobs == row["jobs"]
        diagnoses[key] = row
    assert diagnoses.keys() == wanted
    return jobs, statuses, diagnoses


def classify(entry, statuses, diagnoses):
    if "pair" not in entry:
        code = Counter(s[0] for values in statuses.values() for s in values)
        return "module", " ".join(f"{k}={code[k]}" for k in "pfesxu")
    a, b = statuses["pair"]
    row = diagnoses.get(("pair", 1))
    if statuses["alone"] != ["p"]:
        return "miss", "victim did not pass alone"
    if a != "p":
        return "miss", "predecessor did not pass"
    if b[0] not in "ef":
        return "miss", "no comparable failure"
    if statuses["reverse"][0] != "p":
        return "miss", "victim did not pass first"
    assert row
    if row["finding"]["reason"] != "reproduced":
        return "miss", row["finding"]["reason"]
    if any(r["results"][0] != "p" for r in row["search"]):
        return "miss", "predecessor changed during confirmation"
    proof = row["proof"]
    if proof["verdict"] == "proved":
        return "proved", " + ".join(c["target"] for c in proof["changes"])
    return "found", proof["reason"]


def check(path):
    entry = PROJECTS[path.name]
    source = path / "result.jsonl"
    raw = (
        source.read_bytes()
        if source.is_file()
        else gzip.decompress(source.with_suffix(".jsonl.gz").read_bytes())
    )
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows[0] == {"project": path.name, "revision": entry["revision"]}
    assert rows[-1] == {"retired": True}
    if rows[1] == {"collection_failed": True}:
        assert len(rows) == 3 and not (path / "returns.raw").read_bytes()
        CAUSES["checks"](path, 0)
        return "uncollected", 0, 0, "failed before the mark"
    jobs, statuses, diagnoses = outcomes(entry, rows[1:-1])
    with contextlib.redirect_stdout(io.StringIO()):
        CAUSES["returns"](path, jobs, 3)
    kind, text = classify(entry, statuses, diagnoses)
    return kind, jobs, len(rows[1]["collection"]), text


def report(paths):
    counts = Counter()
    total = full = 0
    for path in paths:
        kind, jobs, items, detail = check(path)
        print(f"{path.name:22} {kind:12} {jobs:4} returns {items:6} items   {detail}")
        counts[kind] += 1
        total += jobs
        full += jobs // 3
    print(f"{sum(counts.values())} projects, {total} returns, {full} full RAM checks")
    print(" ".join(f"{k}={v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep all assertions")
    dirs = list(map(Path, sys.argv[1:])) or [ROOT / "logs" / n for n in PROJECTS]
    report(dirs)
