"""An unnamed current directory is different from an unreadable one."""

import os

import pytest

from mulligan.local import local
from mulligan.observe import Snapshot, Watch
from mulligan.value import Change, Unavailable, encode


def test_deleted_cwd_needs_the_same_failure(tmp_path):
    (tmp_path / "test_paths.py").write_text("""import os
import tempfile


def test_write():
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)


def test_read():
    os.getcwd()
""")
    original = os.getcwd()
    with local(tmp_path) as (suite, names):
        proof = suite.explain(names[1], names)
        assert proof.verdict == "proved", proof.reason
        (delta,) = proof.changes
        assert delta.target == "os.getcwd()"
        assert (delta.before, delta.after) == ("present", "unlinked")
        assert proof.checks == dict.fromkeys(("alone", "after", "undo", "replay"), 5)
        assert proof.repair.verdict == "passed"
        assert suite.failures(names) == (names[1],)
    assert os.getcwd() == original
    assert sorted(f.name for f in tmp_path.iterdir()) == ["test_paths.py"]


def test_the_deleted_directory_is_an_observation_not_an_old_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    watch = Watch(str(tmp_path))
    before = watch.capture().detach()
    temp = tmp_path / "temporary"
    temp.mkdir()
    os.chdir(temp)
    temp.rmdir()
    first = os.stat(".")
    assert first.st_nlink == 0
    handle = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
    try:
        here = watch.capture()
        (change,) = list(before.changes(here))
        assert change.after == encode(None)
        watch.intervene(here, [change.reversed()])
        assert os.getcwd() == str(tmp_path)
        watch.intervene(watch.capture(), [change])
        with pytest.raises(FileNotFoundError):
            os.getcwd()
        second = os.stat(".")
        assert second.st_nlink == 0
        assert not os.path.samestat(first, second)
        watch.intervene(watch.capture(), [change.reversed()])
    finally:
        os.close(handle)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("error", [PermissionError, FileNotFoundError])
def test_cannot_infer_an_unlink_from_getcwd_alone(tmp_path, monkeypatch, error):
    from mulligan.ambient import process

    snap = Snapshot()

    def fail():
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(os, "getcwd", fail)
        process(snap, str(tmp_path))
    assert ("cwd", "os", "cwd") in snap.unavailable


def test_refuse_an_unavailable_restore(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    watch = Watch(str(tmp_path))
    missing = tmp_path / "does-not-exist"
    with pytest.raises(Unavailable):
        watch.intervene(
            watch.capture(),
            [
                Change(
                    ("cwd", "os", "cwd"),
                    (),
                    encode(str(tmp_path)),
                    encode(str(missing)),
                )
            ],
        )
    assert os.getcwd() == str(tmp_path)
