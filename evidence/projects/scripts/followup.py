"""Check the two later investigations separately from the frozen sample."""

import hashlib
import json
import re
from itertools import combinations

from sample import manifest, project_code, project_report
from verify import CAUSES, ROOT, check, digest

LATER = ROOT / "logs/followup"
PLAIN = ROOT / "plain"
NAMES = ["test_rows.py::test_edit", "test_rows.py::test_contains"]
GROUPS = [list(c) for size in range(1, 4) for c in combinations(range(3), size)]


def read(name):
    return [
        json.loads(line)
        for line in (LATER / name / "result.jsonl").read_bytes().splitlines()
    ]


def directory():
    first = project_report(LATER.parent / "mdutils")[3]["proof"]
    [extra] = first["observed"]
    assert extra["target"] == "test_fileutils.TestMarkdownFile.tearDown_exceptions"
    assert first["verdict"] == "unknown" and len(first["trials"]) == 7
    attempt = first["trials"][-1]
    assert attempt["stage"] == "try undo" and attempt["edits"] == [extra["target"]]
    assert attempt["results"] == first["trials"][0]["results"]
    assert attempt["results"][1].startswith("f")
    assert check(LATER / "mdutils") == ("proved", 64, 2, "os.getcwd()")
    proof = project_report(LATER / "mdutils")[3]["proof"]
    assert proof["changes"] == [
        {
            "kind": "cwd",
            "target": "os.getcwd()",
            "before": "present",
            "after": "unlinked",
        }
    ]
    assert proof["observed"] == [extra, *proof["changes"]]
    assert proof["trials"][6]["results"] == proof["trials"][0]["results"]
    assert proof["repair"]["verdict"] == "passed"
    assert proof["trials"][-1]["results"] == ["p", "p"]
    print("mdutils   unlinked current directory, both directions 5/5, repair passed")
    print("mdutils   64 returns, 21 full RAM checks")


def ljson():
    first = project_report(LATER.parent / "ljson")[3]["proof"]
    assert first["reason"] == "subset search budget exhausted"
    result = check(LATER / "ljson")
    assert result == ("found", 54, 2, "no tested change worked in both directions")
    rows = project_report(LATER / "ljson")
    proof = rows[3]["proof"]
    assert proof["verdict"] == "unknown" and proof["repair"] is None
    assert not proof["changes"] and not any(proof["checks"].values())
    paths = ("test.data", "test.test_ljson_disk", "test.test_ljson_mem")
    aliases = [[f'{path}.data[{i}]["lname"]' for path in paths] for i in range(3)]
    assert proof["aliases"] == aliases and proof["observed"] == first["observed"]
    assert [c["target"] for c in proof["observed"]] == [
        f'{path}.data[{i}]["lname"]' for path in paths for i in range(3)
    ]
    trials = proof["trials"]
    assert not any(t["refused"] for t in trials)
    failure = rows[2]["controls"][1]["results"][-1]
    assert failure.startswith("f")
    assert [t["stage"] for t in trials[:6]] == [
        "order",
        "short",
        "noise",
        "noise",
        "observe",
        "observe",
    ]
    assert all(not t["edits"] for t in trials[:6])
    assert [t["results"] for t in trials[:6]] == [["p", failure]] * 2 + [["p"]] * 2 + [
        ["p", failure]
    ] * 2
    for subset, undo, replay in zip(GROUPS, trials[6::2], trials[7::2], strict=True):
        expected = [target for row in subset for target in aliases[row]]
        assert undo["edits"] == replay["edits"] == expected
        assert undo["stage"] == "try undo" and undo["results"] == ["p", "p"]
        assert replay["stage"] == "try replay"
        [outcome] = replay["results"]
        if len(subset) < 3:
            assert outcome == "p"
        else:
            assert outcome.startswith("f") and outcome != failure
    print("ljson     7 undos passed, 6 replays passed, full replay failed differently")
    print("ljson     54 returns, 18 full RAM checks, cause unknown")


def shared():
    recorded = manifest(LATER.parent / "rows.manifest")
    engine = manifest(LATER.parent / "d3.manifest")
    client = {
        key: v for key, v in engine.items() if key.startswith("./pytest-mulligan/")
    }
    assert client and all(recorded[key] == value for key, value in client.items())
    name = "./examples/shared-rows/test_rows.py"
    assert (
        recorded[name]
        == hashlib.sha256((ROOT.parents[1] / name).read_bytes()).hexdigest()
    )
    [row] = read("rows")
    first, last = NAMES
    assert row["backend"] == "virtax" and row["ran"] == 2 and row["jobs"] == 74
    assert row["leaks"] == [last] and not row["steady"]
    assert row["why"] == {last: {"reason": "reproduced", "before": [first]}}
    assert list(row["proof"]) == [last]
    proof = row["proof"][last]
    groups = [[f'test_rows.{name}[{i}]["x"]' for name in "abc"] for i in range(3)]
    targets = [target for group in groups for target in group]
    assert proof["aliases"] == groups and len(proof["trials"]) == 41
    assert proof["before"] == [first] and proof["given"] == []
    assert proof["changes"] == [
        {"kind": "global", "target": t, "before": "0", "after": "1"} for t in targets
    ]
    CAUSES["trace"]("three rows", NAMES, NAMES, last, proof, targets)
    CAUSES["returns"](LATER / "rows", 74, 3, 1)


def edit(name, row, undo):
    values = ("1", "0") if undo else ("0", "1")
    return [["global", "test_rows", name], [row, "x"], *values]


def request(tests, at, subset=()):
    edits = [edit(name, row, at == 1) for row in subset for name in "abc"]
    inspect = {"at": at, "edit": edits, "files": []}
    if edits:
        inspect["aliases"] = [[j, j + 1, j + 2] for j in range(0, len(edits), 3)]
    return {"tests": tests, "inspect": inspect}


def plain():
    orders = json.loads((PLAIN / "rows-orders.json").read_bytes())
    answers = list(
        map(json.loads, (PLAIN / "rows-answers.jsonl").read_bytes().splitlines())
    )
    failed = answers[0]["results"][-1]
    assert re.fullmatch("f[0-9a-f]{64}", failed)
    controls = [
        (request([1, 2], -1), ["p", failed]),
        (request([2], 0), ["p"]),
        (request([1, 2], 1), ["p", failed]),
    ]
    for subset in GROUPS:
        controls.append((request([1, 2], 1, subset), ["p", "p"]))
        controls.append(
            (request([2], 0, subset), [failed if len(subset) == 3 else "p"])
        )
    controls.append((request([2], -1), ["p"]))
    changes = [edit(name, i, False) for name in "abc" for i in range(3)]
    groups = [[0, 3, 6], [1, 4, 7], [2, 5, 8]]
    for req, answer, (expected, results) in zip(orders, answers, controls, strict=True):
        assert req == expected
        spec = req["inspect"]
        after = spec["at"] == 1
        assert answer == {
            "ticket": digest(spec),
            "order": digest([(i, NAMES[i - 1]) for i in req["tests"]]),
            "results": results,
            "changes": changes if after else [],
            "aliases": groups if after else [],
            "applied": digest(spec["edit"]),
            "unreadable": 0,
            "limits": [],
        }
    print(
        f"plain     {len(controls)} fresh collections, every subset and alias matched"
    )


def verify():
    project_code(
        LATER.parent / "d2.manifest", "e23f0231df1c8af008ec2483f2c67d27d8d244bd"
    )
    project_code(
        LATER.parent / "d3.manifest", "27d0f8b4de05bd2915e51d62800860ad57b3a5ce"
    )
    directory()
    ljson()
    shared()
    plain()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep assertions")
    verify()
