"""List every test whose result differs from the file-order reference.

Reads names.json, plain-ORDER.json (all verdicts of one process),
rewound-ORDER.log (one job per test) and spread-ORDER.log (the same,
shared between forks). It shares no code with the runner except the
published order function.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from check_forks import returns
from suite import order


def plain(path, names, seed):
    events = json.loads(path.read_text().strip().rsplit("\n", 1)[-1])
    assert [e["index"] for e in events] == order(names, seed)
    assert all(e["nodeid"] == names[e["index"] - 1] for e in events)
    return {e["index"]: (e["outcome"], e["failure"]) for e in events}, None


def note(rows, total):
    times = sorted(row[-2] / 1000 for row in rows)
    p50, p99 = (times[-(-len(times) * p // 100) - 1] for p in (50, 99))
    return f"{total / 1e6:.1f} s, per test p50 {p50:.0f} p99 {p99:.0f} max {times[-1]:.0f} ms"


def rewound(path, names, seed):
    *rows, last = path.read_text().splitlines()
    rows = [json.loads(row) for row in rows]
    done = [row[1] for row in rows]
    assert done == order(names, seed)[: len(done)], "wrong order"
    assert [row[0] for row in rows] == list(range(1, len(rows) + 1))
    total = re.fullmatch(rf"order {seed} items {len(rows)} elapsed_us (\d+)", last)[1]
    returns(path, [len(rows)])
    return {row[1]: (row[2], row[4]) for row in rows}, note(rows, int(total))


def spread(path, names, seed):
    *rows, last = path.read_text().splitlines()
    rows = [json.loads(row) for row in rows]
    jobs = Counter()
    for slot, seq, *_ in rows:
        jobs[slot] += 1
        assert jobs[slot] == seq, "a reply is missing"
    # Tests are handed out in order, so what is done is a prefix.
    done = {row[2] for row in rows}
    assert len(done) == len(rows) and done == set(order(names, seed)[: len(rows)])
    total = re.fullmatch(
        rf"order {seed} forks {len(jobs)} items {len(rows)} elapsed_us (\d+)", last
    )[1]
    returns(path, jobs.values())
    text = f"{len(jobs)} forks, {note(rows, int(total))}"
    return {row[2]: (row[3], row[5]) for row in rows}, text


def search(path, names, seed):
    """The why trace: alone, the full prefix, halves, confirmations."""
    *rows, last = path.read_text().splitlines()
    rows = [json.loads(row) for row in rows]
    victim = int(path.stem.rsplit("-", 1)[1])
    before = order(names, seed)[: order(names, seed).index(victim)]
    assert [row[0] for row in rows] == list(range(1, len(rows) + 1))
    assert all(row[1] == 0 and row[3] == "passed" for row in rows[:20])
    assert rows[20][1:4] == [len(before), before[:4], "failed"]
    pair = rows[-2][2]
    assert len(pair) == 2 and sorted(pair, key=before.index) == pair
    assert [row[2:4] for row in rows[-10:]] == [[pair, "failed"], [[], "passed"]] * 5
    assert f"after {len(before)} earlier tests Finding(reason='reproduced'" in last
    assert last.endswith(f"{tuple(names[n - 1] for n in pair)}) {len(rows)}")
    returns(path, [len(rows)])
    total = sum(row[4] for row in rows) / 1e6
    print(path.stem, names[victim - 1], "needs", *(names[n - 1] for n in pair))
    print("  of", len(before), "earlier tests,", len(rows), f"trials, {total:.0f} s")


def main(folder, *arms):
    names = json.loads((folder / "names.json").read_text())
    base, _ = plain(folder / "plain-file.json", names, "file")
    print("reference", dict(Counter(o for o, _ in base.values())))
    for arm in arms:
        kind, seed = arm.split("-")[:2]
        if kind == "explain":
            search(folder / (arm + ".log"), names, seed)
            continue
        reader = {"plain": plain, "rewound": rewound, "spread": spread}[kind]
        suffix = ".json" if kind == "plain" else ".log"
        found, text = reader(folder / (arm + suffix), names, seed)
        bad = [n for n in found if found[n][0] != base[n][0]]
        print(
            arm,
            dict(Counter(o for o, _ in found.values())),
            "differ",
            len(bad),
            text or "",
        )
        for n in sorted(bad):
            reason = found[n][1] or base[n][1]
            lines = [x for x in reason.splitlines() if x.startswith("E ")]
            print(
                f"  {n} {names[n - 1]} {base[n][0]} -> {found[n][0]}: {' '.join((lines or [''])[-1].split())[:150]}"
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
