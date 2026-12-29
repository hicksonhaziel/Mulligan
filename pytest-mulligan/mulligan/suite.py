"""A whole pytest suite on one prepared session.

Run it plain first, which is fast, and return to the mark only for the
tests that failed. A test that fails in the suite and passes from the
mark depends on an earlier one. `why` finds which.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from threading import Lock

from mulligan.why import Finding, trial_verdict, why

# The guest command for Machine.run. The path is the session's socket.
COMMAND = ("/mulligan-agent", "request", "/tmp/session.sock", "{test}")


@dataclass(frozen=True)
class Triage:
    ran: int
    leaks: tuple[str, ...]  # fail in the suite, not from the mark
    steady: tuple[str, ...]  # fail both ways


class Suite:
    """`names` is the collection in /tmp/session.ready, in its order."""

    def __init__(self, engine, names: Sequence[str]):
        self._engine = engine
        self._names = tuple(names)
        self._index = {name: n for n, name in enumerate(self._names, 1)}
        if len(self._index) != len(self._names):
            raise ValueError("node IDs repeat")
        self._lock = Lock()  # one guest, so callers take turns

    def _ask(self, tests, **more):
        order = {"tests": [self._index[name] for name in tests], **more}
        with self._lock:
            reply = self._engine.request(json.dumps(order, separators=(",", ":")))
        if reply.outcome != "pass":
            raise RuntimeError(f"incomplete trial: {reply.outcome}")
        return json.loads(reply.output.rpartition(b"\n")[2])

    def failures(self, tests: Sequence[str]) -> tuple[str, ...]:
        """Run the tests in order without a return. Give the failed ones."""
        if len(set(tests)) != len(tests):
            raise ValueError("a test occurs twice")
        answer = self._ask(tests, bad=True)
        if answer["ran"] != len(tests):
            raise RuntimeError(f"only {answer['ran']} of {len(tests)} tests ran")
        place = {name: i for i, name in enumerate(tests)}
        bad = tuple(event["nodeid"] for event in answer["bad"])
        at = [place.get(name, -1) for name in bad]
        if at != sorted(set(at)) or -1 in at:
            raise RuntimeError("failures do not belong to this order")
        return bad

    def fails(self, before: Sequence[str], victim: str) -> bool:
        """Does the victim fail after these tests, from the mark?"""
        (event,) = self._ask((*before, victim), last=True)
        if event["nodeid"] == victim and event["outcome"] == "skipped":
            return False
        return trial_verdict(victim, "pass", event)

    def triage(self, tests: Sequence[str]) -> Triage:
        leaks, steady = [], []
        for name in self.failures(tests):
            (steady if self.fails((), name) else leaks).append(name)
        return Triage(len(tests), tuple(leaks), tuple(steady))

    def why(self, victim: str, tests: Sequence[str]) -> Finding:
        """Which tests before the victim in this order make it fail?"""
        tests = tuple(tests)
        return why(victim, tests[: tests.index(victim)], self.fails)
