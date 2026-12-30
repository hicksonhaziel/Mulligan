"""A fork per trial exercises the same protocol without a VM."""

import json
from pathlib import Path

import pytest

from mulligan.__main__ import main
from mulligan.errors import MachineLost
from mulligan.local import local


def test_process_control(tmp_path, capsys):
    (tmp_path / "test_a.py").write_text("""
from pathlib import Path
state = []
data = Path(__file__).with_name("data")
def test_spill():
    state.append(2)
    data.write_text("2")
def test_victim():
    assert data.read_text() == "3" and not state
def test_file():
    assert Path("data").read_text() == "3"
""")
    (tmp_path / "data").write_text("3")
    assert main(["local", str(tmp_path), "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["backend"] == "process"
    assert len(result["leaks"]) == 2
    assert len(result["why"]) == 2
    for answer in result["why"].values():
        assert answer == {"reason": "reproduced", "before": ["test_a.py::test_spill"]}
    assert (tmp_path / "data").read_text() == "3"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data", "test_a.py"]


def test_command_can_run_the_published_example(capsys):
    directory = Path(__file__).resolve().parents[2] / "examples" / "leaky-suite"
    assert main(["local", str(directory)]) == 1
    out = capsys.readouterr().out
    assert "Process control" in out and "after  test_shop.py::test_sale" in out


def test_order_error_tears_down_without_a_verdict(tmp_path, capsys):
    (tmp_path / "test_no.py").write_text("def test_ok(): pass")
    empty = tmp_path / "empty"
    empty.write_text("[]")
    assert main(["local", str(tmp_path), "--order", str(empty)]) == 2
    out, err = capsys.readouterr()
    assert not out and "nonempty order" in err


@pytest.mark.parametrize(
    "source",
    [
        "raise RuntimeError('collection broke')",
        "def test_bad(): import os; os._exit(2)",
        "def test_bad(): import os; os._exit(0)",
        "def test_bad(): import time; time.sleep(10)",
        """import pytest
@pytest.fixture(scope="session",autouse=True)
def boom():
    yield
    assert False
def test_ok(): pass
""",
    ],
)
def test_no_verdict_on_a_broken_process(tmp_path, source):
    (tmp_path / "test_bad.py").write_text(source)
    with pytest.raises(MachineLost), local(tmp_path, timeout=2) as (suite, names):
        suite.triage(names)
