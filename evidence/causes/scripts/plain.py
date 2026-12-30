"""Repeat the import experiment with fresh boots instead of rewinds."""

import json
import sys
import tarfile
import tempfile
from pathlib import Path

from cases import ROOT, launcher, tortoise
from dry import boot
from mulligan.pack import pack
from mulligan.worker import _BOOT

REFERENCE = ROOT / "evidence/phase-6/logs/suite/names.json"
START = f"""
mkdir -p /opt/mulligan
tar xzf /opt/tests.tar.gz --no-same-owner -C /opt/mulligan
sync
cd /
sh -c '{_BOOT}'
echo NAMES
cat /tmp/session.ready
echo
echo RESULT
tail -1 /tmp/result
echo
"""
ONCE = """/mulligan-agent request "$MULLIGAN_SESSION" "$(cat /opt/job)" >/tmp/result
wait "$pid"
exit 0"""


def main(kernel, alpine, base, agent, out):
    out.mkdir()
    names = json.loads(REFERENCE.read_text())
    indices = {t: i for i, t in enumerate(names, 1)}

    def one(label, order, at, edit):
        with tempfile.TemporaryDirectory() as name:
            here = Path(name)
            tests = here / "tests"
            tests.mkdir()
            pack(tests, here / "tests.tar.gz")
            start = here / "start"
            raw = launcher(False)
            assert raw.count("/mulligan-agent serve") == 1
            start.write_text(
                raw.replace("/mulligan-agent serve", ONCE).replace(
                    "exec sleep 3600", "exit 72"
                )
            )
            start.chmod(0o755)
            item = [indices[t] for t in order]
            request = {"tests": item, "inspect": {"at": at, "edit": edit, "files": []}}
            (here / "job").write_text(json.dumps(request, separators=(",", ":")))
            bundle = here / "jobs.tgz"
            with tarfile.open(bundle, "w:gz", compresslevel=1) as tar:
                tar.add(base, "")
                tar.add(agent, "mulligan-agent")
                tar.add(here / "tests.tar.gz", "opt/tests.tar.gz")
                tar.add(start, "opt/mulligan/start")
                tar.add(here / "job", "opt/job")
            data = boot(kernel, alpine, bundle, START, disk="4G", limit=1500)
        assert json.loads(data.split(b"NAMES\n")[1].splitlines()[0]) == names
        line = data.split(b"RESULT\n")[1].splitlines(keepends=True)[0]
        (out / (label + ".json")).write_bytes(line)
        result = json.loads(line)
        assert len(result["results"]) == len(item), result.get("refused")
        print(label, len(item), flush=True)
        return result

    orders = {
        k: (seq, v)
        for case in ("tortoise", "seed")
        for k, seq, v in tortoise(names, case)
    }
    subject = "makemigrations_writes_file"
    pair, victim = orders[subject]
    observed = one("pair", pair, 1, [])
    [(slot, trail, before, after)] = [
        c for c in observed["changes"] if c[0] == ["module", "sys.modules", "cli_app"]
    ]
    undo = [[slot, trail, after, before]]
    for key in ("file", "17"):
        order, target = orders[key]
        assert target == victim
        one(key, order, -1, [])
        one(key + "-cleanup", order, order.index(pair[0]) + 1, undo)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
