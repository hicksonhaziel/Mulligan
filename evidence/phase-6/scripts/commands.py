"""Exercise actual child status, output and argument boundaries on Linux."""

import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as XML

BIN = Path("target/x86_64-unknown-linux-musl/release").resolve()
RUN = [BIN / "mulligan-host", "run", "--offline", BIN / "mulligan-agent"]
CASES = {
    "zero": (None, "FAILED\n"),
    "signal": ("signal-15", None),
    "empty": (None, None),
    "bad <&\"'": (None, "a\ufffdb\ufffd"),
    "large": (None, "y" * (262144 - 3) + "end"),
    "exit": ("exit-42", "stderr"),
    "timeout": ("timeout", None),
    "$(echo no); *": (None, "$(echo no); *"),
}
PROGRAM = r"""
import os, sys, time
assert os.path.isfile("names")
case = sys.argv[1]
assert len(sys.argv) == 3 and sys.argv[2] == ""
if case == "zero":
    print("FAILED")
elif case == "signal":
    os.kill(os.getpid(), 15)
elif case == "empty":
    pass
elif case.startswith("bad"):
    os.write(1,b"a\0b\xe2\x82")
elif case == "large":
    sys.stdout.write("y"*600000)
    sys.stdout.flush()
    sys.stderr.write("end")
elif case == "exit":
    sys.stderr.write("stderr")
    sys.exit(42)
elif case == "timeout":
    time.sleep(30)
else:
    print(case,end="")
"""


def check():
    with tempfile.TemporaryDirectory() as d:
        report = Path(d) / "results.xml"
        names = Path(d) / "names"
        names.write_text("\n".join(CASES))
        cmd = [*RUN, "--dir", d, "--report", report, "--timeout", "2"]
        batch = [*cmd, "--each", names, "--", "python3", "-c", PROGRAM, "{test}", ""]
        assert subprocess.run(batch, check=False, timeout=20).returncode == 1
        items = XML.parse(report).findall("testcase")
        assert [c.get("name") for c in items] == list(CASES)
        for item, (status, expected) in zip(items, CASES.values(), strict=True):
            assert item.find("system-out").text == expected
            failure = item.find("failure")
            assert (failure.get("message") if failure is not None else None) == status
        assert items[4].findtext("system-err") == "337859 leading bytes omitted"
        absent = [*cmd, "--", "/no-such-program-mulligan"]
        assert subprocess.run(absent, check=False, timeout=10).returncode == 1
        assert XML.parse(report).find(".//failure").get("message") == "io-2"
        subprocess.run([*cmd, "--", "true"], check=True, timeout=10)
        print("statuses, exact 256 KiB tail, arguments and JUnit XML verified")


if __name__ == "__main__":
    check()
