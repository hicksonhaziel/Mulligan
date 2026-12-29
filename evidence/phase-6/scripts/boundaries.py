"""Actual musl processes with inherited pipes and interrupted jobs."""

import subprocess
import sys
import tempfile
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


if __name__ == "__main__":
    for test in (inherited, interrupted):
        if not sys.argv[1:] or test.__name__ in sys.argv[1:]:
            with tempfile.TemporaryDirectory() as directory:
                test(Path(directory))
