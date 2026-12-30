"""Plant one mistake per machine and write down who notices it.

`faults.py prove|plain|scratch|other SOCKET...` runs as root on the lab server with
the builds from `evidence/phase-7/faults`. Every machine first does clean
returns, so the hot pages are in use when the mistake comes.
"""

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from mulligan.engine import Engine

VMM = ["page", "hot", "register", "msr", "queue", "tlb", "still", "offset", "wall"]
# name, jobs, return with the mistake, host program
GROUPS = {
    "prove": [(name, 30, 20, "mulligan-host") for name in [*VMM, "clean"]],
    "plain": [(name, 30, 20, "mulligan-host") for name in [*VMM, "clean"]],
    "scratch": [("scratch", 5, 3, "mulligan-host")],
    "other": [
        ("disk-clean", 5, 0, "mulligan-host"),
        ("repeat", 6, 6, "mulligan-host"),
        ("repeat-accepted", 6, 6, "host-accepts-old"),
    ],
}
RUN = Path("/run/virtax/rewind")


def monitor_log(path):
    """The log file of the monitor that listens on this machine's socket."""
    listening = subprocess.check_output(["ss", "-xlpH", "src", path], text=True)
    (pid,) = set(re.findall(r"pid=(\d+)", listening))
    return Path(f"/proc/{pid}/fd/2").resolve(strict=True)


def logged(monitor):
    """Lines about a planted mistake or a stopped run."""
    storage = ["journalctl", "-b", "-u", "virtax-storage", "-o", "cat", "--no-pager"]
    text = monitor.read_text(errors="replace")
    text += subprocess.check_output(storage).decode(errors="replace")
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return [
        line
        for line in text.splitlines()
        if "PLANTED" in line or "the local run ended" in line
    ]


def guest_sees(text, reply, first):
    """What the job itself finds wrong, or None."""
    if reply.outcome != "pass" or reply.omitted:
        return f"outcome {reply.outcome}: {reply.output[-200:]!r}"
    lines = dict(x.split(" ", 1) for x in reply.output.decode().splitlines())
    if lines["job"] != text:
        return f"asked for {text!r}, got the reply of {lines['job']!r}"
    if not first:
        first.update(lines)
        return None
    # The first job after a mark can start seconds later than the others,
    # with five machines at once.
    for key in ("uptime", "date"):
        gone = float(lines[key]) - float(first[key])
        if abs(gone) > 5:
            return f"{key} is {gone:.1f} s from the first job"
    if lines.get("disk") != first.get("disk"):
        return f"disk hash {lines['disk'][:16]}, before {first['disk'][:16]}"
    return None


def trial(group, case, path):
    name, count, at, host = case
    plan = Path(path).with_suffix(".fault")
    if name == "scratch":
        plan = RUN / "scratch.fault"
    if name in VMM or name == "scratch":
        plan.write_text(f"{name} {at}\n")
    options = [] if group == "plain" else ["--prove", "1"]
    monitor = monitor_log(path)
    old = set(logged(monitor))
    first, noticed, done = {}, None, 0
    begin = time.monotonic()
    try:
        command = ["/bin/sh", "/look", "{test}"]
        transport = ["--socket", path, *options]
        with Engine(Path.cwd() / host, transport, command, timeout=300) as engine:
            for n in range(1, count + 1):
                text = str(n)
                if name in ("scratch", "disk-clean"):
                    text = f"disk{n}"
                if name.startswith("repeat") and n == at:
                    text = "repeat"
                reply = engine.request(text)
                done = n
                wrong = guest_sees(text, reply, first)
                if wrong:
                    noticed = f"job {n} noticed: {wrong}"
                    break
    except RuntimeError as error:
        noticed = f"return {done + 1} refused, host said: {error}"
    finally:
        plan.unlink(missing_ok=True)
    time.sleep(0.5)
    new = [line for line in logged(monitor) if line not in old]
    row = {
        "case": name,
        "prove": group != "plain",
        "planted_at": at if name not in ("clean", "disk-clean") else None,
        "jobs_answered": done,
        "noticed": noticed,
        "log": new,
        "seconds": round(time.monotonic() - begin, 1),
    }
    return row


group, *paths = sys.argv[1:]
cases = GROUPS[group]
assert len(paths) == len(cases)
# A guest waits three minutes for its controller, so the queue must be short.
# With --prove each machine needs 2 GiB, too much for ten at once.
# The scratch mistake is planted through one shared file, so it runs alone.
with ThreadPoolExecutor(5) as pool:
    for row in pool.map(partial(trial, group), cases, paths):
        print(json.dumps(row), flush=True)
