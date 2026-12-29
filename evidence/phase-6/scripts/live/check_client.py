"""Check the client trials against the earlier runs of the same tests.

usage: check_client.py LOGS SUITE_LOGS
"""

import json
import sys
from pathlib import Path

from check_forks import returns
from check_suite import plain, spread
from suite import order

logs, suite = map(Path, sys.argv[1:])
names = json.loads((suite / "names.json").read_text())

lines = (logs / "mark.log").read_text().splitlines()
checked = [json.loads(s) for s in lines if s.startswith('{"run"')]
assert [r["run"] for r in checked] == [1, 2]
assert lines.count("unmark ok client") == 1
assert "20 exact replies, unmark acknowledged" in (logs / "run.log").read_text()

lines = (logs / "triage-17-198.log").read_text().splitlines()
said = {s.split(" ", 1)[0]: s.split(" ", 1)[1] for s in lines if " " in s}
asks = [json.loads(s[4:]) for s in lines if s.startswith("ask ")]
assert lines[-1] == "unmarked"
returns(logs / "triage-17-198.log", [len(asks)])

# The plain run in another machine failed the same tests, and a return
# before each test gave the same answer for every one of them.
bad = ("failed", "error")
earlier, _ = plain(suite / "plain-17.json", names, "17")
alone, _ = spread(suite / "spread-17.log", names, "17")
failed = {n for n, (outcome, _) in earlier.items() if outcome in bad}
steady = {n for n in failed if alone[n][0] in bad}
assert set(json.loads(said["steady"])) == steady
assert set(json.loads(said["leaks"])) == failed - steady
assert asks[0][:3] == [len(names), order(names, "17")[-1], {"bad": True}]
assert {a[1] for a in asks[1 : len(failed) + 1]} == failed
total = float(said["triage_s"].split()[0])
print(len(names), "tests plain in", asks[0][3], "s, then", len(failed), "failures")
print(len(failed - steady), "leaks and", len(steady), "steady in", total, "s")

(culprit,) = json.loads(said["before"])
hunt = asks[len(failed) + 1 :]
assert said["why_s"].endswith(" reproduced") and all(a[1] == 198 for a in hunt)
assert [a[0] for a in hunt[:20]] == [1] * 20
assert [a[0] for a in hunt[-10:]] == [2, 1] * 5
print(names[197], "needs", names[culprit - 1], "in", len(hunt), "trials")
for case, left in (("mark", 0), ("run", 1), ("triage", 1), ("retire", 0)):
    audit = (logs / (case + ".after")).read_text().splitlines()
    assert audit[1] == "New host warnings 0"
    assert audit[-1] == f"regions={left} layers={left}"
