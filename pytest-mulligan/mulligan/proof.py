"""Narrow an observed change and test both directions on independent returns."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import TYPE_CHECKING

from mulligan.trials import Changes, Difference, Receipt, Result, Trials, describe
from mulligan.value import Unavailable
from mulligan.why import Finding, Tests

if TYPE_CHECKING:
    from mulligan.suite import Suite

REPETITIONS = 5
BUDGET = 128


@dataclass(frozen=True)
class Repair:
    after: str
    verdict: str
    regressions: Tests = ()
    reason: str = ""
    earlier: Tests = ()


def assess_repair(
    order: Tests, victim: str, after: str, original: Tests, current: Tests
) -> Repair:
    """Compare two complete runs of one order, with an edit after one item."""
    position = order.index(victim)
    end = order.index(after) + 1
    if end > position or len(order) != len(set(order)):
        raise ValueError("expected a unique order with the edit before the victim")
    if len(original) != len(order) or len(current) != len(order):
        raise ValueError("expected one result per test")
    # Each edit takes effect between items. A different earlier outcome
    # already makes the two runs incomparable, even if the victim passes.
    earlier = tuple(
        name
        for name, old, new in zip(
            order[:end], original[:end], current[:end], strict=True
        )
        if old != new
    )
    if earlier:
        return Repair(
            after,
            "unknown",
            reason="a verdict changed before the cleanup",
            earlier=earlier,
        )
    others = tuple(
        name
        for name, old, new in zip(order, original, current, strict=True)
        if name != victim and old != new
    )
    if current[position] != "p" or others:
        return Repair(
            after,
            "rejected",
            others,
            "victim failed to pass or another verdict changed",
        )
    if "u" in original:
        return Repair(
            after, "unknown", reason="an unrelated verdict cannot be compared"
        )
    return Repair(after, "passed")


@dataclass(frozen=True)
class Explanation:
    verdict: str
    reason: str
    before: Tests
    changes: tuple[Difference, ...]
    observed: tuple[Difference, ...]
    noise: tuple[str, ...]
    unreadable: int
    limits: tuple[str, ...]
    checks: dict[str, int]
    repair: Repair | None
    trials: tuple[Receipt, ...]
    given: Tests = ()
    aliases: tuple[Tests, ...] = ()


def _undo(changes: Changes) -> Changes:
    return tuple(c.reversed() for c in changes)


class _Search:
    def __init__(self, trials: Trials, order: Tests, victim: str, before: Tests):
        self.jobs = trials
        self.order = order
        self.victim = victim
        self.before = before
        self.short = (*before, victim)
        self.pos = order.index(victim)
        self.observed: Changes = ()
        self.aliases: tuple[Changes, ...] = ()
        self.noise: set[str] = set()
        self.checks = dict.fromkeys(("alone", "after", "undo", "replay"), 0)
        self.baseline: Tests = ()
        self.failure = ""
        self.blocked: set[str] = set()

    def measure(self) -> None:
        # A failure in the short order must match the one in the full
        # order. The baseline runs without any state inspection.
        self.baseline = self.jobs.run("order", self.order).results
        self.failure = self.baseline[self.pos]
        if self.failure[0] not in ("e", "f"):
            raise Unavailable("no single identifiable failure in the original order")
        unobserved = self.jobs.run("short", self.short)
        if unobserved.last != self.failure or unobserved.results[:-1] != ("p",) * len(
            self.before
        ):
            raise Unavailable("the shortened order had a different outcome or failure")
        for _ in range(2):
            clean = self.jobs.run("noise", (self.victim,), 0)
            if clean.last != "p":
                raise Unavailable("victim did not pass from the mark")
            self.noise.update(c.target for c in clean.changes)
        first, second = [self.dirty("observe") for _ in range(2)]
        left, right = first.changes, second.changes
        for group in set(first.aliases) ^ set(second.aliases):
            self.noise.update(c.target for c in group)
        self.noise.update(c.target for c in set(left) ^ set(right))
        self.observed = tuple(c for c in left if c.target not in self.noise)
        self.aliases = tuple(
            group for group in first.aliases if all(c in self.observed for c in group)
        )
        if not self.observed:
            raise Unavailable("no stable readable change")

    def dirty(self, stage: str) -> Result:
        trial = self.jobs.run(stage, self.short, len(self.before))
        if trial.results[:-1] != ("p",) * len(self.before):
            raise Unavailable("an earlier test did not pass")
        if trial.last != self.failure:
            raise Unavailable("the shortened order had a different outcome or failure")
        return trial

    def restores(self, stage: str, edits: Changes) -> bool:
        answer = self.jobs.run(
            stage, self.short, len(self.before), _undo(edits), aliases=self.aliases
        )
        return answer.results == ("p",) * len(self.short)

    def reproduces(self, stage: str, edits: Changes) -> bool:
        answer = self.jobs.run(stage, (self.victim,), 0, edits, aliases=self.aliases)
        return answer.last == self.failure

    def choose(self) -> Changes:
        # A successful undo need not be sufficient for replay. Try sets
        # in increasing size, including joint causes and nonmonotone ones.
        attempts = 0
        # A single write may reach several observed names. Search by
        # independent writes, but always ask for every effect by name.
        shared = {c: g for g in self.aliases for c in g}
        groups = [
            shared.get(c, (c,))
            for c in self.observed
            if c not in shared or shared[c][0] == c
        ]
        for size in range(1, len(groups) + 1):
            for chosen in combinations(groups, size):
                edits = tuple(c for group in chosen for c in group)
                if attempts == BUDGET:
                    raise Unavailable("subset search budget exhausted")
                attempts += 1
                try:
                    if self.restores("try undo", edits) and self.reproduces(
                        "try replay", edits
                    ):
                        return edits
                except Unavailable as exc:
                    self.blocked.add(str(exc))
        raise Unavailable("no tested change worked in both directions")

    def confirm(self, edits: Changes) -> None:
        for _ in range(REPETITIONS):
            if self.jobs.run("alone", (self.victim,)).last != "p":
                raise Unavailable("clean confirmation changed")
            self.checks["alone"] += 1
            again = self.dirty("after")
            if any(g not in again.aliases for g in self.aliases if g[0] in edits):
                raise Unavailable("the shared write did not repeat")
            if any(c not in again.changes for c in edits):
                raise Unavailable("the measured change did not repeat")
            self.checks["after"] += 1
            if not self.restores("undo", edits):
                raise Unavailable("undo did not consistently restore a pass")
            self.checks["undo"] += 1
            if not self.reproduces("replay", edits):
                raise Unavailable("replay did not consistently reproduce the failure")
            self.checks["replay"] += 1

    def repair(self, edits: Changes) -> Repair:
        after = self.before[-1]
        at = self.order.index(after) + 1
        try:
            run = self.jobs.run(
                "repair", self.order, at, _undo(edits), aliases=self.aliases
            )
        except Unavailable as exc:
            return Repair(after, "unknown", reason=str(exc))
        return assess_repair(self.order, self.victim, after, self.baseline, run.results)

    def explain(self, finding: Finding) -> Explanation:
        repair = None
        proved: Changes = ()
        try:
            if finding.reason != "reproduced" or not self.before:
                raise Unavailable(finding.reason)
            self.measure()
            selected = self.choose()
            self.confirm(selected)
            proved = selected
            repair = self.repair(selected)
            reason = (
                "restoring the change passes and replaying it reproduces the failure"
            )
        except Unavailable as exc:
            reason = str(exc)
        return Explanation(
            "proved" if proved else "unknown",
            reason,
            self.before,
            describe(proved),
            describe(self.observed),
            tuple(sorted(self.noise)),
            self.jobs.unreadable,
            tuple(sorted(self.jobs.limits | self.blocked)),
            self.checks,
            repair,
            tuple(self.jobs.history),
            self.jobs.given,
            tuple(tuple(c.target for c in group) for group in self.aliases),
        )


def prove(
    suite: "Suite",
    victim: str,
    tests: Sequence[str],
    finding: Finding,
    paths: Sequence[str] = (),
    *,
    given: Tests = (),
) -> Explanation:
    order = tuple(tests)
    if len(set(given + order)) != len(given) + len(order):
        raise ValueError("a test occurs twice")
    earlier = order[: order.index(victim)]
    if tuple(n for n in earlier if n in finding.before) != finding.before:
        raise ValueError("expected earlier tests in their original order")
    return _Search(Trials(suite, paths, given), order, victim, finding.before).explain(
        finding
    )
