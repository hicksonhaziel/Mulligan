"""Many returns to one mark: `long.py SOCKET COUNT steady|waves [PROVE_EVERY]`.

Steady has one big job in 100. That does not change which pages the mark
keeps, since only pages written by three of the last eight jobs count.
Waves has eight big jobs in a row, then 492 small ones.
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

from mulligan.engine import Engine

path, count, pattern, *every = sys.argv[1:]
assert pattern in ("steady", "waves")
count = int(count)


def process(pid):
    status = Path(f"/proc/{pid}/status").read_text()
    return {
        "rss_mib": int(re.search(r"VmRSS:\s+(\d+)", status)[1]) // 1024,
        "threads": int(re.search(r"Threads:\s+(\d+)", status)[1]),
        "files": len(list(Path(f"/proc/{pid}/fd").iterdir())),
    }


def sample(n):
    free = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())
    row = {
        "after": n,
        "monitor": process(vmm),
        "storage": process(storage),
        "host_available_mib": int(free[1]) // 1024,
    }
    print(json.dumps(row), flush=True)


listening = subprocess.check_output(["ss", "-xlpH", "src", path], text=True)
(vmm,) = set(re.findall(r"pid=(\d+)", listening))
storage = subprocess.check_output(
    ["systemctl", "show", "-p", "MainPID", "--value", "virtax-storage"], text=True
).strip()
options = ["--prove", every[0]] if every else []
transport = ["--socket", path, "--dir", "/tmp", *options]
command = ["/bin/sh", "/job", "{test}"]
times, small, wrong = [], [], 0
begin = time.monotonic()
with Engine(Path.cwd() / "mulligan-host", transport, command, timeout=60) as engine:
    for n in range(1, count + 1):
        big = n % 100 == 0 if pattern == "steady" else 1 <= n % 500 <= 8
        text = f"big-{n}" if big else str(n)
        start = time.monotonic_ns()
        reply = engine.request(text)
        times.append((time.monotonic_ns() - start) // 1000)
        if not big:
            small.append(times[-1])
        if (reply.outcome, reply.omitted, reply.output) != (
            "pass",
            0,
            f"done-{text}\n".encode(),
        ):
            wrong += 1
            print("WRONG", n, reply, flush=True)
        if n == 10 or n % 1000 == 0:
            sample(n)
print(json.dumps(times, separators=(",", ":")))
small.sort()
print(
    "small jobs p50_us", small[len(small) // 2], "p99_us", small[len(small) * 99 // 100]
)
print(f"jobs {count} wrong {wrong} seconds {time.monotonic() - begin:.1f} unmarked")
sys.exit(wrong != 0)
