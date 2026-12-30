"""The suite on a real pytest session. A new process stands in for a return."""

import contextlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mulligan.engine import Reply
from mulligan.suite import Suite, main

root = Path(__file__).resolve().parents[2]
CASES = """
import pytest
state = []
def test_leaves(): state.append(1)
def test_quiet(): print("x" * 300000)
def test_victim(): assert not state
def test_broken(): assert False
def test_skips(): pytest.skip()
@pytest.fixture
def clean(): assert not state
def test_setup(clean): pass
"""


class Fresh:
    def __init__(self, folder):
        (folder / "cases.py").write_text(CASES)
        self.folder, self.calls = folder, 0

    def request(self, text):
        self.calls += 1
        where = self.folder / str(self.calls)
        where.mkdir()
        command = "-m pytest -q -p mulligan.plugin -p no:cacheprovider"
        proc = subprocess.Popen(
            [
                sys.executable,
                *command.split(),
                "--mulligan-listen",
                str(where / "s.sock"),
                "cases.py",
            ],
            cwd=self.folder,
            env=dict(
                os.environ,
                PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                PYTHONPATH=str(root / "pytest-mulligan"),
            ),
            stdout=subprocess.DEVNULL,
        )
        end = time.monotonic() + 10
        while not (where / "s.ready").exists():
            assert proc.poll() is None and time.monotonic() < end
            time.sleep(0.01)
        self.names = json.loads((where / "s.ready").read_text())
        with socket.socket(socket.AF_UNIX) as peer:
            peer.connect(str(where / "s.sock"))
            peer.sendall(text.encode())
            peer.shutdown(socket.SHUT_WR)
            output = peer.makefile("rb").read()
        assert proc.wait(10) == 0
        return Reply("pass", max(0, len(output) - 262144), output[-262144:], 1)


def names(*short):
    return [f"cases.py::test_{name}" for name in short]


ALL = names("leaves", "quiet", "victim", "broken", "skips", "setup")


def test_triage_then_why(tmp_path):
    engine = Fresh(tmp_path)
    suite = Suite(engine, ALL)
    found = suite.triage(ALL)
    assert engine.names == ALL
    assert found.ran == 6
    assert list(found.leaks) == names("victim", "setup")
    assert list(found.steady) == names("broken")
    assert engine.calls == 1 + 3
    # In an order without the leak only the broken test is left.
    calm = names("victim", "setup", "broken", "leaves")
    assert suite.triage(calm).leaks == ()


def test_why_names_the_test_before(tmp_path):
    suite = Suite(Fresh(tmp_path), ALL)
    finding = suite.why(ALL[2], ALL)
    assert finding.reason == "reproduced"
    assert list(finding.before) == names("leaves")


class Canned:
    def __init__(self, answer, outcome="pass"):
        self.answer, self.outcome = answer, outcome

    def request(self, text):
        return Reply(self.outcome, 0, b"\n" + json.dumps(self.answer).encode(), 1)


def event(name):
    return {
        "index": ALL.index(name) + 1 if name in ALL else 0,
        "nodeid": name,
        "outcome": "failed",
    }


@pytest.mark.parametrize(
    "answer, outcome, reason",
    [
        ({"ran": 5, "bad": []}, "pass", "only 5 of 6"),
        ({"ran": 6, "bad": [event("other")]}, "pass", "do not belong"),
        ({"ran": 6, "bad": [event(ALL[3]), event(ALL[2])]}, "pass", "do not belong"),
        ({"ran": 6, "bad": []}, "timeout", "incomplete trial: timeout"),
    ],
)
def test_a_wrong_answer_is_no_verdict(answer, outcome, reason):
    with pytest.raises(RuntimeError, match=reason):
        Suite(Canned(answer, outcome), ALL).triage(ALL)


def test_a_test_may_occur_once():
    with pytest.raises(ValueError):
        Suite(Canned({}), ALL).failures([ALL[0], ALL[0]])


def test_command(tmp_path, monkeypatch, capsys):
    engine = Fresh(tmp_path)
    asked = []

    def run(machine, command, timeout):
        asked.append((machine.id, command[-1], timeout))
        return contextlib.nullcontext(engine)

    monkeypatch.setattr("mulligan.suite.Machine.run", run)
    (tmp_path / "names").write_text(json.dumps(ALL))
    main(["mch_1", str(tmp_path / "names"), "--why", ALL[2]])
    assert asked == [("mch_1", "{test}", 1200)]
    lines = capsys.readouterr().out.splitlines()
    assert lines[:3] == [
        f"no failure from the mark: {ALL[2]}",
        f"no failure from the mark: {ALL[5]}",
        f"fails both ways: {ALL[3]}",
    ]
    assert lines[3].startswith("6 tests, 3 failed, 2 not from the mark, ")
    assert lines[4:] == [f"{ALL[2]}: reproduced", f"  after {ALL[0]}"]


def test_the_victim_is_not_its_own_suspect():
    class Passes:
        def request(self, text):
            tests = json.loads(text)["tests"]
            asked.append(tests)
            answer = [
                {"index": tests[-1], "nodeid": ALL[tests[-1] - 1], "outcome": "passed"}
            ]
            return Reply("pass", 0, b"\n" + json.dumps(answer).encode(), 1)

    asked = []
    finding = Suite(Passes(), ALL).why(ALL[2], ALL)
    assert finding.before == ()
    assert all(tests.count(3) == 1 for tests in asked)
    assert [1, 2, 3] in asked


def test_a_skip_from_the_mark_is_no_failure():
    answer = [{"index": 5, "nodeid": ALL[4], "outcome": "skipped"}]
    assert Suite(Canned(answer), ALL).fails((), ALL[4]) is False
    assert Suite(Canned(answer), ALL).why(ALL[4], ALL).reason == "victim skipped"
    # A skip of some other test is still a wrong answer.
    with pytest.raises(RuntimeError, match="misdirected"):
        Suite(Canned(answer), ALL).fails((), ALL[3])


def test_the_listener_is_private(tmp_path):
    Fresh(tmp_path).request('{"tests":[2],"last":true}')
    assert (tmp_path / "1" / "s.sock").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    "bad",
    [
        [{**event(ALL[0]), "index": True}],
        [event(ALL[0]), event(ALL[0])],
        [{**event(ALL[1]), "index": 1}],
        [{**event(ALL[1]), "outcome": "passed"}],
        None,
        [{}],
        ["x"],
    ],
)
def test_a_false_failure_never_becomes_a_leak(bad):
    with pytest.raises(RuntimeError, match=r"malformed|do not belong"):
        Suite(Canned({"ran": len(ALL), "bad": bad}), ALL).triage(ALL)


def test_a_cut_verdict_is_an_infrastructure_error():
    class Cut:
        def request(self, text):
            return Reply("pass", 5, b'nid":"test"}]', 1)

    with pytest.raises(RuntimeError, match="incomplete trial verdict"):
        Suite(Cut(), ALL).fails((), ALL[0])
