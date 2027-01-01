"""Extract the numbers and patches the page lets a reader inspect.

The traces have different clocks and machines. Keep them apart. Use the raw
microseconds here and round only when displaying a time.
"""

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "page/recorded/lab.json"
LAB = HERE.parent / "evidence/phase-6/logs"
SHOP = HERE.parent / "evidence/repairs/logs"


def timing(method: str) -> list[int]:
    path = LAB / f"final/{method}.log"
    rows = [
        json.loads(line)
        for line in path.read_bytes().splitlines()
        if b'"checked_us"' in line
    ]
    assert [row["run"] for row in rows] == list(range(1, 31))
    return [row["checked_us"] for row in rows]


def history() -> tuple[list[int], list[str]]:
    # The shuffled plain run recorded every test by name and index. The final
    # line follows some diagnostic output from the project under test.
    path = LAB / "suite/plain-17.json"
    rows = json.loads(path.read_text().strip().rsplit("\n", 1)[-1])
    assert len(rows) == 2579
    assert sum(t["outcome"] in ("failed", "error") for t in rows) == 29
    index = [t["index"] for t in rows]
    end = index.index(169)
    assert len(set(index)) == len(index) and end == 2099
    assert rows[end]["nodeid"].endswith("::test_explain_format_text")
    assert rows[end]["outcome"] == "failed"
    return index[:end], [t["nodeid"].partition("[")[0] for t in rows[:end]]


def search(index: list[int]) -> list[dict[str, object]]:
    path = LAB / "suite/explain-17-169.log"
    previous: list[int] = []
    left_failed = False
    jobs: list[dict[str, object]] = []
    for line in path.read_bytes().splitlines():
        if not line.startswith(b"["):
            continue
        trial, size, first_four, outcome, us = json.loads(line)
        assert trial == len(jobs) + 1 and outcome in {"passed", "failed"}
        # Here every split chose a contiguous half. Only the first four IDs
        # and the length were logged, so check the reconstruction against
        # both those fields and the previous failure before drawing any dots.
        start = index.index(first_four[0]) if size else 0
        kept = index[start : start + size]
        assert len(kept) == size and kept[:4] == first_four
        if trial == 21:
            assert kept == index
            previous = kept
        if 22 <= trial <= 43:
            mid = len(previous) // 2
            if trial % 2 == 0:
                assert kept == previous[:mid]
                left_failed = outcome == "failed"
            else:
                assert kept == previous[mid:]
                if left_failed:
                    previous = previous[:mid]
                elif outcome == "failed":
                    previous = kept
        jobs.append(
            {"start": start, "count": size, "passed": outcome == "passed", "us": us}
        )
        if size == 2 and outcome == "failed":
            assert first_four == [182, 164]
    assert len(jobs) == 55 and jobs[20]["count"] == 2099
    return jobs


def assertion_line(example: str, expression: str) -> int:
    # A trial stores a failure ID, not a traceback. Use the source for
    # the line numbers printed beside it, and require a unique match.
    path = HERE.parent / "examples" / example
    [number] = [
        i
        for i, line in enumerate(path.read_text().splitlines(), 1)
        if line.strip() == "assert " + expression
    ]
    return number


def flag() -> dict[str, object]:
    path = HERE.parent / "evidence/causes/logs/leftovers/result.jsonl"
    rows = map(json.loads, path.read_bytes().splitlines())
    [row] = [r for r in rows if r.get("label") == "wrong"]
    proof = row["proof"]
    assert row["victim"] == "test_counter.py::test_wrong_read"
    assert proof["verdict"] == "unknown" and not proof["changes"]
    assert proof["before"] == ["test_counter.py::test_wrong_change"]
    [observed] = proof["observed"]
    target = "test_counter.reduced"
    assert observed["target"] == target
    assert (observed["before"], observed["after"]) == ("false", "true")
    trials = proof["trials"]
    [original] = [t for t in trials if t["stage"] == "order"]
    [undo] = [t for t in trials if t["stage"] == "try undo"]
    [replay] = [t for t in trials if t["stage"] == "try replay"]
    assert all(not t["refused"] for t in (original, undo, replay))
    assert not original["edits"] and undo["edits"] == replay["edits"] == [target]
    assert undo["results"] == ["p", "p"]
    passed, first = original["results"]
    [second] = replay["results"]
    assert passed == "p" and first != second
    assert all(re.fullmatch(r"f[0-9a-f]{64}", bit) for bit in (first, second))
    # The original order also sets hidden.discount. The replay sets
    # reduced alone and therefore takes the other arm of the test.
    source = "leftovers/test_counter.py"
    return {
        "after": {
            "result": first,
            "line": assertion_line(source, 'not reduced, "failure in the order"'),
        },
        "replay": {
            "result": second,
            "line": assertion_line(
                source, 'not reduced, "different failure after replay"'
            ),
        },
    }


def shop() -> dict[str, object]:
    path = SHOP / "virtax/trials.jsonl"
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    proof = rows[1]["proof"]
    assert proof["verdict"] == "proved"
    [change] = proof["changes"]
    assert proof["before"] == ["test_shop.py::test_sale"]
    assert change["target"] == 'test_shop.prices["tea"]'
    assert (change["before"], change["after"]) == ("3", "2")
    line = assertion_line("leaky-suite/test_shop.py", "sum(prices.values()) == 3")
    result: dict[str, object] = {"change": change}
    # A different assertion has a different fingerprint, even if it failed.
    for step in ("alone", "after", "undo", "replay"):
        trials = proof["trials"]
        start = rows[1]["answer"]["jobs"] - len(trials) + 1
        chosen = [
            (i, t["results"][-1])
            for i, t in enumerate(trials, start)
            if t["stage"] == step
        ]
        assert len(chosen) == 5 and len({verdict for _, verdict in chosen}) == 1
        verdict = chosen[-1][1]
        sample: dict[str, object] = {"jobs": [i for i, _ in chosen], "result": verdict}
        if step in ("after", "replay"):
            assert re.fullmatch(r"f[0-9a-f]{64}", verdict)
            assert verdict == trials[0]["results"][-1]
            sample["line"] = line
        else:
            assert verdict == "p"
        result[step] = sample

    orders = list(
        map(json.loads, (SHOP / "github/orders.jsonl").read_bytes().splitlines())
    )
    for row in rows[3:6]:
        answer = row["answer"]
        report = answer["report"]
        mode = report["mode"]
        edits = [t["results"] for t in row["trials"] if t["stage"] == "candidate"]
        fresh = [o for o in orders if o["edit"] == mode]
        assert len(edits) == report["pairs"] == 5 and len(fresh) == 6
        result[mode] = {
            "diff": report["diff"],
            "status": answer["status"],
            "reason": report["reason"],
            "sale": [t[1] == "p" for t in edits],
            "receipt": [t[2] == "p" for t in edits],
            "orders": sum(not o["failed"] for o in fresh),
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    args = parser.parse_args()
    index, names = history()
    snapshot = {
        "shop": shop(),
        "flag": flag(),
        "search": search(index),
        "rewind": timing("rewind"),
        "replacement": timing("replacement"),
    }
    files = {
        OUT: json.dumps(snapshot, indent=2) + "\n",
        OUT.with_name("order.json"): json.dumps(names, indent=2) + "\n",
    }
    for path, body in files.items():
        if args.check:
            if path.read_text() != body:
                raise SystemExit(
                    f"{path.name} changed. Inspect with python3 demo/evidence.py and git diff."
                )
        else:
            path.write_text(body)
    print("Page evidence agrees with the shop, flag, search and timing logs.")


if __name__ == "__main__":
    main()
