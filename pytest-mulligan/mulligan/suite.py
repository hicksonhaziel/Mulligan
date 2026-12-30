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
from mulligan.orders import compact, permutation
from mulligan.proof import Explanation, prove
from mulligan.trials import Trials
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


class _Skipped(Exception):
    pass


class Suite:
    """`names` is the collection in /tmp/session.ready, in its order."""

    def __init__(self, engine: Runs, names: Sequence[str]) -> None:
        self._engine = engine
        self._names = tuple(names)
        self._index = {name: n for n, name in enumerate(self._names, 1)}
        if len(self._index) != len(self._names):
            raise ValueError("node IDs repeat")
        self._seed: int | None = None
        self._jobs = 0
        self._lock = Lock()  # one guest, so callers take turns

    def shuffled(self, seed: int) -> tuple[str, ...]:
        """Shuffle all items and remember this seed for long orders."""
        indexes = permutation(len(self._names), seed)
        with self._lock:
            self._seed = seed
        return tuple(self._names[n - 1] for n in indexes)

    @property
    def jobs(self) -> int:
        """Number of requests answered, including controls and search trials."""
        with self._lock:
            return self._jobs

    def _ask(self, tests: Sequence[str], **more: object) -> Any:
        if not tests or any(name not in self._index for name in tests):
            raise ValueError("expected collected tests")
        indices = [self._index[name] for name in tests]
        text = json.dumps({"tests": indices, **more}, separators=(",", ":"))
        if len(text) > 60000:
            with self._lock:
                seed = self._seed
            frame = compact(indices, len(self._names), seed)
            text = json.dumps({"tests": frame, **more}, separators=(",", ":"))
            if len(text) > 60000:
                raise ValueError("order exceeds the notebook command area")
        with self._lock:
            reply = self._engine.request(text)
            self._jobs += 1
        if reply.outcome != "pass":
            raise TrialError(f"incomplete trial: {reply.outcome}")
        try:
            return json.loads(reply.output.rpartition(b"\n")[2])
        except (ValueError, RecursionError) as exc:
            raise TrialError("incomplete trial verdict") from exc

    def _matches(self, event: Any, name: str) -> bool:
        return (
            isinstance(event, dict)
            and event.get("nodeid") == name
            and type(event.get("index")) is int
            and event["index"] == self._index[name]
        )

    def failures(self, tests: Sequence[str]) -> tuple[str, ...]:
        """Run the tests in order without a return. Give the failed ones."""
        if len(set(tests)) != len(tests):
            raise ValueError("a test occurs twice")
        answer = self._ask(tests, bad=True)
        if (
            not isinstance(answer, dict)
            or type(answer.get("ran")) is not int
            or not isinstance(answer.get("bad"), list)
        ):
            raise TrialError("malformed order verdict")
        if answer["ran"] != len(tests):
            raise TrialError(f"only {answer['ran']} of {len(tests)} tests ran")
        place = {name: i for i, name in enumerate(tests)}
        bad: list[str] = []
        for event in answer["bad"]:
            name = event.get("nodeid") if isinstance(event, dict) else None
            if (
                not isinstance(name, str)
                or name not in place
                or not self._matches(event, name)
                or event.get("outcome") not in ("failed", "error")
                or (bad and place[name] <= place[bad[-1]])
            ):
                raise TrialError("failures do not belong to this order")
            bad.append(name)
        return tuple(bad)

    def _victim(self, before: Sequence[str], victim: str) -> dict[str, Any]:
        answer = self._ask((*before, victim), last=True)
        if (
            not isinstance(answer, list)
            or len(answer) != 1
            or not self._matches(answer[0], victim)
        ):
            raise TrialError(f"missing or misdirected trial for {victim}")
        event: dict[str, Any] = answer[0]
        return event

    def fails(self, before: Sequence[str], victim: str) -> bool:
        """Does the victim fail after these tests, from the mark?"""
        event = self._victim(before, victim)
        if event.get("outcome") == "skipped":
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

        def trial(before: tuple[str, ...], name: str) -> bool:
            event = self._victim(before, name)
            if event.get("outcome") == "skipped":
                raise _Skipped
            return trial_verdict(name, "pass", event)

        try:
            return why(victim, tests[: tests.index(victim)], trial)
        except _Skipped:
            return Finding("victim skipped")

    def explain(
        self, victim: str, tests: Sequence[str], *, files: Sequence[str] = ()
    ) -> Explanation:
        """Narrow the order, then test restoring and replaying the same change."""
        return prove(self, victim, tests, self.why(victim, tests), files)

    def explain_after(
        self,
        given: Sequence[str],
        victim: str,
        tests: Sequence[str],
        *,
        files: Sequence[str] = (),
    ) -> Explanation:
        """Keep a passing setup before every order, including clean replays.

        The explanation applies to the suffix `tests` given that setup.
        No test may appear in both. Every trial still starts at the mark.
        """
        setup, order = tuple(given), tuple(tests)
        if not setup or len(set(setup + order)) != len(setup) + len(order):
            raise ValueError("expected a nonempty setup and distinct tests")
        if any(n not in self._index for n in setup + order):
            raise ValueError("expected collected tests")

        def fails(before: tuple[str, ...], name: str) -> bool:
            # An ordinary last-only verdict cannot certify the fixed setup.
            trial = Trials(self, (), setup).run("search", (*before, name))
            if trial.last == "p":
                return False
            if trial.last[0] in ("e", "f"):
                return True
            raise _Skipped

        try:
            finding = why(victim, order[: order.index(victim)], fails)
        except _Skipped:
            finding = Finding("victim skipped or unavailable")
        return prove(self, victim, order, finding, files, given=setup)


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
