"""The short way through a suite: plain once, then only its failures again.

`triage.py ID SEED VICTIM` runs one shuffled order in the marked guest,
sorts its failures and asks `why` about one of them.
"""

import json
import sys
import time
from pathlib import Path

from mulligan.client import Machine
from mulligan.suite import COMMAND, Suite
from suite import order

id, seed, victim = sys.argv[1:]
names = json.loads(Path("names.json").read_text())
tests = [names[n - 1] for n in order(names, seed)]


class Timed(Suite):
    def _ask(self, asked, **more):
        begin = time.monotonic()
        answer = super()._ask(asked, **more)
        took = round(time.monotonic() - begin, 2)
        row = [len(asked), self._index[asked[-1]], more, took]
        print("ask", json.dumps(row), flush=True)
        return answer


with Machine(id, host=Path.cwd() / "mulligan-host").run(COMMAND, timeout=1200) as run:
    suite = Timed(run, names)
    begin = time.monotonic()
    found = suite.triage(tests)
    print("triage_s", round(time.monotonic() - begin, 1), "ran", found.ran)
    for kind in ("leaks", "steady"):
        got = sorted(names.index(name) + 1 for name in getattr(found, kind))
        print(kind, json.dumps(got), flush=True)
    begin = time.monotonic()
    finding = suite.why(names[int(victim) - 1], tests)
    print("why_s", round(time.monotonic() - begin, 1), finding.reason)
    print("before", json.dumps([names.index(n) + 1 for n in finding.before]))
print("unmarked")
