"""Try one build's hot page limit on machines with command jobs.

`limit.py tiny SOCKET` times 500 small jobs. `limit.py prove SOCKET...`
compares all RAM with the mark after each of 1,000 returns, shared
evenly between the machines. Its jobs store to 20,000 pages, more than
the old limit of 16,384.
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mulligan.engine import Engine

case, *paths = sys.argv[1:]
extra = []
if case == "tiny":
    count, command = 500, ["/bin/sh", "/job", "{test}"]
else:
    assert case == "prove"
    count, command = 1000, ["/pages", "0"]
    extra = ["--prove", "1"]
each = count // len(paths)
assert each * len(paths) == count


def run(path):
    transport = ["--socket", path, "--dir", "/tmp", *extra]
    times = []
    host = Path.cwd() / "mulligan-host"
    with Engine(host, transport, command, timeout=60) as engine:
        for n in range(1, each + 1):
            begin = time.monotonic_ns()
            reply = engine.request(str(n))
            times.append((time.monotonic_ns() - begin) // 1000)
            assert reply.outcome == "pass" and not reply.omitted, reply
            if case == "tiny":
                assert reply.output == f"done-{n}\n".encode(), reply
            else:
                assert len(reply.output.splitlines()) == 2, reply
    return times


with ThreadPoolExecutor(max_workers=len(paths)) as pool:
    for times in pool.map(run, paths):
        print(json.dumps(times, separators=(",", ":")))
        times.sort()
        print(case, each, "p50_us", times[each // 2], "p99_us", times[each * 99 // 100])
        print("total_ms", sum(times) // 1000, "unmarked")
