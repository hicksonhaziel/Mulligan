"""One operator-selected order for the lifetime of a tool connection."""

import argparse
import json
import secrets
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import asdict
from typing import Any, TextIO

from mulligan.__main__ import prepare, selected
from mulligan.proof import Explanation
from mulligan.repair import compare
from mulligan.suite import Suite
from mulligan.value import Unavailable, digest

Report = dict[str, Any]


class Refused(Exception):
    """Fixed public instructions for a caller. Never include a guest message."""


def _label(text: str) -> str:
    # A test ID can contain arbitrary parameter text. Index by position.
    visible = "".join(c if c.isprintable() else "?" for c in text)
    return visible if len(visible) <= 160 else visible[:157] + "..."


class Review:
    def __init__(self, args: argparse.Namespace, record: TextIO | None) -> None:
        self.args = args
        self.record = record
        self.stack = ExitStack()
        self.closed = False
        self.failed = False
        self.suite: Suite | None = None
        self.batch = secrets.token_hex(8)
        self.order: tuple[str, ...] = ()
        self.index: dict[str, int] = {}
        self.key = ""
        self.failures: set[str] = set()
        self.proofs: dict[str, Explanation] = {}

    def close(self) -> None:
        self.closed = True
        self.stack.close()

    def _answer(self, status: str, report: Report, **evidence: object) -> Report:
        answer = {
            "backend": "process" if self.args.command == "local" else "virtax",
            "batch": self.batch,
            "order": self.key,
            "jobs": self.suite.jobs if self.suite else 0,
            "status": status,
            "report": report,
        }
        if self.record:
            print(
                json.dumps({"answer": answer, **evidence}), file=self.record, flush=True
            )
        return answer

    def _names(self, names: Sequence[str]) -> list[Report]:
        return [{"test": self.index[x], "label": _label(x)} for x in names[:32]]

    def _run(self) -> Report:
        if self.suite is None:
            self.suite, names = self.stack.enter_context(prepare(self.args))
            self.order = selected(self.suite, names, self.args)
            self.index = {n: i for i, n in enumerate(self.order, 1)}
            self.key = digest([(self.suite._index[n], n) for n in self.order])
        self.proofs.clear()
        triage = self.suite.triage(self.order)
        self.failures = set(triage.leaks + triage.steady)
        return self._answer(
            "failures" if self.failures else "no_failures",
            {
                "ran": triage.ran,
                "failed": len(self.failures),
                "did_not_fail_alone": self._names(triage.leaks),
                "also_failed_alone": self._names(triage.steady),
                "omitted": max(0, len(triage.leaks) - 32)
                + max(0, len(triage.steady) - 32),
            },
            names=self.suite._names,
            order=self.order,
            triage=asdict(triage),
        )

    def call(self, action: str, arguments: Report) -> Report:
        if self.closed or self.failed:
            raise Refused("Session ended. Launch a new server.")
        if action == "finish":
            self.close()
            return self._answer("closed", {})
        if action == "run_suite":
            return self._run()
        if self.suite is None:
            raise Refused("Call run_suite first.")
        number = arguments["test"]
        if (
            not 1 <= number <= len(self.order)
            or self.order[number - 1] not in self.failures
        ):
            raise Refused("Choose a failed test number from run_suite.")
        name = self.order[number - 1]
        if action == "explain_failure":
            proof = self.suite.explain(name, self.order, files=self.args.file)
            self.proofs[name] = proof
            return self._answer(
                proof.verdict,
                {
                    "test": number,
                    "reason": _label(proof.reason),
                    "before": self._names(proof.before),
                    "predecessors": len(proof.before),
                    "changes": [asdict(x) for x in proof.changes],
                    "checks": proof.checks,
                    "boundary_cleanup": proof.repair.verdict if proof.repair else None,
                },
                proof=asdict(proof),
            )
        if name not in self.proofs:
            raise Refused("Call explain_failure for this test first.")
        proof = self.proofs[name]
        if action == "list_changes":
            return self._answer(
                proof.verdict,
                {
                    "test": number,
                    "observed": [asdict(x) for x in proof.observed[:32]],
                    "omitted": max(0, len(proof.observed) - 32),
                    "proved": [asdict(x) for x in proof.changes],
                    "aliases": proof.aliases,
                    "noise": len(proof.noise),
                    "unreadable": proof.unreadable,
                    "limits": [_label(x) for x in proof.limits[:32]],
                },
            )
        if action != "try_patch":
            raise Refused("Unknown tool.")
        try:
            result = compare(
                self.suite,
                self.args.directory,
                self.order,
                name,
                proof,
                arguments["mode"],
                arguments["value"],
            )
        except Unavailable as exc:
            raise Refused(
                "Need one proved integer key and a supported plain test."
            ) from exc
        out = asdict(result)
        receipts = out.pop("trials")
        if not self.args.include_patch:
            out.pop("diff")
        out["test"] = number
        out["regressions"] = self._names(result.regressions)
        out["other_changes"] = len(result.regressions)
        out["pairs"] = sum(
            bool(a["results"]) and bool(b["results"])
            for a, b in zip(receipts[::2], receipts[1::2], strict=False)
        )
        return self._answer(out.pop("verdict"), out, trials=receipts)
