"""List every test whose result differs from the file-order reference.

Reads names.json, plain-ORDER.json (all verdicts of one process) and
rewound-ORDER.log (one job per test). It shares no code with the runner
except the published order function.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from suite import order


def plain(path, names, seed):
    events = json.loads(path.read_text().strip().rsplit("\n", 1)[-1])
    assert [e["index"] for e in events] == order(names, seed)
    assert all(e["nodeid"] == names[e["index"] - 1] for e in events)
    return {e["index"]: (e["outcome"], e["failure"]) for e in events}, None


def rewound(path, names, seed):
    *rows, last = path.read_text().splitlines()
    rows = [json.loads(row) for row in rows]
    done = [row[1] for row in rows]
    assert done == order(names, seed)[: len(done)], "wrong order"
    assert [row[0] for row in rows] == list(range(1, len(rows) + 1))
    total = int(
        re.fullmatch(rf"order {seed} items {len(rows)} elapsed_us (\d+)", last)[1]
    )
    raw = re.sub(rb"\x1b\[[0-9;]*m", b"", path.with_suffix(".raw").read_bytes())
    jobs = [int(n) for n in re.findall(rb"job rewound job=(\d+) full=false", raw)]
    assert jobs == list(range(1, len(rows) + 1)), "a rewind is missing"
    times = sorted(row[3] / 1000 for row in rows)
    rank = lambda p: times[-(-len(times) * p // 100) - 1]
    note = f"{total / 1e6:.1f} s, per test p50 {rank(50):.0f} p99 {rank(99):.0f} max {times[-1]:.0f} ms"
    return {row[1]: (row[2], row[4]) for row in rows}, note


def main(folder, *arms):
    names = json.loads((folder / "names.json").read_text())
    base, _ = plain(folder / "plain-file.json", names, "file")
    print("reference", dict(Counter(o for o, _ in base.values())))
    for arm in arms:
        kind, seed = arm.split("-")[:2]
        reader = plain if kind == "plain" else rewound
        suffix = ".json" if kind == "plain" else ".log"
        found, note = reader(folder / (arm + suffix), names, seed)
        bad = [n for n in found if found[n][0] != base[n][0]]
        print(
            arm,
            dict(Counter(o for o, _ in found.values())),
            "differ",
            len(bad),
            note or "",
        )
        for n in sorted(bad):
            reason = found[n][1] or base[n][1]
            lines = [x for x in reason.splitlines() if x.startswith("E ")]
            print(
                f"  {n} {names[n - 1]} {base[n][0]} -> {found[n][0]}: {' '.join((lines or [''])[-1].split())[:150]}"
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
