"""Find a failure-inducing ordered subsequence on independent returns."""

from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from mulligan.errors import TrialError

Tests = tuple[str, ...]
# Each call starts at the same mark, runs the prefix in order, and returns
# True if the victim failed. Infrastructure errors must raise.
Trial = Callable[[Tests, str], bool]


def trial_verdict(victim: str, engine: str, report: object) -> bool:
    """Only a completed trial can report a pytest outcome, including failure."""
    if engine != "pass":
        raise TrialError(f"incomplete trial for {victim}: {engine}")
    if not isinstance(report, dict) or report.get("nodeid") != victim:
        raise TrialError(f"missing or misdirected trial for {victim}")
    status = report.get("outcome")
    if status not in ("passed", "failed", "error"):
        raise TrialError(f"missing verdict for {victim}")
    return bool(status != "passed")


@dataclass(frozen=True)
class Finding:
    reason: str
    before: Tests = ()


def _cuts(tests: Tests, n: int) -> Iterator[tuple[int, int]]:
    for i in range(n):
        yield len(tests) * i // n, len(tests) * (i + 1) // n


def _complements(tests: Tests, n: int) -> Iterator[Tests]:
    for left, right in _cuts(tests, n):
        yield tests[:left] + tests[right:]


def _minimize(tests: Tests, fails: Callable[[Tests], bool]) -> Tests:
    """Both halves already passed. Try smaller removals in original order."""
    n = min(4, len(tests))
    while len(tests) > 1:
        for candidate in _complements(tests, n):
            if fails(candidate):
                tests = candidate
                n = max(2, n - 1)
                break
        else:
            if n == len(tests):
                return tests
            n = min(2 * n, len(tests))
    return tests


def why(victim: str, before: Sequence[str], trial: Trial) -> Finding:
    def fails(tests: Tests) -> bool:
        result = trial(tests, victim)
        if type(result) is not bool:
            raise TypeError("expected the victim's verdict")
        return result

    alone = [fails(()) for _ in range(20)]
    if any(alone):
        return Finding("fails alone" if all(alone) else "race or timing")
    tests = tuple(before)
    if not tests or not fails(tests):
        return Finding("not reproduced")

    with ThreadPoolExecutor(max_workers=2) as pair:
        while len(tests) > 1:
            mid = len(tests) // 2
            left, right = tests[:mid], tests[mid:]
            a, b = pair.map(fails, (left, right))
            if a:
                tests = left
            elif b:
                tests = right
            else:
                tests = _minimize(tests, fails)
                break

    confirms = [(fails(tests), fails(())) for _ in range(5)]
    if not all(failed and not failed_alone for failed, failed_alone in confirms):
        return Finding("unstable confirmation")
    return Finding("reproduced", tests)
