"""Actual musl processes with inherited output pipes."""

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


if __name__ == "__main__":
    for test in (inherited,):
        if not sys.argv[1:] or test.__name__ in sys.argv[1:]:
            with tempfile.TemporaryDirectory() as directory:
                test(Path(directory))
