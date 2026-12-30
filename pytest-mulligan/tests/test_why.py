from threading import Barrier
from unittest.mock import patch

import pytest

from mulligan.why import Finding, trial_verdict, why

ORDER = tuple(f"test_{i}" for i in range(500))
VICTIM = "victim"


def simulate(*polluters):
    calls = []
    paired = Barrier(2, timeout=5)

    def trial(before, victim):
        assert victim == VICTIM
        calls.append(before)
        if len(calls) in (22, 23):
            paired.wait()
        return tuple(t for t in before if t in polluters) == polluters

    result = why(VICTIM, ORDER, trial)
    assert calls[:20] == [()] * 20
    assert calls[20] == ORDER
    assert calls[-10:] == [result.before, ()] * 5
    print(
        f"{len(polluters)} planted, returned {len(result.before)}, trials={len(calls)}"
    )
    return result


def test_single():
    assert simulate("test_403") == Finding("reproduced", ("test_403",))


def test_joint_pollution_requires_complements():
    want = Finding("reproduced", ("test_13", "test_403"))
    assert simulate(*want.before) == want
    with patch("mulligan.why._complements", return_value=()):
        assert simulate(*want.before) != want


def test_timing():
    results = iter([True, False] * 10)

    def race(prefix, _):
        assert prefix == ()
        return next(results)

    assert why(VICTIM, ORDER, race) == Finding("race or timing")
    assert next(results, None) is None


def test_no_suspect():
    assert why(VICTIM, ORDER, lambda *_: False) == Finding("not reproduced")
    assert why(VICTIM, ORDER, lambda *_: True) == Finding("fails alone")
    with pytest.raises(TypeError):
        why(VICTIM, ORDER, lambda *_: None)


def test_confirmation_is_required():
    answers = iter([False] * 20 + [True] + [True, False] * 4 + [False, False])
    result = why(VICTIM, ["suspect"], lambda *_: next(answers))
    assert result == Finding("unstable confirmation")


@pytest.mark.parametrize(
    "engine", ["scratch-full", "timeout", "crash", "parked", "exit-1"]
)
def test_infrastructure_never_implicates_a_test(engine):
    def trial(before, victim):
        return trial_verdict(
            victim,
            engine if before else "pass",
            {
                "nodeid": victim,
                "outcome": "failed" if before else "passed",
            },
        )

    with pytest.raises(RuntimeError, match="incomplete trial"):
        why(VICTIM, ORDER, trial)


def test_only_the_requested_victim_counts():
    for bad in (
        None,
        {},
        {"nodeid": "another", "outcome": "failed"},
        {"nodeid": VICTIM, "outcome": "skipped"},
    ):
        with pytest.raises(RuntimeError):
            trial_verdict(VICTIM, "pass", bad)
    for outcome in ("passed", "failed", "error"):
        assert trial_verdict(
            VICTIM, "pass", {"nodeid": VICTIM, "outcome": outcome}
        ) == (outcome != "passed")
