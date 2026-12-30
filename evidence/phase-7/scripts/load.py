"""Six marked machines write 20,000 pages per job for a while, with a
return after each job: `load.py SECONDS SOCKET...`."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mulligan.engine import Engine

seconds, *paths = sys.argv[1:]
until = time.monotonic() + int(seconds)


def run(path):
    host = Path.cwd() / "mulligan-host"
    with Engine(
        host, ["--socket", path, "--dir", "/tmp"], ["/pages", "{test}"]
    ) as engine:
        while time.monotonic() < until:
            reply = engine.request("0")
            assert reply.outcome == "pass", reply
        return engine.seq


with ThreadPoolExecutor(len(paths)) as pool:
    print("jobs", *pool.map(run, paths))
