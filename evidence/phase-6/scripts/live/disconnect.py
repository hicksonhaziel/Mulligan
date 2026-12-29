"""End only our test controller, once the guest confirms item 505 began."""

import subprocess
import sys
from pathlib import Path

from loop import command, order

with subprocess.Popen(
    [
        Path.cwd() / "mulligan-host",
        "run",
        "--socket",
        sys.argv[1],
        "--each",
        "-",
        "--",
        *command,
    ],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
) as child:
    try:
        child.stdin.write(order([505]).encode() + b"\n")
        child.stdin.flush()
        print("waiting for witness", flush=True)
        assert input() == "running" and child.poll() is None
        child.kill()
        assert child.wait(timeout=10) == -9
        assert child.stdout.read() == b""
        print("controller ended before result", flush=True)
    finally:
        if child.poll() is None:
            child.kill()
