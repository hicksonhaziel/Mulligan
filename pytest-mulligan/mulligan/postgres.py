"""Opt in an existing, disposable, guest-local Psycopg test session."""

import os
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from importlib import import_module
from typing import TYPE_CHECKING, Any

from mulligan.value import ABSENT, Unavailable

if TYPE_CHECKING:
    from mulligan.observe import Snapshot

_SETTINGS = frozenset(("work_mem", "enable_seqscan", "enable_hashjoin", "TimeZone"))
# Plain two-column integer tables only. In particular, do not read a
# view, a generated expression, a custom type, a policy or a trigger.
_TABLE = b"""
SELECT c.oid FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
JOIN pg_catalog.pg_am am ON am.oid=c.relam
JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid AND a.attnum=1
JOIN pg_catalog.pg_attribute b ON b.attrelid=c.oid AND b.attnum=2
JOIN pg_catalog.pg_index i ON i.indrelid=c.oid AND i.indisprimary
JOIN pg_catalog.pg_opclass op ON op.oid=i.indclass[0]
WHERE n.nspname='public' AND c.relname=$1 AND c.relkind='r'
  AND c.relpersistence='p' AND am.amname='heap' AND c.relnatts=2
  AND NOT (c.relhassubclass OR c.relispartition OR c.relhastriggers
           OR c.relhasrules OR c.relrowsecurity OR c.relforcerowsecurity)
  AND c.relchecks=0 AND a.attname='id' AND b.attname='value'
  AND a.atttypid=23 AND b.atttypid=23 AND a.attnotnull AND b.attnotnull
  AND a.attgenerated='' AND b.attgenerated=''
  AND a.attidentity='' AND b.attidentity=''
  AND i.indnkeyatts=1 AND i.indkey[0]=1 AND op.opcdefault AND op.opcnamespace=11
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_index x
                  WHERE x.indrelid=c.oid AND NOT x.indisprimary)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_inherits h WHERE h.inhrelid=c.oid)
"""


class _Database:
    def __init__(self, pg: Any, tables: Sequence[str], settings: Sequence[str]):
        self.pg = pg
        self.pid = os.getpid()
        self.tables = tuple(tables)
        self.settings = tuple(settings)
        self.oids: dict[str, bytes] = {}
        if (
            (not self.tables and not self.settings)
            or len(self.tables) > 8
            or any(not re.fullmatch("[a-z][a-z_0-9]{0,47}", t) for t in tables)
            or not set(self.settings) <= _SETTINGS
        ):
            raise ValueError("expected plain table names and supported settings")

    def query(self, sql: bytes, *values: bytes) -> list[tuple[bytes, ...]]:
        if os.getpid() != self.pid:
            raise Unavailable("a fork cannot share a PostgreSQL connection")
        # Use libpq directly. A project may provide a row factory, cursor
        # or type loader. None of those should run during inspection.
        try:
            if self.pg.status != 0 or self.pg.transaction_status != 0:
                raise Unavailable("PostgreSQL connection is not idle")
            reply = self.pg.exec_params(sql, values)
            if reply.status != 2:  # PGRES_TUPLES_OK
                raise Unavailable("PostgreSQL refused the observation or edit")
            return [
                tuple(reply.get_value(r, c) for c in range(reply.nfields))
                for r in range(reply.ntuples)
            ]
        except Unavailable:
            raise
        except Exception as exc:
            raise Unavailable("PostgreSQL connection unavailable") from exc

    def table(self, name: str) -> bytes:
        rows = self.query(_TABLE, name.encode())
        if len(rows) != 1:
            raise Unavailable(f"public.{name} is not a supported integer table")
        oid = rows[0][0]
        if self.oids.setdefault(name, oid) != oid:
            raise Unavailable(f"public.{name} was replaced")
        return b'public."' + name.encode() + b'"'

    def rows(self, name: str, snap: "Snapshot") -> None:
        table = self.table(name)
        entries = self.query(
            b"SELECT id,value FROM ONLY " + table + b" ORDER BY id LIMIT 65"
        )
        if len(entries) > 64:
            raise Unavailable(f"public.{name} exceeds 64 rows")
        old = {k.decode("ascii"): int(v) for k, v in entries}
        owner = f"public.{name}"
        for key, value in old.items():
            snap.add(("row", owner, key), value)

        def write(key: str, new: Any) -> None:
            if not re.fullmatch("-?[0-9]{1,10}", key) or (
                new is not ABSENT and type(new) is not int
            ):
                raise Unavailable("expected integer row")
            self.table(name)
            k = key.encode()
            if key not in old:
                if new is ABSENT:
                    raise Unavailable("missing row")
                rows = self.query(
                    b"INSERT INTO "
                    + table
                    + b" (id,value) VALUES ($1,$2) RETURNING id",
                    k,
                    str(new).encode(),
                )
            else:
                v = str(old[key]).encode()
                where = b" WHERE id=$1 AND value=$2 RETURNING id"
                if new is ABSENT:
                    rows = self.query(b"DELETE FROM ONLY " + table + where, k, v)
                else:
                    rows = self.query(
                        b"UPDATE ONLY " + table + b" SET value=$3" + where,
                        k,
                        v,
                        str(new).encode(),
                    )
            if rows != [(k,)]:
                raise Unavailable("row changed before intervention")

        snap.register("row", owner, write)

    def check_path(self) -> None:
        # Use the built-in operators as well as qualified catalog names.
        if self.query(b"SELECT (pg_catalog.current_schemas(true))[1]") != [
            (b"pg_catalog",)
        ]:
            raise Unavailable("expected pg_catalog first in the search path")

    def capture(self, snap: "Snapshot") -> None:
        self.check_path()
        for table in self.tables:
            self.rows(table, snap)
        for setting in self.settings:
            [(raw,)] = self.query(
                b"SELECT pg_catalog.current_setting($1)", setting.encode()
            )
            snap.add(("setting", "pg_settings", setting), raw.decode())

        def configure(name: str, value: Any) -> None:
            if name not in self.settings or type(value) is not str:
                raise Unavailable("unregistered PostgreSQL setting")
            self.query(
                b"SELECT pg_catalog.set_config($1,$2,false)",
                name.encode(),
                value.encode(),
            )

        snap.register("setting", "pg_settings", configure)


_active: _Database | None = None


def active() -> bool:
    return _active is not None


def capture(snap: "Snapshot") -> None:
    if _active is not None:
        _active.capture(snap)


@contextmanager
def watch(
    connection: Any, *, tables: Sequence[str] = (), settings: Sequence[str] = ()
) -> Iterator[None]:
    """Register a suite-owned idle autocommit connection before the mark."""
    global _active
    psycopg = import_module("psycopg")
    if (
        _active is not None
        or type(connection) is not psycopg.Connection
        or type(connection.pgconn) is not psycopg.pq.PGconn
        or not connection.autocommit
        or not connection.pgconn.host.startswith(b"/")
    ):
        raise ValueError("use one plain Psycopg autocommit connection on a Unix socket")
    database = _Database(connection.pgconn, tables, settings)
    database.check_path()
    # Record relation identities at registration, before any trial.
    for table in database.tables:
        database.table(table)
    _active = database
    try:
        yield
    finally:
        _active = None
