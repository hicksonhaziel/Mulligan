"""Read a real module and apply one measured difference in both directions."""

import contextvars
import os
import sys
from types import ModuleType
from typing import ClassVar

import pytest

from mulligan.observe import Watch
from mulligan.value import ABSENT, Change, Unavailable, decode, encode, parts


@pytest.fixture
def subject(tmp_path, monkeypatch):
    module = ModuleType("example")
    module.__file__ = str(tmp_path / "example.py")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


def cycle(watch, action):
    a = watch.capture().detach()
    assert not list(a.changes(watch.capture()))
    action()
    b = watch.capture()
    changes = list(a.changes(b))
    assert changes
    assert changes == [Change.read(c.wire()) for c in changes]
    watch.intervene(b, [c.reversed() for c in changes])
    clean = watch.capture()
    assert list(a.changes(clean)) == []
    watch.intervene(clean, changes)
    assert list(b.changes(watch.capture())) == []
    return {c.target for c in changes}


def test_data_changes_at_the_leaf(subject, tmp_path):
    class Cart:
        prices: ClassVar = {"list": [{"tea": 3, "cake": 8}]}
        active = True

    Cart.__module__ = "example"
    subject.Cart = Cart
    subject.counts = [1, 2]
    subject.coupons = {"r"}
    subject.rate = 1
    subject.pair = ("abc", 2)
    subject.delete_me = None
    watch = Watch(str(tmp_path))

    def change():
        Cart.prices["list"][0]["tea"] = 2
        Cart.active = 1  # compares equal to True in Python
        subject.counts.append(3)
        subject.coupons.add("a")
        subject.rate = 1.0
        subject.pair = (b"abc", 2)
        del subject.delete_me
        subject.new = "hello"

    assert cycle(watch, change) == {
        'example.Cart.prices["list"][0]["tea"]',
        "example.Cart.active",
        "example.coupons",
        "example.counts",
        "example.rate",
        "example.pair",
        "example.delete_me",
        "example.new",
    }


def test_calls_no_project_hooks(subject, tmp_path, monkeypatch):
    calls = []

    def hook(*args):
        calls.append("called")
        return 1

    class Meta(type):
        __hash__ = __eq__ = __getattribute__ = hook

    class Opaque(metaclass=Meta):
        __hash__ = __eq__ = __getattribute__ = __repr__ = hook
        __copy__ = __deepcopy__ = __reduce__ = __iter__ = __len__ = hook

    class Trap:
        amount = property(hook)
        __getattr__ = hook

    Trap.__module__ = "example"
    subject.Opaque = Opaque
    subject.Trap = Trap
    subject.obj = Opaque()
    subject.mapping = {subject.obj: "x"}
    subject.custom = [subject.obj]
    subject.__getattr__ = hook
    subject.cycle = []
    subject.cycle.append(subject.cycle)
    subject.token = "private"
    calls.clear()
    watch = Watch(str(tmp_path))
    a = watch.capture().detach()
    b = watch.capture()
    assert list(a.changes(b)) == []
    assert calls == []
    blocked = {s[-1] for s in a.unavailable}
    assert {"obj", "mapping", "amount", "custom", "cycle", "token"} <= blocked
    assert '"private"' not in a.values.values()


def test_import_cache_environment_path_and_context(subject, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", sys.path[:])
    sub = tmp_path / "sub"
    sub.mkdir()
    monkeypatch.setenv("EXAMPLE", "before")
    key = "mulligan_test_example"
    monkeypatch.setitem(sys.modules, key, None)
    monkeypatch.delitem(sys.modules, key)
    var = contextvars.ContextVar("rate", default=2)
    subject.rate = var
    watch = Watch(str(tmp_path))

    def change():
        p = ModuleType(key)
        p.__path__ = [str(sub)]
        sys.modules[key] = p
        os.environ["EXAMPLE"] = "after"
        sys.path.insert(0, str(sub))
        var.set(3)
        os.chdir(sub)

    assert contextvars.Context().run(cycle, watch, change) == {
        'sys.modules["mulligan_test_example"]',
        'os.environ["EXAMPLE"]',
        "os.getcwd()",
        "sys.path",
        "example.rate.get()",
    }
    assert sys.modules[key].__path__ == [str(sub)]


def test_a_shared_container_cannot_be_changed_at_one_alias(subject, tmp_path):
    subject.a = subject.b = [3]
    watch = Watch(str(tmp_path))
    a = watch.capture().detach()
    subject.a[0] = 2
    b = watch.capture()
    changes = list(a.changes(b))
    assert len(changes) == 2
    with pytest.raises(Unavailable, match="more or less"):
        watch.intervene(b, [changes[0].reversed()])


def test_an_intervening_value_refuses_the_edit(subject, tmp_path):
    subject.rates = {"tea": 3}
    watch = Watch(str(tmp_path))
    a = watch.capture().detach()
    subject.rates["tea"] = 2
    b = watch.capture()
    (change,) = a.changes(b)
    subject.rates["tea"] = 1
    with pytest.raises(Unavailable, match="changed before"):
        watch.intervene(b, [change.reversed()])
    assert subject.rates["tea"] == 1


def test_watched_files(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "b").write_bytes(b"before")
    (tmp_path / "c").write_bytes(b"delete")
    watch = Watch(str(tmp_path), ("d/a", "b", "c"))
    before = (tmp_path / "b").stat().st_atime_ns
    watch.capture()
    assert before == (tmp_path / "b").stat().st_atime_ns

    def change():
        (tmp_path / "d/a").write_bytes(b"x")
        (tmp_path / "b").write_bytes(b"2")
        (tmp_path / "c").unlink()

    assert cycle(watch, change) == {'files["d/a"]', 'files["b"]', 'files["c"]'}
    assert (tmp_path / "b").read_bytes() == b"2"


def test_file_boundaries(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d/f").write_bytes(b"file")
    (tmp_path / "link").symlink_to(tmp_path / "d", target_is_directory=True)
    (tmp_path / "a").symlink_to(tmp_path / "d/f")
    (tmp_path / "b").hardlink_to(tmp_path / "d/f")
    (tmp_path / "large").write_bytes(bytes(4097))
    os.mkfifo(tmp_path / "fifo")
    names = ("a", "b", "link/f", "/absolute", "../escape", "fifo", "large")
    snap = Watch(str(tmp_path), names).capture()
    assert all(("file", "files", n) in snap.unavailable for n in names)
    with pytest.raises(Unavailable, match="selected"):
        snap.apply(Change(("file", "files", "other"), (), "", encode(b"oops")))


def test_absence_order_and_type_matter():
    assert decode(encode(ABSENT)) is ABSENT
    values = [False, 0, 0.0, -0.0, True, 1, "1", b"1", None, ABSENT, (1,), [1], {1}]
    assert len({encode(x) for x in values}) == len(values)
    a, b = encode({"x": 2, "y": 1}), encode({"y": 1, "x": 2})
    (change,) = parts(("global", "example", "a"), a, b)
    assert change.trail == ()
    for raw in ("[1]", '{"type":true}', "NaN", '"" extra'):
        with pytest.raises(Unavailable):
            decode(raw)
