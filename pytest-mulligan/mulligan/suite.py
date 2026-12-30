"""A whole pytest suite on one prepared session.

Run it plain first, which is fast, and return to the mark only for the
tests that failed. A test that fails in the suite but not from the mark
was broken by an earlier test or by timing. `why` finds out, and which.
"""

import argparse
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Protocol

from mulligan.client import Machine
from mulligan.engine import Reply
from mulligan.errors import TrialError
from mulligan.why import Finding, trial_verdict, why

# The guest command for Machine.run. The path is the session's socket.
COMMAND = ("/mulligan-agent", "request", "/tmp/session.sock", "{test}")


class Runs(Protocol):
    """Anything that runs one request from the mark, such as an Engine."""

    def request(self, text: str) -> Reply: ...


@dataclass(frozen=True)
class Triage:
    ran: int
    leaks: tuple[str, ...]  # fail in the suite, not from the mark
    steady: tuple[str, ...]  # fail both ways


class Suite:
    """`names` is the collection in /tmp/session.ready, in its order."""

    def __init__(self, engine: Runs, names: Sequence[str]) -> None:
        self._engine = engine
        self._names = tuple(names)
        self._index = {name: n for n, name in enumerate(self._names, 1)}
        if len(self._index) != len(self._names):
            raise ValueError("node IDs repeat")
        self._lock = Lock()  # one guest, so callers take turns

    def _ask(self, tests: Sequence[str], **more: bool) -> Any:
        order = {"tests": [self._index[name] for name in tests], **more}
        with self._lock:
            reply = self._engine.request(json.dumps(order, separators=(",", ":")))
        if reply.outcome != "pass":
            raise TrialError(f"incomplete trial: {reply.outcome}")
        return json.loads(reply.output.rpartition(b"\n")[2])

    def failures(self, tests: Sequence[str]) -> tuple[str, ...]:
        """Run the tests in order without a return. Give the failed ones."""
        if len(set(tests)) != len(tests):
            raise ValueError("a test occurs twice")
        answer = self._ask(tests, bad=True)
        if answer["ran"] != len(tests):
            raise TrialError(f"only {answer['ran']} of {len(tests)} tests ran")
        place = {name: i for i, name in enumerate(tests)}
        bad = tuple(event["nodeid"] for event in answer["bad"])
        at = [place.get(name, -1) for name in bad]
        if at != sorted(set(at)) or -1 in at:
            raise TrialError("failures do not belong to this order")
        return bad

    def fails(self, before: Sequence[str], victim: str) -> bool:
        """Does the victim fail after these tests, from the mark?"""
        (event,) = self._ask((*before, victim), last=True)
        if event["nodeid"] == victim and event["outcome"] == "skipped":
            return False
        return trial_verdict(victim, "pass", event)

    def triage(self, tests: Sequence[str]) -> Triage:
        leaks: list[str] = []
        steady: list[str] = []
        for name in self.failures(tests):
            (steady if self.fails((), name) else leaks).append(name)
        return Triage(len(tests), tuple(leaks), tuple(steady))

    def why(self, victim: str, tests: Sequence[str]) -> Finding:
        """Which tests before the victim in this order make it fail?"""
        tests = tuple(tests)
        return why(victim, tests[: tests.index(victim)], self.fails)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m mulligan.suite",
        description="Run a suite plain, then each failure again from the mark.",
    )
    parser.add_argument("machine")
    parser.add_argument("names", type=Path, help="copy of /tmp/session.ready")
    parser.add_argument("--order", type=Path, help="JSON list of node IDs to run")
    parser.add_argument("--why", metavar="TEST", help="then explain this failure")
    parser.add_argument("--host", default="mulligan-host")
    parser.add_argument("--timeout", type=int, default=1200)
    args = parser.parse_args(argv)
    names = json.loads(args.names.read_text())
    order = json.loads(args.order.read_text()) if args.order else names
    machine = Machine(args.machine, host=args.host)
    with machine.run(COMMAND, timeout=args.timeout) as engine:
        suite = Suite(engine, names)
        begin = time.monotonic()
        found = suite.triage(order)
        took = time.monotonic() - begin
        for test in found.leaks:
            print("no failure from the mark:", test)
        for test in found.steady:
            print("fails both ways:", test)
        bad = len(found.leaks) + len(found.steady)
        print(f"{found.ran} tests, {bad} failed, ", end="")
        print(f"{len(found.leaks)} not from the mark, {took:.1f} s", flush=True)
        if args.why:
            finding = suite.why(args.why, order)
            print(f"{args.why}: {finding.reason}")
            for test in finding.before:
                print("  after", test)


if __name__ == "__main__":
    main()
