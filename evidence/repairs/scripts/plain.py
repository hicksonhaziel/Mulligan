"""Exercise the same requests in one plain VM, collecting anew each time."""

import json
import sys
import tarfile
import tempfile
from pathlib import Path

from mulligan.pack import START, pack
from mulligan.worker import _BOOT, _DONE, _READY

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "evidence/phase-6/scripts/live"))
from dry import boot

ONCE = """if test -n "$TRIAL"; then
    /mulligan-agent request "$MULLIGAN_SESSION" "$TRIAL" >/tmp/result
    wait "$pid"
    exit 0
fi"""
PREPARE = """
ln -s /opt/python/bin/python3.13 /bin/python3
cp /opt/tests.tar.gz /tmp/tests.tar.gz
mkdir -p /opt/mulligan
tar xzf /tmp/tests.tar.gz --no-same-owner -C /opt/mulligan
sync
cd /
"""
ONE = """
rm -f /tmp/session.sock /tmp/session.ready
export TRIAL="$(cat /opt/r{index})"
sh -c '{boot}'
echo LIST
{ready}
echo
echo RESULT
tail -1 /tmp/result
echo
"""
TEARDOWN = f"""
rm -f /tmp/session.sock /tmp/session.ready
export TRIAL=''
sh -c '{_BOOT}'
{_DONE}
echo teardown_pass
"""


def control(kernel, alpine, base, agent, suite, data, destination):
    requests = json.loads(data.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        pack(suite, path / "tests.tar.gz")
        start = path / "start"
        start.write_text(
            START.replace("/mulligan-agent serve", ONCE)
            .replace("exec sleep 3600", "exit 72", 1)
            .replace("exec sleep 3600", "exit 0")
        )
        start.chmod(0o755)
        with tarfile.open(path / "jobs.tgz", "w:gz", compresslevel=1) as archive:
            archive.add(base, "")
            archive.add(agent, "mulligan-agent")
            archive.add(path / "tests.tar.gz", "opt/tests.tar.gz")
            archive.add(start, "opt/mulligan/start")
            for i, request in enumerate(requests):
                (path / "job").write_text(json.dumps(request, separators=(",", ":")))
                archive.add(path / "job", f"opt/r{i}")
        orders = "".join(
            ONE.format(index=i, boot=_BOOT, ready=_READY) for i in range(len(requests))
        )
        output = boot(kernel, alpine, path / "jobs.tgz", PREPARE + orders + TEARDOWN)
    parts = output.split(b"\nRESULT\n")[1:]
    assert b"teardown_pass\n" in output and len(parts) == len(requests)
    with destination.open("xb") as stream:
        for part in parts:
            stream.write(part.splitlines(keepends=True)[0])


if __name__ == "__main__":
    control(*map(Path, sys.argv[1:]))
