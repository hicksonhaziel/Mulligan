"""Verify every client answer against the server log, then count VMM returns."""

import difflib
import hashlib
import json
import re
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
CAUSES = runpy.run_path(str(HERE.parent / "causes/scripts/check.py"))
SHOP = CAUSES["SHOP"]
PROPOSED = [
    ({"test": 3, "mode": "replace", "value": 3}, "rejected", "pfp"),
    ({"test": 3, "mode": "append", "value": 4}, "rejected", "ppf"),
    ({"test": 3, "mode": "restore"}, "passed", "ppp"),
]


def patches():
    # Spell out the three candidates independently of the edit generator.
    old = (HERE.parents[1] / "examples/leaky-suite/test_shop.py").read_text()
    body = '    prices["tea"] -= 1\n    assert prices["tea"] == 2\n'
    assert old.count(body) == 1
    edits = [
        '    prices["tea"] = 3\n    assert prices["tea"] == 2\n',
        body + '    prices["tea"] = 4\n',
        """    previous_value = prices["tea"]
    try:
        prices["tea"] -= 1
        assert prices["tea"] == 2
    finally:
        prices["tea"] = previous_value
""",
    ]
    for edit in edits:
        changed = old.replace(body, edit)
        text = difflib.unified_diff(
            old.splitlines(True),
            changed.splitlines(True),
            "a/test_shop.py",
            "b/test_shop.py",
        )
        yield (
            hashlib.sha256(old.encode()).hexdigest(),
            hashlib.sha256(changed.encode()).hexdigest(),
            "".join(text),
        )


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def plain(directory, *, repeat=False):
    digest = CAUSES["digest"]
    orders = json.loads((directory / "orders.json").read_text())
    replies = read(directory / ("repeat.jsonl" if repeat else "answers.jsonl"))
    assert len(orders) == len(replies) == 6
    for i, ((args, _, status), (old, new, _)) in enumerate(
        zip(PROPOSED, patches(), strict=True)
    ):
        for apply in (False, True):
            j = 2 * i + apply
            review = {
                "mode": args["mode"],
                "value": args.get("value"),
                "target": 'test_shop.prices["tea"]',
                "subject": 2,
                "collection": digest(SHOP),
                "original": old,
                "apply": apply,
                "expected": new if apply else old,
            }
            spec = {"at": -1, "edit": [], "files": [], "review": review}
            assert orders[j] == {"tests": [1, 2, 3], "inspect": spec}
            results = replies[j]["results"]
            assert replies[j] == {
                "ticket": digest(spec),
                "order": digest(list(enumerate(SHOP, 1))),
                "results": results,
                "changes": [],
                **({"aliases": []} if repeat else {}),
                "applied": digest([]),
                "unreadable": 0,
                "limits": [],
            }
            for outcome, expected in zip(
                results, status if apply else "ppf", strict=True
            ):
                assert (
                    outcome == "p"
                    if expected == "p"
                    else re.fullmatch("f[0-9a-f]{64}", outcome)
                )
    print(
        f"{'repeat' if repeat else 'plain':10} six fresh collections, same failing tests as the paired runs"
    )


def check(directory, backend):
    requests = read(directory / "result.jsonl")
    records = read(directory / "trials.jsonl")
    assert len(requests) == len(records) == 8
    actions = [
        ("run_suite", {}, "failures"),
        ("explain_failure", {"test": 3}, "proved"),
        ("list_changes", {"test": 3}, "proved"),
        *(("try_patch", args, verdict) for args, verdict, _ in PROPOSED),
        ("run_suite", {}, "failures"),
        ("finish", {}, "closed"),
    ]
    batch = requests[0]["batch"]
    assert re.fullmatch("[0-9a-f]{16}", batch)
    key = CAUSES["digest"](list(enumerate(SHOP, 1)))
    proof = records[1]["proof"]
    base = 2 + 33 + len(proof["trials"])
    counts = [2, base, base, base + 10, base + 20, base + 30, base + 32, base + 32]
    for req, record, (tool, args, status), count in zip(
        requests, records, actions, counts, strict=True
    ):
        assert req.pop("tool") == tool and req.pop("arguments") == args
        assert req == record["answer"]
        assert req["batch"] == batch and req["backend"] == backend
        assert req["order"] == key and req["jobs"] == count
        assert req["status"] == status

    def label(i):
        return [{"test": i, "label": SHOP[i - 1]}]

    for i in (0, 6):
        assert records[i]["names"] == records[i]["order"] == SHOP
        assert records[i]["triage"] == {"ran": 3, "leaks": SHOP[2:], "steady": []}
        assert requests[i]["report"] == {
            "ran": 3,
            "failed": 1,
            "did_not_fail_alone": label(3),
            "also_failed_alone": [],
            "omitted": 0,
        }
    CAUSES["trace"]("shop", SHOP, SHOP, SHOP[2], proof, CAUSES["TARGETS"]["shop"])
    assert proof["before"] == SHOP[1:2] and proof["given"] == []
    summary = requests[1]["report"]
    facts = requests[2]["report"]
    assert summary["test"] == facts["test"] == 3
    assert summary["before"] == label(2) and summary["predecessors"] == 1
    assert (
        summary["boundary_cleanup"] == "passed" and summary["checks"] == proof["checks"]
    )
    assert summary["reason"] == proof["reason"]
    assert (
        summary["changes"]
        == proof["changes"]
        == facts["proved"]
        == [
            {
                "kind": "global",
                "target": 'test_shop.prices["tea"]',
                "before": "3",
                "after": "2",
            }
        ]
    )
    assert facts["observed"] == proof["observed"][:32] and facts["noise"] == len(
        proof["noise"]
    )
    assert (
        facts["unreadable"] == proof["unreadable"]
        and facts["limits"] == proof["limits"][:32]
    )
    assert facts["omitted"] == max(0, len(proof["observed"]) - 32)
    original = proof["trials"][0]["results"]
    assert original[:2] == ["p", "p"] and original[2].startswith("f")
    for step, (args, verdict, statuses), patch in zip(
        records[3:6], PROPOSED, patches(), strict=True
    ):
        result = step["answer"]["report"]
        assert (result["original"], result["candidate"], result["diff"]) == patch
        assert result["test"] == 3 and result["mode"] == args["mode"]
        assert result["value"] == args.get("value") and result["pairs"] == 5
        trials = step["trials"]
        assert [t["stage"] for t in trials] == ["original", "candidate"] * 5
        candidate = trials[1]["results"]
        for i, trial in enumerate(trials):
            assert not trial["edits"] and not trial["refused"] and trial["order"] == key
            assert trial["results"] == (original if i % 2 == 0 else candidate)
        assert "".join(v[0] for v in candidate) == statuses
        for v in candidate:
            assert v == "p" or re.fullmatch("f[0-9a-f]{64}", v)
        if statuses == "ppf":
            assert candidate[2] != original[2]
        changed = label(2) if statuses == "pfp" else []
        assert result["regressions"] == changed and result["other_changes"] == len(
            changed
        )
        assert result["fixed"] == 5 * (candidate[-1] == "p")
        assert (
            result["reason"]
            == {
                "replace": "another test changed verdict",
                "append": "the victim did not pass",
                "restore": "only the intended failure changed to a pass",
            }[args["mode"]]
        )
        assert (verdict == "passed") == (candidate == ["p", "p", "p"])
        note = "sale regressed" if changed else "others unchanged"
        print(
            f"  {result['mode']:8}  {result['fixed']}/5 receipts passed, {note}, {verdict}"
        )
    assert requests[-1]["report"] == {}
    if backend == "virtax":
        CAUSES["returns"](directory, counts[-1], 10)
    print(
        f"{backend}    eight matching answers, {counts[-1]} trials, original failure reproduced, session closed"
    )


def collected(directory):
    """Every order, scored by hand from the three assertions in the source."""
    print("GitHub review    process control and fresh pytest collections")
    check(directory, "process")
    orders = read(directory / "orders.jsonl")
    expected = {
        "original": ["r", "", "pr", "rp", "", "p"],
        "replace": ["s"] * 6,
        "append": ["r", "", "pr", "rp", "", "p"],
        "restore": [""] * 6,
    }
    assert len(orders) == 24
    name = {"p": "price", "s": "sale", "r": "receipt"}
    position = 0
    for version, failures in expected.items():
        for order, failed in zip(
            ("psr", "prs", "spr", "srp", "rps", "rsp"), failures, strict=True
        ):
            assert orders[position] == {
                "edit": version,
                "order": [name[k] for k in order],
                "failed": [name[k] for k in failed],
            }
            position += 1
        print(
            f"  {version:8}  {failures.count('')}/6 fresh pytest orders passed on GitHub"
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep assertions")
    if len(sys.argv) > 1:
        check(Path(sys.argv[1]), sys.argv[2])
    else:
        plain(HERE / "plain")
        plain(HERE / "plain", repeat=True)
        for kind in ("process", "virtax"):
            check(HERE / "logs" / kind, kind)
        collected(HERE / "logs/github")
