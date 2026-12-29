"""Actual musl processes with inherited pipes, lost jobs and blocked stdout."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path
from xml.etree import ElementTree as ET

BIN = Path("target/x86_64-unknown-linux-musl/release").resolve()
RUN = [BIN / "mulligan-host", "run", "--offline", BIN / "mulligan-agent"]


def command(tmp, program):
    report = tmp / "results.xml"
    args = [*RUN, "--timeout", "1", "--report", report, "--", "/bin/sh", "-c", program]
    code = subprocess.run(args, check=False, timeout=8).returncode
    return code, ET.parse(report).find("testcase")


def inherited(tmp):
    code, item = command(tmp, "sleep 3 & echo hi")
    assert code == 0 and item.findtext("system-out") == "hi\n", "child exit lost"
    print("inherited pipe: pass with exact output")


def interrupted(tmp):
    code, item = command(
        tmp, "head -c 280000 /dev/zero | tr '\\0' a; echo tail; sleep 5"
    )
    assert code == 1 and item.find("failure").get("message") == "timeout"
    assert item.findtext("system-out") == "a" * (262144 - 5) + "tail\n", "tail lost"
    assert (
        item.findtext("system-err") == "incomplete output, 17861 leading bytes omitted"
    )
    print("timeout: exact incomplete tail with omission count")


def blocked(tmp):
    names = tmp / "names"
    names.write_text("first\nsecond\nthird\n")
    program = "echo {test} >>done; head -c 65536 /dev/zero"
    args = [*RUN, "--dir", tmp, "--each", names, "--", "sh", "-c", program]
    with subprocess.Popen(args, stdout=subprocess.PIPE, pipesize=4096) as child:
        done = tmp / "done"
        until = time.monotonic() + 5
        while time.monotonic() < until:
            if done.exists() and done.read_bytes() == names.read_bytes():
                break
            time.sleep(0.02)
        progress = done.read_text().splitlines() if done.exists() else []
        print("completed before reading stdout", progress)
        output = child.communicate(timeout=8)[0]
        assert child.returncode == 0 and output.count(b"\0") == 3 * 65536
        assert progress == names.read_text().splitlines(), "stdout blocked dispatch"


if __name__ == "__main__":
    for test in (inherited, interrupted, blocked):
        if not sys.argv[1:] or test.__name__ in sys.argv[1:]:
            with tempfile.TemporaryDirectory() as directory:
                test(Path(directory))
