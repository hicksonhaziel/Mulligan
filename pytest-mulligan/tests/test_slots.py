"""An explicitly registered slot needs no attribute hooks or object copying."""

from typing import ClassVar

import pytest

from mulligan import slots
from mulligan.observe import Snapshot
from mulligan.value import Change, Unavailable, encode


class Object:
    __slots__ = ("value",)

    def __init__(self):
        object.__setattr__(self, "value", "before")

    def __getattribute__(self, name):
        raise AssertionError(name)

    def __setattr__(self, name, value):
        raise AssertionError(name)

    @property
    def computed(self):
        raise AssertionError


def read():
    snap = Snapshot()
    slots.capture(snap)
    return snap


def test_only_the_supplied_native_slot_is_read_or_written():
    obj = Object()
    change = Change(("slot", "sample.options", "value"), (), encode("before"), "null")
    with slots.watch(obj, "value", owner="sample.options", labels=["before"]):
        first = read()
        first.apply(change)
        assert list(first.changes(read())) == [change]
        read().apply(change.reversed())
        assert not list(first.changes(read()))
        with pytest.raises(Unavailable, match="unregistered"):
            read().apply(Change(change.slot, (), change.before, encode("secret")))
    assert not read().values


def test_no_lookup_on_an_unsupported_descriptor():
    with (
        pytest.raises(Unavailable, match="slot"),
        slots.watch(Object(), "computed", owner="sample"),
    ):
        pytest.fail("accepted a property")
    with (
        pytest.raises(Unavailable, match="unregistered"),
        slots.watch(Object(), "value", owner="sample"),
    ):
        pytest.fail("accepted a string outside the list")


def test_changed_slot_is_not_a_valid_experiment(monkeypatch):
    class New:
        __slots__ = ("value",)

    obj = Object()
    with slots.watch(obj, "value", owner="sample", labels=["before"]):
        monkeypatch.setattr(Object, "value", New.value)
        with pytest.raises(Unavailable, match="slot"):
            read()


def test_unrecognized_value_is_not_compared():
    class Custom:
        touched: ClassVar = False

        def __eq__(self, other):
            type(self).touched = True
            raise AssertionError

    obj = Object()
    with slots.watch(obj, "value", owner="sample", labels=["before"]):
        object.__setattr__(obj, "value", Custom())
        with pytest.raises(Unavailable, match="unregistered"):
            read()
    assert not Custom.touched


def test_fixed_setup_is_present_in_both_directions():
    from pathlib import Path

    from mulligan.errors import TrialError
    from mulligan.local import local

    example = Path(__file__).resolve().parents[2] / "examples/shared-fixture"
    with local(example) as (suite, names):
        opened, reset, reuse, skipped = names
        unconditional = suite.explain(reuse, (opened, reset, reuse))
        assert unconditional.verdict == "unknown"
        assert unconditional.before == (opened, reset)
        result = suite.explain_after((opened,), reuse, (reset, reuse))
        assert result.given == (opened,) and result.before == (reset,)
        assert result.verdict == "proved", result.reason
        assert all(r.results[0] == "p" for r in result.trials)
        assert [r.results for r in result.trials if r.stage == "undo"] == [
            ("p", "p", "p")
        ] * 5
        assert [len(r.results) for r in result.trials if r.stage == "replay"] == [2] * 5
        [delta] = result.changes
        assert delta.target == "options.connection"
        assert (delta.before, delta.after) == ('"models"', "null")
        assert result.repair.verdict == "passed"
        with pytest.raises(TrialError, match="fixed setup"):
            suite.explain_after((skipped,), reuse, (reset, reuse))
        with pytest.raises(ValueError, match="distinct"):
            suite.explain_after((reset,), reuse, (reset, reuse))
