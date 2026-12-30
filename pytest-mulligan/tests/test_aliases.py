"""Changes through several names can describe one concrete write."""

import sys
from types import ModuleType

import pytest

from mulligan.errors import TrialError
from mulligan.local import local
from mulligan.observe import Watch
from mulligan.trials import _groups, _positions
from mulligan.value import Change, Unavailable

ROW = Change(("global", "test", "row"), ("x",), "1", "2")
OTHER = Change(("global", "test", "other"), ("x",), "1", "2")


@pytest.mark.parametrize(
    "bad", ["0", [[0]], [[0, True]], [[1, 0]], [[0, 0]], [[0, 2]], [[0, 1], [0, 1]]]
)
def test_invalid_shared_writes_have_no_verdict(bad):
    with pytest.raises(TrialError):
        _groups(bad, (ROW, OTHER))


def test_incompatible_changes_and_partial_requests_are_refused():
    with pytest.raises(TrialError):
        _groups([[0, 1]], (ROW, OTHER.reversed()))
    groups = _groups([[0, 1]], (ROW, OTHER))
    assert _positions((OTHER.reversed(), ROW.reversed()), groups) == [[0, 1]]
    with pytest.raises(Unavailable):
        _positions((ROW,), groups)


def test_three_rows_under_three_names(tmp_path):
    (tmp_path / "test_rows.py").write_text("""a = [dict(x=0) for _ in range(3)]
b = a
c = list(a)


def test_edit():
    for row in a:
        row["x"] = 1


def test_contains():
    assert 0 in [row["x"] for row in b]
""")
    with local(tmp_path) as (suite, names):
        result = suite.explain(names[-1], names)
        assert result.verdict == "proved", result.reason
        assert len(result.observed) == len(result.changes) == 9
        assert result.aliases == tuple(
            tuple(f'test_rows.{name}[{i}]["x"]' for name in "abc") for i in range(3)
        )
        assert result.checks == dict.fromkeys(("alone", "after", "undo", "replay"), 5)
        assert result.repair.verdict == "passed"
        assert sum(r.stage == "try undo" for r in result.trials) == 7
        assert sum(r.stage == "try replay" for r in result.trials) == 7
        assert [len(r.edits) for r in result.trials if r.stage == "try undo"] == [
            3,
            3,
            3,
            6,
            6,
            6,
            9,
        ]
        assert suite.failures(names) == (names[1],)


def test_same_value_does_not_make_an_alias(tmp_path):
    (tmp_path / "test_two.py").write_text("""a = {"part": 1, "other": 1}
b = dict(a)


def test_edit():
    a["part"] = a["other"] = b["part"] = 2


def test_read():
    assert b["part"] == 1
""")
    with local(tmp_path) as (suite, names):
        result = suite.explain(names[-1], names)
        assert result.verdict == "proved"
        assert result.aliases == ()
        assert [change.target for change in result.changes] == ['test_two.b["part"]']


def test_alias_group_is_bound_to_the_actual_container(tmp_path, monkeypatch):
    subject = ModuleType("row_table")
    subject.__file__ = str(tmp_path / "table.py")
    monkeypatch.setitem(sys.modules, subject.__name__, subject)
    subject.a = subject.b = []
    watch = Watch(str(tmp_path))
    before = watch.capture().detach()
    subject.a.append(3)
    after = watch.capture()
    undo = [c.reversed() for c in before.changes(after)]
    assert after.aliases(undo) == [[0, 1]]
    watch.intervene(after, undo)
    assert subject.a is subject.b and subject.a == []
    subject.b = list(subject.a)
    again = watch.capture()
    redo = [c.reversed() for c in undo]
    assert again.aliases(redo) == []
    from mulligan.probe import Probe

    probe = Probe(
        {"at": 0, "edit": [c.wire() for c in redo], "files": [], "aliases": [[0, 1]]}
    )
    probe.watch = watch
    with pytest.raises(Unavailable, match="shared"):
        probe.boundary()
    assert subject.a == subject.b == []
