"""Check the published logs of Phase 7: `python3 scripts/check.py logs`.

`python3 scripts/check.py fixed rerun` checks the shorter set that ran again
on the commit with the hosted fixes.
"""

import json
import re
import sys
from pathlib import Path

logs = Path(sys.argv[1])
rerun = sys.argv[2:] == ["rerun"]
assert rerun or len(sys.argv) == 2, "expected: check.py DIR [rerun]"


def rows(name):
    text = (logs / name).read_text()
    return [json.loads(x) for x in text.splitlines() if x.startswith("{")], text


# What has to notice each mistake, with and without --prove. None: nobody.
PROVE = {
    "page": r"restore: .* page \d+|RAM page \d+",
    "hot": r"RAM page \d+",
    "register": "restoring processor 0",
    "msr": "checking processor 0",
    "queue": r"queue \d+: expected",
    "tlb": None,
    "still": "TSC",
    "offset": "TSC",
    "wall": r"wall clock|RAM page \d+|missing frozen page",
    "clean": None,
}
PLAIN = PROVE | {"page": r"restore: .* page \d+", "hot": r"restore: retained page \d+"}

for name, wanted in (("faults-prove.log", PROVE), ("faults-plain.log", PLAIN)):
    found, _ = rows(name)
    assert [r["case"] for r in found] == list(wanted)
    for row in found:
        log = "\n".join(row["log"])
        planted = "PLANTED" in log
        assert planted == (row["case"] != "clean"), row
        why = wanted[row["case"]]
        if why is None:
            assert (row["noticed"], row["jobs_answered"]) == (None, 30), row
        else:
            assert row["noticed"], row
            # The clocks are armed last, after the answer is out. The
            # machine stops there and never runs the next job.
            late = row["case"] in ("still", "offset")
            assert row["jobs_answered"] == row["planted_at"] - (not late), row
            assert re.search(why, log), row
        print(name, row["case"], "->", re.findall(r"error=(.*)", log) or "nobody")

if not rerun:
    ((scratch,), _) = rows("faults-scratch.log")
    (clean, refused, accepted), _ = rows("faults-other.log")
    assert "PLANTED" in "".join(scratch["log"])
    assert scratch["jobs_answered"] == 4 and "disk hash" in scratch["noticed"]
    assert (clean["jobs_answered"], clean["noticed"], clean["log"]) == (5, None, [])
    assert refused["jobs_answered"] == 5 and "stale or incomplete" in refused["noticed"]
    assert accepted["jobs_answered"] == 6 and "got the reply of '5'" in accepted["noticed"]
    print("other: scratch block, old number, both controls as expected")

RUNS = (
    ("long-prove", 10000, "steady", 20),
    ("long-plain", 10000, "waves", 0),
    ("long-waves", 1016, "waves", 4),
)
for name, count, pattern, every in RUNS[: 1 if rerun else None]:
    samples, text = rows(name + ".log")
    assert f"jobs {count} wrong 0" in text and "unmarked" in text
    assert "WRONG" not in text
    raw = (logs / (name + ".raw")).read_text()
    raw = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    done = re.findall(r"job=(\d+) full=(\w+) kept=(\d+) released=(\d+)", raw)
    assert [int(d[0]) for d in done] == list(range(1, count + 1))
    for n, (_, full, kept, released) in enumerate(done, 1):
        assert (full == "true") == bool(every and n % every == 0)
        big = n % 100 == 0 if pattern == "steady" else 1 <= n % 500 <= 8
        assert not big or int(kept) + int(released) > 32768, (name, n)
    proofs = sum(d[1] == "true" for d in done)
    kept = [int(d[2]) for d in done]
    assert max(kept) <= 32768
    first, last = samples[0], samples[-1]
    print(
        name, count, "returns,", proofs, "full proofs, kept", min(kept), "to", max(kept)
    )
    print("  after", first["after"], first["monitor"], first["storage"])
    print("  after", last["after"], last["monitor"], last["storage"])

found, text = rows("scenes.log")
assert len(found) == 100 and all(r["ruined"] and r["back"] for r in found)
assert "WRONG" not in text and "wrong 0 unmarked" in text
raw = re.sub(r"\x1b\[[0-9;]*m", "", (logs / "scenes.raw").read_text())
assert len(re.findall(r"full=true", raw)) == 200
print("scenes: 100 ruined and back, 200 full proofs")

if not rerun:
    (clean, faulty), _ = rows("faults-flush.log")
    assert (clean["jobs"], clean["planted"]) == (1000, 0)
    assert (faulty["jobs"], faulty["planted"]) == (1000, 1000)
    for row in (clean, faulty):
        assert (row["jobs_with_stale_pages"], row["other"]) == (0, []), row
    print("flush: left out 1,000 times, no stale page read")
