"""Host checks and public receipts for observed pytest orders."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from mulligan.errors import TrialError
from mulligan.value import ABSENT, Change, Unavailable, decode, digest

if TYPE_CHECKING:
    from mulligan.suite import Suite

Changes = tuple[Change, ...]


@dataclass(frozen=True)
class Result:
    results: tuple[str, ...]
    changes: Changes
    aliases: tuple[Changes, ...] = ()

    @property
    def last(self) -> str:
        return self.results[-1]


@dataclass(frozen=True)
class Difference:
    kind: str
    target: str
    before: str
    after: str


def _display(kind: str, encoded: str) -> str:
    data = decode(encoded)
    if data is ABSENT:
        return "absent"
    if kind == "cwd" and data is None:
        return "unlinked"
    if kind == "module" and data is not None:
        return "package search path"
    if kind == "slot" and type(data) is str:
        # Only fixture-declared public labels reach the slot observer.
        return json.dumps(data)
    if kind == "setting" and data in ("on", "off"):
        return str(data)
    if kind in ("env", "cwd", "file", "sys", "setting"):
        return "present"
    if data is None or type(data) in (bool, int, float):
        return encoded
    return f"<{type(data).__name__}>"


def describe(changes: Changes) -> tuple[Difference, ...]:
    return tuple(
        Difference(
            c.slot[0],
            c.target,
            _display(c.slot[0], c.before),
            _display(c.slot[0], c.after),
        )
        for c in changes
    )


@dataclass(frozen=True)
class Receipt:
    stage: str
    order: str
    results: tuple[str, ...]
    edits: tuple[str, ...]
    refused: str = ""


def _groups(frame: Any, changes: Changes) -> tuple[Changes, ...]:
    if type(frame) is not list:
        raise TrialError("expected a list of shared writes")
    seen: set[int] = set()
    groups = []
    for indices in frame:
        if (
            type(indices) is not list
            or len(indices) < 2
            or not all(type(i) is int and 0 <= i < len(changes) for i in indices)
            or indices != sorted(set(indices))
            or seen.intersection(indices)
        ):
            raise TrialError("ambiguous shared write")
        seen.update(indices)
        group = tuple(changes[i] for i in indices)
        if len({(c.before, c.after) for c in group}) != 1:
            raise TrialError("shared writes have different values")
        groups.append(group)
    return tuple(groups)


def _positions(edits: Changes, aliases: tuple[Changes, ...]) -> list[list[int]]:
    positions = {(c.slot, c.trail): i for i, c in enumerate(edits)}
    wanted = []
    for group in aliases:
        cells = [(c.slot, c.trail) for c in group]
        matches = [positions[k] for k in cells if k in positions]
        if matches:
            if len(matches) != len(group):
                raise Unavailable("cannot apply a partial shared write")
            wanted.append(sorted(matches))
    return sorted(wanted)


class Trials:
    def __init__(
        self, suite: "Suite", paths: Sequence[str], given: tuple[str, ...] = ()
    ):
        self.suite = suite
        self.given = given
        self.paths = tuple(paths)
        self.history: list[Receipt] = []
        self.limits: set[str] = set()
        self.unreadable = 0

    def run(
        self,
        stage: str,
        order: Sequence[str],
        at: int = -1,
        edits: Changes = (),
        *,
        review: dict[str, Any] | None = None,
        aliases: tuple[Changes, ...] = (),
    ) -> Result:
        if at >= len(order) or at < -1 or (at == -1 and edits):
            raise ValueError("expected a boundary before a collected test")
        changes = [c.wire() for c in edits]
        base = len(self.given)
        order = self.given + tuple(order)
        spec = {
            "at": at + base if at >= 0 else -1,
            "edit": changes,
            "files": self.paths,
        }
        if base:
            spec["base"] = base
        if groups := _positions(edits, aliases):
            spec["aliases"] = groups
        if review is not None:
            if at != -1 or edits or base or self.paths:
                raise ValueError("cannot combine source and state edits")
            spec["review"] = review
        if len(json.dumps(spec)) > 50000:
            raise Unavailable("intervention exceeds the request limit")
        reply = self.suite._ask(order, inspect=spec)
        expected = digest([(self.suite._index[n], n) for n in order])
        targets = tuple(c.target for c in edits)
        if type(reply) is not dict or reply.get("ticket") != digest(spec):
            raise TrialError("misdirected observation")
        if "refused" in reply and type(reply["refused"]) is str and reply["refused"]:
            self.history.append(Receipt(stage, expected, (), targets, reply["refused"]))
            raise Unavailable(reply["refused"])
        statuses = reply.get("results")
        limits = reply.get("limits")
        if (
            reply.get("order") != expected
            or reply.get("applied") != digest(changes)
            or type(statuses) is not list
            or len(statuses) != len(order)
            or not all(
                type(s) is str and re.fullmatch("[psu]|[efx][a-f0-9]{64}", s)
                for s in statuses
            )
            or type(reply.get("changes")) is not list
            or type(reply.get("unreadable")) is not int
            or reply["unreadable"] < 0
            or type(limits) is not list
            or not all(type(x) is str for x in limits)
        ):
            raise TrialError("incomplete or misdirected observed order")
        try:
            delta = tuple(Change.read(row) for row in reply["changes"])
        except Unavailable as exc:
            raise TrialError("invalid observed value") from exc
        locations = {(c.slot, c.trail) for c in delta}
        if len(locations) != len(delta) or (at < 0 and delta):
            raise TrialError("ambiguous observations")
        if at > 0 and any(c.reversed() not in delta for c in edits):
            raise TrialError("recorded edit does not match the observation")
        self.limits.update(limits)
        self.unreadable = max(self.unreadable, reply["unreadable"])
        self.history.append(Receipt(stage, expected, tuple(statuses), targets))
        if statuses[:base] != ["p"] * base:
            raise TrialError("a test in the fixed setup did not pass")
        return Result(
            tuple(statuses[base:]), delta, _groups(reply.get("aliases", []), delta)
        )
