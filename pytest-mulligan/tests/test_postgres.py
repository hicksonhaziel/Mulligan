"""Fail closed before an edit of a changed or unsupported database."""

import sys
from types import SimpleNamespace

import pytest

from mulligan import postgres
from mulligan.observe import Snapshot
from mulligan.value import Change, Unavailable, encode


class Reply:
    status = 2

    def __init__(self, *rows):
        self.rows = rows
        self.ntuples = len(rows)
        self.nfields = len(rows[0]) if rows else 0

    def get_value(self, row, col):
        return self.rows[row][col]


class Local:
    host = b"/tmp/private-cluster"
    status = transaction_status = 0
    oid = b"99"

    def __init__(self):
        self.calls = []

    def exec_params(self, query, args):
        self.calls.append((query, args))
        if b"current_schemas" in query:
            return Reply((b"pg_catalog",))
        if query == postgres._TABLE:
            return Reply((self.oid,)) if self.oid else Reply()
        if query.startswith(b"SELECT id"):
            return Reply((b"1", b"3"))
        if b"current_setting" in query:
            return Reply((b"on",))
        if query.startswith(b"UPDATE ONLY"):
            return Reply()
        if b"set_config" in query:
            return Reply((b"off",))
        raise AssertionError(query)


class Connection:
    autocommit = True

    def __init__(self):
        self.pgconn = Local()

    def execute(self, *args):
        raise AssertionError("a project cursor was used")


@pytest.fixture
def connection(monkeypatch):
    module = SimpleNamespace(Connection=Connection, pq=SimpleNamespace(PGconn=Local))
    monkeypatch.setitem(sys.modules, "psycopg", module)
    return Connection()


def test_guard_value_and_bind_parameters(connection):
    snap = Snapshot()
    with postgres.watch(connection, tables=["prices"], settings=["enable_seqscan"]):
        postgres.capture(snap)
        assert snap.values == {
            ("row", "public.prices", "1"): "3",
            ("setting", "pg_settings", "enable_seqscan"): encode("on"),
        }
        assert all(q.strip().startswith(b"SELECT") for q, _ in connection.pgconn.calls)
        snap.apply(
            Change(
                ("setting", "pg_settings", "enable_seqscan"),
                (),
                encode("on"),
                encode("off"),
            )
        )
        assert connection.pgconn.calls[-1][1] == (b"enable_seqscan", b"off")
        with pytest.raises(Unavailable, match="row changed"):
            snap.apply(Change(("row", "public.prices", "1"), (), "3", "2"))
        sql, args = connection.pgconn.calls[-1]
        assert (
            sql
            == b'UPDATE ONLY public."prices" SET value=$3 WHERE id=$1 AND value=$2 RETURNING id'
        )
        assert args == (b"1", b"3", b"2")
    assert not postgres.active()


@pytest.mark.parametrize(
    "case",
    ["table", "view", "busy", "fork", "host", "autocommit", "setting", "another"],
)
def test_no_experiment_on_ambiguous_database(connection, case):
    raw = connection.pgconn
    if case == "host":
        raw.host = b"remote"
    if case == "autocommit":
        connection.autocommit = False
    if case == "busy":
        raw.transaction_status = 2
    if case == "view":
        raw.oid = None
    settings = ["unrelated"] if case == "setting" else []
    tables = ["not a table"] if case == "table" else ["prices"]
    with (
        pytest.raises((ValueError, Unavailable)),
        postgres.watch(connection, tables=tables, settings=settings),
    ):
        if case == "another":
            raw.oid = b"100"
        if case == "fork":
            db = postgres._Database(raw, tables, settings)
            db.pid = -1
            db.capture(Snapshot())
        postgres.capture(Snapshot())
    assert not postgres.active()
    assert not any(b"SELECT id" in q for q, _ in raw.calls)
