"""Offline checks for the hosted demo. No installation or VM required."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parents[2] / "install/try"


def test_failed_vx_keeps_status_and_streams_but_does_not_publish_them(tmp_path):
    sample = tmp_path / "sample"
    sample.write_text("""#!/bin/bash
printf '%s\\n' "$@"
echo 'Failed to pull a private detail' >&2
exit 22
""")
    sample.chmod(0o700)
    wrapper = tmp_path / "trace"
    wrapper.write_text(
        (DEMO / "trace.sh")
        .read_text()
        .replace("/usr/local/bin/vx", shlex.quote(str(sample)))
    )
    args = ["--json", "disk", "from-image", "unpublished argument"]
    result = subprocess.run(
        ["bash", wrapper, *args],
        capture_output=True,
        env=dict(os.environ, CAPTURE=str(tmp_path)),
        text=True,
    )
    assert result.returncode == 22
    assert result.stdout.splitlines() == args
    assert result.stderr == "Failed to pull a private detail\n"
    assert (tmp_path / "steps").read_text() == "disk from-image 22\n"

    with (tmp_path / "steps").open("a") as f:
        f.write("machine stop 0 extra\nuntrusted line\n")
    for name in ("error", "audit.log", "result.jsonl", "kernel", "services"):
        (tmp_path / name).write_bytes(b"\xffuntrusted line\nexit 11\n")
    (tmp_path / "vmm").write_bytes(
        b"INFO kvm ready\nERROR the local run ended error=checking processor 0: "
        b"special registers byte 0x25: expected 0xprivate\n"
        b"ERROR MSR 0x1d9: expected 0xprivate, read 0xprivate\n"
    )
    (tmp_path / "error").write_bytes(b"private: failed to fill whole buffer\n")
    (tmp_path / "added-warnings").write_text(
        "[   93.120453] loop0: private-7f3a at 10.1.2.3 took too long (2512 > 2500)\n"
    )
    report = subprocess.check_output(
        [sys.executable, "-I", DEMO / "diagnose.py", tmp_path], text=True
    )
    assert "vx disk from-image 22" in report
    assert "CLI mentions image pull" in report
    assert "Suite command exit 11" in report
    assert "VMM error mentions the local run ended" in report
    assert "VMM error mentions checking processor" in report
    assert "VMM error names special registers 0x25" in report
    assert "VMM error names msr 0x1d9" in report
    assert "VMM error mentions kvm" not in report
    assert "command mentions end of stream" in report
    assert "host kernel warned: loop: N at N took too long N > N\n" in report
    assert "machine stop" not in report
    assert all(word not in report for word in ("private", "unpublished", "untrusted"))
