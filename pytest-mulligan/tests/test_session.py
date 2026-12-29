"""Real session socket, including the control with no VM return."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[2]
scripts = root / "evidence/phase-6/scripts/live"


@pytest.mark.parametrize("last", [False, True])
@pytest.mark.parametrize("order", [[7], [13], [12, 13], [42], [99], []])
def test_packet(tmp_path, order, last, monkeypatch):
    monkeypatch.syspath_prepend(str(scripts))
    import loop

    (tmp_path / "cases.py").write_bytes((scripts / "cases.py").read_bytes())
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "mulligan.plugin",
        "--mulligan-listen",
        "session.sock",
        "cases.py",
    ]
    with subprocess.Popen(
        command,
        cwd=tmp_path,
        env=dict(
            os.environ,
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONPATH=str(root / "pytest-mulligan"),
        ),
        stdout=subprocess.DEVNULL,
    ) as proc:
        try:
            end = time.monotonic() + 10
            while not (tmp_path / "session.ready").exists():
                assert proc.poll() is None and time.monotonic() < end
                time.sleep(0.01)
            with socket.socket(socket.AF_UNIX) as peer:
                peer.settimeout(10)
                peer.connect(str(tmp_path / "session.sock"))
                request = json.dumps({"tests": order, "last": last}).encode()
                peer.sendall(request if order else b"stop")
                peer.shutdown(socket.SHUT_WR)
                output = peer.makefile("rb").read()
            assert proc.wait(timeout=10) == 0
        finally:
            if proc.poll() is None:
                proc.kill()
    assert len(json.loads((tmp_path / "session.ready").read_text())) == 100
    assert (tmp_path / "teardown").exists() == (not order)
    if last and order:
        (event,) = json.loads(output.rpartition(b"\n")[2])
        assert event["index"] == order[-1]
        assert event["outcome"] == (
            "failed" if order in ([7], [12, 13], [99]) else "passed"
        )
    elif order:
        loop.check(order, output[-262144:], max(0, len(output) - 262144))
    else:
        assert output == b"stopped"
