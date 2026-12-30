"""Check the logs of the clean install: `python3 scripts/check.py`."""

import json
import re
from pathlib import Path

logs = Path(__file__).parent.parent / "logs"


def text(name: str) -> str:
    return (logs / name).read_text()


steps = re.findall(r"^(\S+) rc=(\d+) (\d+)s$", text("build-steps.txt"), re.M)
assert len(steps) == 8 and all(code == "0" for _, code, _ in steps)
print(f"build: {len(steps)} steps, {sum(int(s) for *_, s in steps)} s")

for name in ("first.log", "repeat-install.log", "unseen-image.log"):
    after = text(name).split("tool> rewind ok")[1]
    assert re.search(r"^before\n35$", after, re.M), name
print("first rewind: 3 of 3 gave the file and /etc back")

want = ["pass", "pass", "crash", "pass", "pass"]
for name in ("jobs.log", "repeat-jobs.log", "unseen-jobs-pytest.log"):
    got = re.findall(r"^(pass|crash) .* us$", text(name), re.M)
    assert got == ["pass"] * 5 + want, (name, got)
print("jobs: 3 of 3 runs, five passes from Python, one crash of five from TypeScript")

for name in ("suite.log", "unseen-jobs-pytest.log"):
    log = text(name)
    assert "no failure from the mark: test_shop.py::test_receipt" in log
    assert re.search(r"test_receipt: reproduced\n  after \S+::test_sale\n(?!  after)", log)
print("why: test_sale, 2 of 2")

rows = re.findall(r"^(idle|100 jobs), .*nested_run +(\d+) +tlb_flush +(\d+)", text("flush.log"), re.M)
idle = [row for row in rows if row[0] == "idle"]
busy = [(int(n), int(f)) for kind, n, f in rows if kind != "idle"]
assert len(idle) == len(busy) == 3
assert all(n == f == "0" for _, n, f in idle)
assert text("flush.log").count("done 100 of 100 right") == 3
runs, flushes = (sum(column) for column in zip(*busy, strict=True))
assert all(f > 2 * n for n, f in busy)
print(f"flushes: {flushes} for {runs} nested runs in 300 jobs, {flushes / runs:.2f} each")

# The same after virtax's fix for new images, with no image fetched before the install.
steps = re.findall(r"^(\S+) rc=(\d+) (\d+)s$", text("fixed/build-steps.txt"), re.M)
assert len(steps) == 12 and all(code == "0" for _, code, _ in steps)
for name, count in (("images", 78), ("maker", 13)):
    log = text(f"fixed/{name}-tests.log")
    assert f"ok. {count} passed; 0 failed" in log and "FAILED" not in log
assert "put back: True" in text("fixed/same.log")
first = text("fixed/first.log")
assert "library/alpine:3.22" in first
assert re.search(r"^before\n35$", first.split("tool> rewind ok")[1], re.M)
assert text("fixed/code.log").count("back at the mark, ") == 2
got = re.findall(r"^(pass|crash) .* us$", text("fixed/jobs.log"), re.M)
assert got == ["pass"] * 5 + want
log = text("fixed/pytest.log")
assert "library/python:3.12-slim" in log
assert re.search(r"test_receipt: reproduced\n  after \S+::test_sale\n(?!  after)", log)
scenes = [json.loads(line) for line in text("fixed/scenes.log").splitlines() if line[0] == "{"]
assert len({row["scene"] for row in scenes}) == len(scenes) == 5
assert all(row["ruined"] and row["back"] for row in scenes)
log = text("fixed/long.log")
times = json.loads(re.search(r"^\[.*\]$", log, re.M)[0])
assert len(times) == 1000 and "WRONG" not in log and "jobs 1000 wrong 0 " in log
print("with the fix: 91 tests, a new image, both clients, 5 of 5 disasters, 1,000 returns, 0 wrong")

for name in ("undo.log", "fixed/undo.log"):
    now = text(name)
    assert re.search("^same$", now, re.M) and len(set(re.findall(r"\b[0-9a-f]{64}\b", now))) == 2
print("undo: both programs have their first sums, 2 of 2")
