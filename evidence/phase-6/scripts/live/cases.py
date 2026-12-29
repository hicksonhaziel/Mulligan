"""Small, deterministic isolation suite with two intentional failures."""

import os
import sqlite3
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def baseline():
    with sqlite3.connect("rows.db") as db:
        db.execute("create table entries (n integer)")
    yield os.getpid()
    Path("teardown").write_text("done")


@pytest.mark.parametrize("n", range(1, 101))
def test_item(n, baseline):
    assert os.getpid() == baseline
    with sqlite3.connect("rows.db") as db:
        rows = db.execute("select * from entries").fetchall()
        left = Path("left").exists()
        assert not left and not rows, f"left={left} rows={rows}"
        if n == 12:
            Path("left").touch()
            db.execute("insert into entries values (12)")
    if n == 7:
        assert subprocess.run(["/bin/false"], check=False).returncode == 0, (
            "planted exit 1"
        )
    if n == 99:
        pytest.fail("planted assertion")
    if n == 42:
        print("x" * 270000, end="")
    elif n % 2:
        print("item", n)
