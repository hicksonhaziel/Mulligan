"""Boot the same payload on an isolated disposable disk without Virtax."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from loop import order

here = Path(__file__).resolve().parent


def boot(kernel, alpine, bundle, script, disk="1536M", limit=420):
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        tree = tmp / "tree"
        tree.mkdir()
        layer = next(alpine.glob("881fc9*"))
        assert hashlib.sha256(layer.read_bytes()).hexdigest() == layer.name
        subprocess.run(["tar", "--no-same-owner", "-xf", layer, "-C", tree], check=True)
        (tree / "jobs.tgz").write_bytes(bundle.read_bytes())
        (tree / "dry").write_text(
            """#!/bin/sh
set -eu
export PATH=/bin:/usr/bin:/sbin:/usr/sbin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
test -c /dev/mem || mount -t devtmpfs devtmpfs /dev
# Match the installed guest, whose init keeps /tmp in RAM.
mount -t tmpfs tmpfs /tmp
trap 'tail -30 /tmp/pytest.log || true; reboot -f' EXIT
cd /
tar -xzf /jobs.tgz && sync
test -x /mulligan-agent && test -f /opt/work/boot.sh
"""
            + script
            + """
echo CONTROL-PASSED
reboot -f
"""
        )
        (tree / "dry").chmod(0o755)
        subprocess.run(
            [
                "mkfs.ext4",
                "-q",
                "-F",
                "-O",
                "^orphan_file",
                "-d",
                tree,
                tmp / "disk",
                disk,
            ],
            check=True,
        )
        kvm = os.access("/dev/kvm", os.W_OK)
        cmd = [
            "qemu-system-x86_64",
            "-machine",
            "q35",
            "-accel",
            "kvm" if kvm else "tcg",
            "-cpu",
            "host" if kvm else "max",
            "-smp",
            "1",
            "-m",
            "1024",
            "-nodefaults",
            "-nographic",
            "-no-reboot",
            "-nic",
            "none",
            "-serial",
            "stdio",
            "-kernel",
            kernel,
            "-append",
            "console=ttyS0 root=/dev/vda rw init=/dry panic=-1 reboot=k",
            "-drive",
            f"file={tmp}/disk,if=virtio,format=raw,snapshot=on",
        ]
        p = subprocess.run(
            cmd,
            check=False,
            timeout=limit,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        raw = p.stdout.replace(b"\r", b"")
        if (
            p.returncode
            or b"CONTROL-PASSED\n" not in raw
            or any(
                x in raw
                for x in (b"WARNING:", b"BUG:", b"Kernel panic", b"detected stalls")
            )
        ):
            print(raw[-2200:].decode(errors="replace"))
            raise ValueError("QEMU control failed")
        return raw


def loop():
    cases = [[13], [12, 13], [i for i in range(1, 101) if i != 12] + [12]]
    script = "test -c /dev/mem && cd / && sync\n"
    for indices in cases:
        script += f"""
rm -f /tmp/session.sock /tmp/session.ready /opt/work/rows.db /opt/work/left
/bin/sh /opt/work/boot.sh '{order(indices)}'
echo RESULT
tail -n 1 /tmp/result
echo
"""
    script += """
rm -f /tmp/session.sock /tmp/session.ready /opt/work/rows.db /opt/work/left
/bin/sh /opt/work/boot.sh stop
test "$(cat /tmp/result)" = stopped
test "$(cat /opt/work/teardown)" = done
echo done >/tmp/finished
timeout 15 sh -c "until test -s /tmp/finished; do sleep 0.05; done" && test "$(cat /tmp/finished)" = done
"""
    raw = boot(*map(Path, sys.argv[1:]), script)
    chunks = raw.split(b"RESULT\n")[1:]
    assert len(chunks) == len(cases)
    for indices, chunk in zip(cases, chunks):
        data = json.loads(chunk.splitlines()[0])
        assert [e["index"] for e in data] == indices
        fails = [e for e in data if e["outcome"] != "passed"]
        assert [e["index"] for e in fails] == (
            [13] if indices == [12, 13] else [i for i in indices if i in (7, 99)]
        ), str(fails)[:1000]
        if indices == [12, 13]:
            assert "left=True rows=[(12,)]" in fails[0]["failure"]
        if len(indices) == 100:
            assert data[indices.index(42)]["stdout"] == 270000
        print(
            "QEMU items", len(indices), "expected failures", [e["index"] for e in fails]
        )
    print("session teardown complete")


if __name__ == "__main__":
    loop()
