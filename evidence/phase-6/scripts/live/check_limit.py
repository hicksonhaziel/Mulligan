"""Compare the two hot page limits on the same work.

usage: check_limit.py LOGS NAMES
"""

import json
import sys
from pathlib import Path

from check_forks import returns
from suite import order

logs, names = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
bounds = {"old": 16384, "new": 32768}


def rows(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s[0] == "["]


def field(path, name):
    lines = [s for s in path.read_text().splitlines() if "job rewound" in s]
    return [int(s.split(name + "=")[1].split()[0]) for s in lines]


verdicts, medians = {}, {}
for build, bound in bounds.items():
    suite = rows(logs / build / "rewound-17-100.log")
    assert [r[1] for r in suite] == order(names, "17")[:100]
    verdicts[build] = [r[1:3] for r in suite]
    returns(logs / build / "rewound-17-100.log", [100])
    raw = logs / build / "rewound-17-100.raw"
    kept, released = field(raw, "kept"), field(raw, "released")
    assert max(kept) <= bound and len(kept) == 100
    late = sorted(released[10:])
    took = [r[3] for r in suite]
    print(build, "100 tests", round(sum(took) / 1e6, 1), "s, median", end=" ")
    print(sorted(took)[49] // 1000, "ms, median released", late[len(late) // 2])
    print("  most kept", max(kept))
    (tiny,) = rows(logs / build / "limit-tiny.log")
    returns(logs / build / "limit-tiny.log", [500])
    medians[build] = sorted(tiny)[250] / 1000, sum(tiny) / 1e6
    print("  tiny p50", medians[build][0], "ms, all 500 in", medians[build][1], "s")
assert verdicts["old"] == verdicts["new"]
for old, new in zip(medians["old"], medians["new"]):
    print("tiny jobs, new over old", round(new / old, 3))

proof = logs / "new" / "limit-prove.log"
times = rows(proof)
assert [len(t) for t in times] == [250] * 4
assert proof.read_text().count(" unmarked") == 4
raw = proof.with_suffix(".raw").read_text().splitlines()
assert [s.split("job=")[1].split()[:2] for s in raw] == [
    [str(n), "full=true"] for _ in times for n in range(1, 251)
]
kept = field(proof.with_suffix(".raw"), "kept")
print(
    "1000 proved returns,", sum(k > 16384 for k in kept), "kept more than 16384 pages"
)

# Every verdict of the whole order, against the run on the old build.
whole = {
    name: {r[2]: r[3] for r in rows(path)}
    for name, path in (
        ("old", Path(sys.argv[2]).parent / "spread-17.log"),
        ("new", logs / "new" / "spread-17.log"),
    )
}
assert whole["old"] == whole["new"] and len(whole["new"]) == len(names)
print("same verdict for", len(names), "tests of seed 17,", end=" ")
print((logs / "new" / "spread-17.log").read_text().splitlines()[-1])

# The published command must sort the failures like the trial before it.
lines = (logs / "new" / "command-17-198.log").read_text().splitlines()
sorted_as = {
    kind: {names.index(s.split(": ", 1)[1]) + 1 for s in lines if s.startswith(kind)}
    for kind in ("passes from the mark", "fails both ways")
}
earlier = (logs.parent / "client" / "triage-17-198.log").read_text().splitlines()
for kind, word in (("passes from the mark", "leaks "), ("fails both ways", "steady ")):
    (line,) = [s for s in earlier if s.startswith(word)]
    assert sorted_as[kind] == set(json.loads(line.removeprefix(word)))
print(lines[29])
