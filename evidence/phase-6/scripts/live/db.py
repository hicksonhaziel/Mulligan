"""Prepare one database on a Unix socket. Run only inside the guest."""

import os
import subprocess
from pathlib import Path

base = Path(os.environ["PGHOST"])
assert os.getuid() == 0 and str(base) in ("/tmp/db-local", "/opt/db")
base.mkdir(mode=0o700)
os.chown(base, 65534, 65534)


def run(*cmd):
    subprocess.run(
        cmd,
        check=True,
        cwd=base,
        user=65534,
        group=65534,
        extra_groups=[],
        env=dict(os.environ, HOME=str(base), LANG="C", LC_ALL="C"),
    )


run(
    "/opt/pg/bin/initdb",
    "--locale=C",
    "--encoding=UTF8",
    "-U",
    "suite",
    "-A",
    "trust",
    "-D",
    "data",
)
with open(base / "data/postgresql.conf", "a") as f:
    f.write(
        f"\nlisten_addresses=''\nunix_socket_directories='{base}'\nshared_buffers='32MB'\nmax_connections=24\njit=off\ntimezone='UTC'\n"
    )
run("/opt/pg/bin/pg_ctl", "-w", "-D", "data", "-l", "server.log", "start")
run("/opt/pg/bin/createdb", "suite")
run("/opt/pg/bin/createdb", "planted")
