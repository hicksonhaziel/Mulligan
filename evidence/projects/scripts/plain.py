"""Collect and run one order in each new networkless QEMU guest."""

import json
import sys
import tarfile
import tempfile
from pathlib import Path

from mulligan.pack import pack
from mulligan.value import digest
from project import launcher, orders
from sources import PROJECTS

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "evidence/phase-6/scripts/live"))
from dry import boot

# The disposable boot has no mark. Exactly one request goes to the listener.
ONCE = """/opt/python/bin/python3.13 -I -S -c '
from pathlib import Path
import json, sys
sys.path.insert(0, "/opt/mulligan/site")
from mulligan.orders import compact
n = len(json.loads(Path("/tmp/session.ready").read_bytes()))
values = list(range(1, n+1))
if n > 10000:
    values = compact(values, n, None)
spec = {"at": -1, "files": [], "edit": []}
print(json.dumps({"tests": values, "inspect": spec}, separators=(",", ":")))
' >/tmp/job
/mulligan-agent request "$MULLIGAN_SESSION" "$(cat /tmp/job)" >/tmp/result
wait "$pid"
exit 0"""

CONTROL = """
mkdir -p /opt/mulligan
tar xzf /opt/tests.tar.gz --no-same-owner -C /opt/mulligan
sync
cd /
if /opt/mulligan/start; then
    echo MULLIGAN-NAMES
    cat /tmp/session.ready
    echo
    echo MULLIGAN-RESULT
    tail -1 /tmp/result
    echo
elif test -f /tmp/collection-failed; then
    echo MULLIGAN-NO-COLLECTION
    tail -40 /tmp/pytest.log
else
    exit 1
fi
"""


def trial(entry, kernel, alpine, base, agent, trees, out):
    name = entry["name"]
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        pack(trees / name, temp / "tests.tar.gz")
        start = temp / "start"
        raw = launcher(entry)
        assert raw.count("/mulligan-agent serve") == 1
        start.write_text(
            raw.replace("/mulligan-agent serve", ONCE).replace(
                "exec sleep 3600", "exit 72"
            )
        )
        start.chmod(0o755)
        bundle = temp / "jobs.tgz"
        with tarfile.open(bundle, "w:gz", compresslevel=1) as tar:
            tar.add(base, "")
            tar.add(agent, "mulligan-agent")
            tar.add(temp / "tests.tar.gz", "opt/tests.tar.gz")
            tar.add(start, "opt/mulligan/start")
        data = boot(kernel, alpine, bundle, CONTROL, limit=1200)
    with (out / (name + ".raw")).open("xb") as stream:
        stream.write(data)
    if b"MULLIGAN-NO-COLLECTION\n" in data:
        print(name, "no collection", flush=True)
        return
    names = json.loads(data.split(b"MULLIGAN-NAMES\n")[1].splitlines()[0])
    report = json.loads(data.split(b"MULLIGAN-RESULT\n")[1].splitlines()[0])
    if entry.get("pair") and entry["pair"] != names:
        print(name, "unexpected IDs", flush=True)
        return
    orders(entry, names)
    assert report["ticket"] == digest({"at": -1, "files": [], "edit": []})
    assert report["order"] == digest(list(enumerate(names, 1)))
    assert len(report["results"]) == len(names)
    print(
        name,
        len(names),
        *(f"{k}={sum(r[0] == k for r in report['results'])}" for k in "pfesxu"),
        flush=True,
    )


if __name__ == "__main__":
    paths = list(map(Path, sys.argv[1:7]))
    paths[-1].mkdir()
    for name in sys.argv[7:] or PROJECTS:
        trial(PROJECTS[name], *paths)
