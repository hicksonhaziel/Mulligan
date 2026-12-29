"""Deliberate order dependencies. Only use the private guest cluster."""

import os
import subprocess
import threading
from pathlib import Path

import pytest

state = []


def sql(statement):
    assert os.environ["PGHOST"] == "/tmp/db-local"
    return subprocess.check_output(
        [
            "/opt/pg/bin/psql",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "postgres",
            "-c",
            statement,
        ],
        text=True,
    ).strip()


@pytest.mark.parametrize("n", range(500))
def test_prefix(n):
    if n == 13:
        state.append(n)
    if n == 403:
        assert sql("DROP DATABASE planted") == "DROP DATABASE"
        state.append(n)


def test_database():
    assert sql("SELECT count(*) FROM pg_database WHERE datname='planted'") == "1", (
        "planted database missing"
    )


def test_pair():
    assert state != [13, 403], "both polluters present"


def test_race():
    # Force each schedule of a read racing a write. The controller
    # chooses a schedule since the marked clock and RNG repeat.
    first = threading.Event()
    box = []
    early = os.environ["MULLIGAN_SCHEDULE"] == "1"

    def writer():
        if early:
            first.wait(timeout=3)
        box.append(1)
        first.set()

    thread = threading.Thread(target=writer)
    thread.start()
    if not early:
        assert first.wait(timeout=3)
    seen = list(box)
    first.set()
    thread.join(timeout=3)
    assert seen == [1], "read before write"


def test_space():
    # Virtax keeps /tmp in RAM. Only the boot disk has a scratch limit.
    here = Path(__file__).parent
    assert here.stat().st_dev != Path("/tmp").stat().st_dev, "expected a disk"
    with open(here / "fill", "wb", buffering=0) as stream:
        stream.writelines(b"x" * 65536 for _ in range(64))
        os.fsync(stream.fileno())


def test_wait():
    import time

    Path("/tmp/running").touch()
    time.sleep(12)
