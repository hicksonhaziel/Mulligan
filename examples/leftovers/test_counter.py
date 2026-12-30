"""Known orders for a disposable directory. Each pair has its own cause."""

import contextvars
import os
import sys
from pathlib import Path
from typing import ClassVar

import pytest


class Till:
    rows: ClassVar = [{"tea": 3, "coffee": 4}]


def test_class_change():
    Till.rows[0]["tea"] -= 1
    Till.rows[0]["coffee"] += 1  # a real change the victim ignores


def test_class_read():
    assert Till.rows[0]["tea"] == 3


def test_env_change():
    os.environ["MULLIGAN_TEST_SPECIAL"] = "sale"


def test_env_read():
    assert "MULLIGAN_TEST_SPECIAL" not in os.environ


def test_cwd_change():
    os.chdir("stock")


def test_cwd_read():
    assert Path.cwd().name != "stock"


def test_path_change():
    sys.path.insert(0, "sale")


def test_path_read():
    assert sys.path[0] != "sale"


def test_module_change():
    sys.modules["mulligan_test_discount"] = None


def test_module_read():
    assert "mulligan_test_discount" not in sys.modules


rate = contextvars.ContextVar("rate", default=3)


def test_context_change():
    rate.set(2)


def test_context_read():
    assert rate.get() == 3


@pytest.fixture(scope="session")
def note():
    path = Path(__file__).with_name("note.txt")
    with path.open("x") as f:
        f.write("full")
    yield path
    path.unlink()


def test_file_change(note):
    note.write_text("sale")


def test_file_read(note):
    assert note.read_text() == "full"


flags = {"tea": False, "bread": False}


def test_joint_change():
    flags["tea"] = flags["bread"] = True


def test_joint_read():
    assert not all(flags.values())


class Unreadable:
    discount = False


hidden = Unreadable()


def test_opaque_change():
    hidden.discount = True


def test_opaque_read():
    assert not hidden.discount


reduced = False


def test_wrong_change():
    global reduced
    reduced = True
    hidden.discount = True


def test_wrong_read():
    if hidden.discount:
        assert not reduced, "failure in the order"
    else:
        assert not reduced, "different failure after replay"


discount = 0


def test_repair_change():
    global discount
    discount = 1


def test_repair_depends():
    assert discount == 1


def test_repair_read():
    assert discount == 0
