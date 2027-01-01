"""Extract the numbers and patches the page lets a reader inspect.

The traces have different clocks and machines. Keep them apart. Use the raw
microseconds here and round only when displaying a time.
"""

import argparse
import json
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


def search() -> list[dict[str, object]]:
    path = LAB / "suite/explain-17-169.log"
    jobs: list[dict[str, object]] = []
    for line in path.read_bytes().splitlines():
        if not line.startswith(b"["):
            continue
        trial, size, first_four, outcome, us = json.loads(line)
        assert trial == len(jobs) + 1 and outcome in {"passed", "failed"}
        # Only short prefixes are complete in this recording.
        jobs.append({"count": size, "passed": outcome == "passed", "us": us})
        if size == 2 and outcome == "failed":
            assert first_four == [182, 164]
    assert len(jobs) == 55 and jobs[20]["count"] == 2099
    return jobs


def shop() -> dict[str, object]:
    path = SHOP / "virtax/trials.jsonl"
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    proof = rows[1]["proof"]
    assert proof["verdict"] == "proved"
    [change] = proof["changes"]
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
        if step in ("after", "replay"):
            assert verdict.startswith("f") and verdict == trials[0]["results"][-1]
        else:
            assert verdict == "p"
        result[step] = {"jobs": [i for i, _ in chosen], "result": verdict}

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
    snapshot = {
        "shop": shop(),
        "search": search(),
        "rewind": timing("rewind"),
        "replacement": timing("replacement"),
    }
    body = json.dumps(snapshot, indent=2) + "\n"
    if args.check:
        if OUT.read_text() != body:
            raise SystemExit(
                "Page evidence changed. Inspect with python3 demo/evidence.py and git diff."
            )
    else:
        OUT.write_text(body)
    print("Page evidence agrees with the shop, search and timing logs.")


if __name__ == "__main__":
    main()
