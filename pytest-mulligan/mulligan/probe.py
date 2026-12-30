"""Guest observation at a boundary in the ordinary pytest protocol."""

import json
import os
from collections.abc import Sequence
from typing import Any

import pytest

from mulligan.observe import Snapshot, Watch
from mulligan.value import Change, Unavailable, digest


def verdict(reports: Sequence[pytest.TestReport]) -> str:
    """Only an unambiguous failure can be matched to a second failure."""
    if any(hasattr(r, "wasxfail") for r in reports):
        # Preserve an expected call failure when checking the rest of
        # the order. It may never count as a clean pass or a reproduction.
        if len(reports) == 3:
            setup, call, teardown = reports
            location = getattr(call.longrepr, "reprcrash", None)
            reason = getattr(call, "wasxfail", None)
            if (
                setup.passed
                and teardown.passed
                and call.skipped
                and type(reason) is str
                and location is not None
                and not hasattr(setup, "wasxfail")
                and not hasattr(teardown, "wasxfail")
            ):
                return "x" + digest(
                    [
                        call.when,
                        location.path,
                        location.lineno,
                        location.message,
                        reason,
                    ]
                )
        return "u"
    bad = [r for r in reports if r.failed]
    if len(bad) == 1:
        report = bad[0]
        location = getattr(report.longrepr, "reprcrash", None)
        if location is not None:
            fields = [report.when, location.path, location.lineno, location.message]
            kind = "f" if report.when == "call" else "e"
            return kind + digest(fields)
    if bad:
        return "u"  # multiple failures or no crash location
    if any(r.skipped for r in reports):
        return "s"
    return "p" if len(reports) == 3 and all(r.passed for r in reports) else "u"


class Probe:
    """Observe once, after exactly 'at' completed tests, before the next."""

    def __init__(self, spec: dict[str, Any]):
        self.at = spec["at"]
        self.ticket = digest(spec)
        self.edits = [Change.read(row) for row in spec["edit"]]
        self.watch = Watch(os.getcwd(), tuple(spec["files"]))
        self.order: list[tuple[int, str]] = []
        self.results: list[str] = []
        self.delta: list[Change] = []
        self.aliases: list[list[int]] = []
        self.expected = spec.get("aliases", [])
        self.limits: list[str] = []
        self.unreadable = 0
        self.applied: list[Change] = []
        self.base = spec.get("base", 0)
        self.start: Snapshot | None = None

    def boundary(self) -> None:
        if self.at >= 0 and len(self.results) == self.base:
            # Run any fixed setup before measuring, including in the
            # clean controls. Keep pytest's actual next item throughout.
            self.start = self.watch.capture().detach()
        if len(self.results) != self.at or self.start is None:
            return
        here = self.watch.capture()
        self.delta = list(self.start.changes(here))
        self.aliases = here.aliases(self.delta)
        blocked = self.start.unavailable | here.unavailable
        self.unreadable = len(blocked)
        # The observer can meet thousands of objects in a large suite.
        # Preserve the reasons. Never ship a dump of the interpreter.
        examples: dict[str, str] = {}
        detail: list[str] = []
        for slot, reason in blocked.items():
            if reason != "private name":
                label = Change(slot, (), "", "").target
                message = f"{label}: {reason}"
                examples.setdefault(reason, message)
                if len(detail) < 32:
                    detail.append(message)
        self.limits = list(dict.fromkeys([*examples.values(), *detail]))
        if self.edits:
            if self.at > self.base and any(
                e.reversed() not in self.delta for e in self.edits
            ):
                raise Unavailable("the earlier tests left a different change")
            if here.aliases(self.edits) != self.expected:
                raise Unavailable("shared storage differs from the observation")
            self.watch.intervene(here, self.edits)
            self.applied = self.edits

    def report(self, n: int, nodeid: str, reports: Sequence[pytest.TestReport]) -> None:
        self.order.append((n, nodeid))
        self.results.append(verdict(reports))

    def finish(self) -> bytes:
        data = {
            "ticket": self.ticket,
            "order": digest(self.order),
            "results": self.results,
            "changes": [change.wire() for change in self.delta],
            "aliases": self.aliases,
            "applied": digest([change.wire() for change in self.applied]),
            "unreadable": self.unreadable,
            "limits": self.limits,
        }
        result = json.dumps(data, separators=(",", ":")).encode()
        if len(result) > 240000:
            raise Unavailable("observations exceed the reply limit")
        return b"\n" + result
