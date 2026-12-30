"""Run only on the disposable PostgreSQL cluster inside the demo VM."""

import os
from pathlib import Path

import pytest

from mulligan.postgres import watch

prices = {"tea": 3}
note = Path(__file__).with_name("price.txt")


@pytest.fixture(scope="session")
def db(pytestconfig):
    if (
        not pytestconfig.getoption("mulligan_listen", default=None)
        or os.getenv("PGHOST") != "/opt/db"
    ):
        raise pytest.UsageError("use the disposable PostgreSQL guest")
    import psycopg

    with psycopg.connect(autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE public.mulligan_prices (id int PRIMARY KEY, value int NOT NULL)"
        )
        conn.execute("INSERT INTO public.mulligan_prices VALUES (1,3)")
        conn.execute("SET enable_seqscan = on")
        with note.open("x") as f:
            f.write("3")
        with watch(conn, tables=["mulligan_prices"], settings=["enable_seqscan"]):
            yield conn
        note.unlink()
        conn.execute("DROP TABLE public.mulligan_prices")


def committed_price():
    # A different backend must already see the write.
    import psycopg

    with psycopg.connect(autocommit=True) as other:
        return other.execute(
            "SELECT value FROM public.mulligan_prices WHERE id=1"
        ).fetchone()[0]


def setting(db):
    return db.execute("SHOW enable_seqscan").fetchone()[0]


def test_row_change(db):
    db.execute("UPDATE public.mulligan_prices SET value=2 WHERE id=1")
    assert committed_price() == 2


def test_row_read(db):
    assert committed_price() == 3


def test_setting_change(db):
    db.execute("SET enable_seqscan = off")


def test_setting_read(db):
    # Keep the connection's representation (and its database name) out
    # of the assertion text. Check the same value read from the server.
    current = setting(db)
    assert current == "on"


def test_joint_change(db):
    prices["tea"] = 2
    note.write_text("2")
    db.execute("UPDATE public.mulligan_prices SET value=2 WHERE id=1")
    db.execute("SET enable_seqscan = off")


def test_joint_read(db):
    touched = (
        prices["tea"] == 2,
        note.read_text() == "2",
        committed_price() == 2,
        setting(db) == "off",
    )
    assert not all(touched)
