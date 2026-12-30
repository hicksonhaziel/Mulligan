"""An earlier failure, an isolated effect, and two ways an answer can be wrong."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

from mulligan.__main__ import main
from mulligan.errors import TrialError
from mulligan.local import local
from mulligan.probe import verdict
from mulligan.proof import prove
from mulligan.trials import Trials
from mulligan.value import digest
from mulligan.why import Finding

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
CASES = EXAMPLES / "leftovers"


def pair(case):
    return tuple(
        f"test_counter.py::test_{case}_{suffix}" for suffix in ("change", "read")
    )


def known(suite, case):
    tests = pair(case)
    return prove(
        suite, tests[-1], tests, Finding("reproduced", tests[:-1]), ["note.txt"]
    )


@pytest.mark.parametrize(
    "case, targets",
    [
        ("class", ['test_counter.Till.rows[0]["tea"]']),
        ("env", ['os.environ["MULLIGAN_TEST_SPECIAL"]']),
        ("cwd", ["os.getcwd()"]),
        ("path", ["sys.path"]),
        ("module", ['sys.modules["mulligan_test_discount"]']),
        ("context", ["test_counter.rate.get()"]),
        ("file", ['files["note.txt"]']),
        ("joint", ['test_counter.flags["tea"]', 'test_counter.flags["bread"]']),
    ],
)
def test_both_directions_and_the_whole_order(case, targets):
    with local(CASES) as (suite, _):
        result = known(suite, case)
    assert result.verdict == "proved", result.reason
    assert [c.target for c in result.changes] == targets
    assert result.checks == {"alone": 5, "after": 5, "undo": 5, "replay": 5}
    assert result.repair.verdict == "passed"
    if case == "class":
        assert len(result.observed) == 2
    if case == "joint":
        assert sum(t.stage == "try replay" for t in result.trials) == 3
    trace = result.trials
    for stage in result.checks:
        trials = [t for t in trace if t.stage == stage]
        assert len(trials) == 5
        expected = trace[0].results[-1] if stage in ("after", "replay") else "p"
        assert all(t.results[-1] == expected for t in trials)


def test_opaque_state_has_no_invented_answer():
    with local(CASES) as (suite, _):
        result = known(suite, "opaque")
    assert result.verdict == "unknown" and not result.changes and not result.repair
    assert any("hidden" in limit for limit in result.limits)


def test_an_unrelated_assertion_is_no_proof():
    with local(CASES) as (suite, _):
        result = known(suite, "wrong")
    assert result.verdict == "unknown" and not result.changes
    undo = next(t for t in result.trials if t.stage == "try undo")
    replay = next(t for t in result.trials if t.stage == "try replay")
    assert undo.results == ("p", "p")
    assert replay.results[0].startswith("f")
    assert result.trials[0].results[-1] != replay.results[0]


def test_successful_undo_can_be_a_bad_repair():
    with local(CASES) as (suite, names):
        order = tuple(n for n in names if "test_repair_" in n)
        result = suite.explain(order[-1], order)
    assert result.verdict == "proved"
    assert result.repair.verdict == "rejected"
    assert result.repair.regressions == (order[1],)


def test_leaky_suite_in_the_command(capsys):
    assert main(["local", str(EXAMPLES / "leaky-suite"), "--prove", "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["backend"] == "process"
    proof = result["proof"]["test_shop.py::test_receipt"]
    assert proof["verdict"] == "proved"
    assert proof["changes"] == [
        dict(kind="global", target='test_shop.prices["tea"]', before="3", after="2")
    ]
    assert proof["repair"]["verdict"] == "passed"


class Scripted:
    _index: ClassVar = {"a": 1, "b": 2}

    def __init__(self, bad):
        self.bad = bad

    def _ask(self, order, inspect):
        result = {
            "ticket": digest(inspect),
            "order": digest([(self._index[n], n) for n in order]),
            "results": ["p"] * len(order),
            "applied": digest(inspect["edit"]),
            "changes": [],
            "limits": [],
            "unreadable": 0,
        }
        result.update(self.bad)
        return result


@pytest.mark.parametrize(
    "bad",
    [
        {"results": ["p"]},
        {"results": ["p", "f"]},
        {"order": digest([(2, "b"), (1, "a")])},
        {"changes": [[[], [], "1", "2"]]},
        {"ticket": "other"},
        {"applied": "other"},
    ],
)
def test_a_bad_experiment_has_no_verdict(bad):
    with pytest.raises(TrialError):
        Trials(Scripted(bad), ()).run("order", ("a", "b"))


class Disturbed(Scripted):
    def __init__(self, problem):
        self.problem = problem
        self.calls = 0
        self.clean_replays = 0
        self.noise = [["global", "example", "unrelated"], [], "0", "1"]
        self.tea = [["global", "example", "tea"], [], "3", "2"]

    def _ask(self, order, inspect):
        self.calls += 1
        edits = inspect["edit"]
        dirty = len(order) == 2
        outcome = "f" + "a" * 64 if dirty else "p"
        delta = []
        if inspect["at"] >= 0:
            delta = [self.noise]
            if dirty:
                delta.append(self.tea)
        if edits:
            if dirty:
                outcome = "p"
            else:
                self.clean_replays += 1
                outcome = "f" + "a" * 64
                if self.problem == "last replay" and self.clean_replays == 6:
                    outcome = "f" + "b" * 64
        if self.problem == "skipped" and not dirty:
            outcome = "s"
        if self.problem == "different order" and self.calls == 1:
            outcome = "e" + "c" * 64
        self.bad = {"results": ["p"] * (len(order) - 1) + [outcome], "changes": delta}
        return super()._ask(order, inspect)


def test_an_effect_with_no_test_is_removed_before_narrowing():
    result = prove(Disturbed("none"), "b", ("a", "b"), Finding("reproduced", ("a",)))
    assert result.verdict == "proved"
    assert result.noise == ("example.unrelated",)
    assert [x.target for x in result.observed] == ["example.tea"]
    assert all("example.unrelated" not in t.edits for t in result.trials)


@pytest.mark.parametrize("problem", ["last replay", "skipped", "different order"])
def test_no_claim_if_confirmation_fails(problem):
    result = prove(Disturbed(problem), "b", ("a", "b"), Finding("reproduced", ("a",)))
    assert result.verdict == "unknown"
    assert not result.changes and result.repair is None
    if problem == "last replay":
        assert result.checks["replay"] == 4


def test_the_search_must_cite_an_ordered_prefix():
    with pytest.raises(ValueError, match="earlier tests"):
        prove(Scripted({}), "a", ("a", "b"), Finding("reproduced", ("b",)))


def test_rendered_addresses_still_belong_to_the_failure_message():
    def report(address):
        message = (
            "assert 2 == 3\n + <built-in method values of dict object at "
            + address
            + ">"
        )
        location = SimpleNamespace(path="test_shop.py", lineno=16, message=message)
        return SimpleNamespace(
            failed=True, when="call", longrepr=SimpleNamespace(reprcrash=location)
        )

    a, b = report("0x123"), report("0x456")
    assert verdict([a]).startswith("f")
    assert verdict([a]) != verdict([b])
    assert verdict([a, b]) == "u"


def test_a_host_can_read_trials_without_the_guest_dependencies():
    subprocess.run(
        [sys.executable, "-S", "-c", "from mulligan import Suite"],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )


def test_unrelated_xfail_must_keep_its_reason_and_error(tmp_path):
    (tmp_path / "test_order.py").write_text(
        """
import pytest

price = 3

def test_sale():
    global price
    price = 2

def test_receipt():
    assert price == 3

@pytest.mark.xfail(raises=ValueError, reason="not supported")
def test_expected():
    raise ValueError("same")

@pytest.mark.xfail(raises=ValueError, reason="not supported")
def test_other_error():
    raise ValueError(str(price))

@pytest.mark.xfail(reason="not supported")
def test_surprise_pass():
    pass
"""
    )
    with local(tmp_path) as (s, names):
        sale, receipt, same, changed, surprise = names
        for other, expected in (
            (same, "passed"),
            (changed, "rejected"),
            (surprise, "unknown"),
        ):
            result = prove(
                s, receipt, (sale, receipt, other), Finding("reproduced", (sale,))
            )
            assert result.repair.verdict == expected
            if other == changed:
                assert result.repair.regressions == (changed,)
        # An expected failure can never satisfy a pass or a failure control.
        assert (
            prove(s, same, (sale, same), Finding("reproduced", (sale,))).verdict
            == "unknown"
        )


def test_expected_failure_includes_the_reason():
    passed = SimpleNamespace(passed=True, failed=False, skipped=False)
    failure = SimpleNamespace(path="suite.py", lineno=1, message="declared")
    call = SimpleNamespace(
        skipped=True,
        when="call",
        wasxfail="one",
        longrepr=SimpleNamespace(reprcrash=failure),
    )
    old = verdict([passed, call, passed])
    assert old.startswith("x")
    call.wasxfail = "two"
    assert verdict([passed, call, passed]) != old
    call.longrepr = None
    assert verdict([passed, call, passed]) == "u"


def test_timing_drift_before_real_cleanup_is_no_evidence_against_it():
    from mulligan.proof import assess_repair

    evidence = EXAMPLES.parent / "evidence"
    names = json.loads((evidence / "phase-6/logs/suite/names.json").read_text())
    _, run, _ = map(
        json.loads,
        (evidence / "causes/logs/seed/result.jsonl").read_text().splitlines(),
    )
    order = tuple(names[n - 1] for n in run["order"])
    entries = run["proof"]["trials"]
    original = tuple(entries[0]["results"])
    changed = tuple(entries[-1]["results"])
    assert original[285].startswith("f") and changed[285] == "p"
    assert original[23] != changed[23]
    assert changed[23][0] == original[23][0] == "f"
    decision = assess_repair(order, order[285], order[284], original, changed)
    assert decision.verdict == "unknown"
    assert decision.earlier == (order[23],)
    assert not decision.regressions
    assert "before" in decision.reason


def test_the_edit_boundary_includes_the_test_that_just_ended():
    from mulligan.proof import assess_repair

    order = ("baseline", "sale", "receipt", "next")
    failure = "f" + "1" * 64
    original = ("p", "p", failure, "p")
    for index in (0, 1, 3):
        current = ["p"] * 4
        current[index] = failure
        decision = assess_repair(order, "receipt", "sale", original, tuple(current))
        if index < 2:
            assert decision.verdict == "unknown" and decision.earlier == (order[index],)
            assert not decision.regressions
        else:
            assert decision.verdict == "rejected" and decision.regressions == ("next",)
            assert not decision.earlier
    with pytest.raises(ValueError):
        assess_repair(order, "receipt", "next", original, original)
    with pytest.raises(ValueError):
        assess_repair(order, "receipt", "sale", original, original[:-1])
