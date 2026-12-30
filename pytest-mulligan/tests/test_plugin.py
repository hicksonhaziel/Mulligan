"""Exercise pytest in another interpreter, including its own JUnit writer."""

import os
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as XML

SUITE = """
import os, sqlite3, pytest
from pathlib import Path

parent=os.getpid()
journal=Path(__file__).with_name("events")
def event(s):
    with journal.open("a") as f:
        print(s,file=f)

event("import")
@pytest.fixture(scope="session")
def ready():
    assert os.getpid()==parent
    event("setup")
    with sqlite3.connect("seed/db") as db:
        db.execute("create table rows(n integer)")
    yield []
    assert os.getpid()==parent
    event("teardown")

@pytest.mark.parametrize("n",range(1,101))
def test_one(ready,n):
    assert os.getpid()!=parent
    assert not ready
    ready.append(n)
    event(str(n))
    with sqlite3.connect("db") as db:
        rows = db.execute("select * from rows").fetchall()
        assert (Path("left").exists(), rows) == (False, [])
        if n==12:
            Path("left").touch()
            db.execute("insert into rows values (12)")
    print("item",n)
"""

SKIP = """
from mulligan import plugin
real=plugin._workspace
def workspace(tree,root,index):
    if index==13:
        return root/"12"
    return real(tree,root,index)
plugin._workspace=workspace
"""
SWAP = """
from mulligan import plugin
real=plugin._fork
def swapped(item,index,cwd):
    if index==12:
        swapped.previous=real(item,index,cwd)
        return swapped.previous
    if index==13:
        return swapped.previous
    return real(item,index,cwd)
plugin._fork=swapped
"""


def invoke(tmp_path, mutation="", *args):
    (tmp_path / "seed").mkdir()
    (tmp_path / "conftest.py").write_text(mutation)
    (tmp_path / "test_guest.py").write_text(SUITE)
    env = dict(
        os.environ,
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONPATH=str(Path(__file__).resolve().parents[1]),
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "mulligan.plugin",
            "--mulligan-fork",
            "--mulligan-tree",
            "seed",
            "-q",
            "--junitxml=out.xml",
            *args,
        ],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=90,
        check=False,
    )
    events = (tmp_path / "events").read_text().splitlines()
    assert events[:2] == ["import", "setup"] and events[-1] == "teardown", result.stdout
    assert events.count("teardown") == 1
    return result, events[2:-1], XML.parse(tmp_path / "out.xml").findall(".//testcase")


def test_full_suite(tmp_path):
    result, events, cases = invoke(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "PytestRemovedIn10Warning" not in result.stdout, result.stdout
    assert events == [str(i) for i in range(1, 101)]
    assert [item.get("name") for item in cases] == [f"test_one[{i}]" for i in events]
    print(
        "100 isolated items, single import, session setup and teardown, 100 JUnit cases"
    )


def test_skip_one_return(tmp_path):
    result, events, cases = invoke(tmp_path, SKIP, "-x")
    assert result.returncode == 1 and events[-1] == "13", result.stdout
    assert len(cases) == 13
    assert "(True, [(12,)])" in cases[-1].find("failure").text
    print("omitted return leaked both file and SQLite row to item 13, -x stopped")


def test_swap_packets(tmp_path):
    result, events, cases = invoke(tmp_path, SWAP)
    assert result.returncode == 4, result.stdout
    assert "misdirected report for item 13" in result.stdout
    assert len(cases) == 12 and events[-1] == "12"
    print("item 12 report rejected for item 13 before JUnit")


def test_static_dependencies_are_opened_on_the_active_session(tmp_path):
    (tmp_path / "test_deps.py").write_text("""
import os
import pytest
from pathlib import Path
parent = os.getpid()
def log(line):
    with Path("steps").open("a") as f:
        print(line,file=f)
@pytest.fixture(scope="session")
def cheaper(request):
    assert request.scope == "session" and isinstance(request.node,pytest.Session)
    assert os.getpid()==parent
    log("outer")
    yield 3
    log("close outer")
@pytest.fixture(scope="session")
def ready(cheaper,request):
    assert request.scope == "session" and isinstance(request.node,pytest.Session)
    assert os.getpid()==parent
    log("inner")
    yield cheaper
    log("close inner")
def test_first(ready): assert ready==3
def test_next(ready): assert ready==3
""")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "mulligan.plugin",
            "--mulligan-fork",
            "-W",
            "error::pytest.PytestDeprecationWarning",
            "-q",
        ],
        cwd=tmp_path,
        env=dict(
            os.environ,
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONPATH=str(Path(__file__).resolve().parents[1]),
        ),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stdout
    assert (tmp_path / "steps").read_text().splitlines() == [
        "outer",
        "inner",
        "close inner",
        "close outer",
    ]
