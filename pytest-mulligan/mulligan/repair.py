"""Compare a candidate source edit with the same unedited collection."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from mulligan.edit import plan
from mulligan.proof import REPETITIONS, Explanation
from mulligan.trials import Receipt, Trials
from mulligan.value import Unavailable, digest

if TYPE_CHECKING:
    from mulligan.suite import Suite


@dataclass(frozen=True)
class Comparison:
    verdict: str
    reason: str
    mode: str
    value: int | None
    original: str
    candidate: str
    diff: str
    fixed: int
    regressions: tuple[str, ...]
    trials: tuple[Receipt, ...]


def compare(
    suite: "Suite",
    root: Path,
    tests: Sequence[str],
    victim: str,
    proof: Explanation,
    mode: str,
    value: int | None = None,
) -> Comparison:
    """Try a bounded edit in a disposable copy, never modify the caller's tree."""
    order = tuple(tests)
    if (
        proof.verdict != "proved"
        or proof.given
        or len(proof.trials) < 2
        or victim not in order
        or len(order) != len(set(order))
        or any(name not in suite._index for name in order)
        or len(proof.trials[0].results) != len(order)
        or len(proof.trials[1].results) != 2
        or len(proof.before) != 1
        or len(proof.changes) != 1
        or proof.before[0] not in order
        or proof.changes[0].kind != "global"
        or not re.fullmatch("-?[0-9]+", proof.changes[0].before)
        or not re.fullmatch("-?[0-9]+", proof.changes[0].after)
        or proof.trials[0].order != digest([(suite._index[n], n) for n in order])
    ):
        raise Unavailable(
            "need a proved single integer dictionary change in this order"
        )
    subject = proof.before[0]
    baseline = proof.trials[0].results
    position = order.index(victim)
    if (
        order.index(subject) >= position
        or baseline[position][0] not in "fe"
        or "u" in baseline
        or proof.trials[1].results[-1] != baseline[position]
        or proof.trials[1].order
        != digest([(suite._index[n], n) for n in (subject, victim)])
    ):
        raise Unavailable("cannot identify the original failure")
    change = proof.changes[0]
    patch = plan(root, subject, change.target, mode, value)
    jobs = Trials(suite, ())
    metadata = {
        "mode": mode,
        "value": value,
        "target": change.target,
        "subject": suite._index[subject],
        "collection": digest(suite._names),
        "original": patch.fingerprint(False),
    }

    def one(apply: bool) -> tuple[str, ...]:
        spec = {**metadata, "apply": apply, "expected": patch.fingerprint(apply)}
        return jobs.run(
            "candidate" if apply else "original", order, review=spec
        ).results

    changed: set[str] = set()
    fixed = 0
    previous = None
    verdict = "unknown"
    reason = ""
    try:
        for _ in range(REPETITIONS):
            if one(False) != baseline:
                raise Unavailable("the unedited control changed verdicts")
            result = one(True)
            if "u" in result or (previous is not None and result != previous):
                raise Unavailable("candidate verdicts changed or cannot be compared")
            previous = result
            fixed += int(result[position] == "p")
            changed.update(
                n
                for n, a, b in zip(order, baseline, result, strict=True)
                if n != victim and a != b
            )
        if changed:
            verdict, reason = "rejected", "another test changed verdict"
        elif fixed != REPETITIONS:
            verdict, reason = "rejected", "the victim did not pass"
        else:
            verdict, reason = "passed", "only the intended failure changed to a pass"
    except Unavailable as exc:
        reason = str(exc)

    return Comparison(
        verdict,
        reason,
        mode,
        value,
        patch.fingerprint(False),
        patch.fingerprint(True),
        patch.diff(),
        fixed,
        tuple(n for n in order if n in changed),
        tuple(jobs.history),
    )
