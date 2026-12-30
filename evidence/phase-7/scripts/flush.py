"""Leave out the flush of address translations on every return.

`flush.py SOCKET_CLEAN SOCKET_FAULTY` runs as root with the faulty build.
The machines hold a session from `remap.c`, which counts pages that show
the content of an address the page tables no longer name.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

from mulligan.engine import Engine

RETURNS = 1000
COMMAND = ["/mulligan-agent", "request", "/tmp/remap.sock", "{test}"]


def monitor(path):
    listening = subprocess.check_output(["ss", "-xlpH", "src", path], text=True)
    (pid,) = set(re.findall(r"pid=(\d+)", listening))
    return pid


def flushes(pid):
    """KVM's own counts for this machine: asked of one processor, and by
    the host when it takes pages away from the guest."""
    # KVM names the directory after the thread that made the machine.
    threads = {t.name for t in Path(f"/proc/{pid}/task").iterdir()}
    every = Path("/sys/kernel/debug/kvm").glob("*-*")
    (stats,) = [d for d in every if d.name.split("-")[0] in threads]
    names = ("tlb_flush", "remote_tlb_flush")
    return [int((stats / name).read_text()) for name in names]


def trial(name, path):
    pid = monitor(path)
    plan = Path(path).with_suffix(".fault")
    host = Path.cwd() / "mulligan-host"
    stale, other = [], []
    counts = []
    with Engine(host, ["--socket", path], COMMAND) as engine:
        for n in range(1, RETURNS + 1):
            if name == "tlb":
                plan.write_text(f"tlb {n}\n")
            reply = engine.request(str(n))
            if n in (100, RETURNS):
                counts.append(flushes(pid))
            said = reply.output.decode()
            found = re.fullmatch(rf"job {n} stale (\d+) moved (\d+) of 256\n", said)
            if reply.outcome != "pass" or not found:
                other.append([n, reply.outcome, said[-200:]])
                break
            if int(found[1]):
                stale.append([n, int(found[1])])
            if int(found[2]):
                other.append([n, "moved", int(found[2])])
    plan.unlink(missing_ok=True)
    log = Path(f"/proc/{pid}/fd/2").resolve(strict=True).read_text(errors="replace")
    between = [round((b - a) / (RETURNS - 100), 2) for a, b in zip(*counts)]
    return {
        "case": name,
        "jobs": engine.seq,
        "planted": log.count("PLANTED"),
        "flushes_per_return": dict(zip(["tlb_flush", "remote_tlb_flush"], between)),
        "jobs_with_stale_pages": len(stale),
        "first": stale[:5],
        "other": other[:5],
    }


for name, path in zip(["clean", "tlb"], sys.argv[1:], strict=True):
    print(json.dumps(trial(name, path)), flush=True)
