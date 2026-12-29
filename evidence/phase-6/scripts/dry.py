"""Plain QEMU, one boot per action, no Virtax or rewind."""

import hashlib
import json
import mmap
import os
import selectors
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib
from pathlib import Path

JOB = Path(__file__).with_name("job.sh")
BIN = Path("target/x86_64-unknown-linux-musl/release/mulligan-agent")
SIZE = 4 << 20


def publish(view, command, seq):
    body = b"/tmp\0" + b"".join(s.encode() + b"\0" for s in command)
    crc = zlib.crc32(struct.pack("<5Q", 1, seq, 11, 0, len(body)) + body)
    view[4096:4136] = struct.pack("<5Q", seq, 11, 1, len(body), crc)
    view[4136 : 4136 + len(body)] = body
    view[64:72] = struct.pack("<Q", 1)


def boot(tmp, kernel, seq, command, expected):
    name = tmp / "book"
    with name.open("w+b") as file:
        file.truncate(SIZE)
        view = mmap.mmap(file.fileno(), SIZE)
    view[:24] = struct.pack("<8sQQ", b"MULLIGAN", 3, SIZE)
    args = [
        "qemu-system-x86_64", "-M", "q35", "-accel", "tcg", "-cpu", "max",
        "-smp", "1", "-m", "1024", "-nodefaults", "-nographic", "-no-reboot",
        "-kernel", kernel, "-append",
        "console=ttyS0 root=/dev/vda rw init=/init panic=-1 reboot=k mulligan.commands=3 mulligan.qemu=1",
        "-drive", f"file={tmp}/root,if=none,id=root,format=raw,snapshot=on",
        "-device", "virtio-blk-pci,drive=root", "-serial", "stdio",
        "-object", f"memory-backend-file,id=nb,size=4M,mem-path={name},share=on",
        "-device", "ivshmem-plain,memdev=nb",
    ]  # fmt: skip
    seen = bytearray()
    reply = f"QEMU command seq={seq} status=0 omitted=0 output={expected}".encode()
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    ) as proc:
        try:
            end = time.monotonic() + 120
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                while time.monotonic() < end:
                    if view[128] == 1 and not view[64]:
                        publish(view, command, seq)
                    if sel.select(0.05):
                        data = os.read(proc.stdout.fileno(), 8192)
                        if not data:
                            break
                        seen.extend(data)
                        if reply + b"\r\n" in seen or b"panicked at" in seen:
                            break
        finally:
            proc.kill()
            proc.wait()
    view.close()
    if reply + b"\r\n" not in seen or any(
        x in seen
        for x in [
            b"BUG:",
            b"WARNING:",
            b"panicked at",
            b"detected stalls",
            b"Kernel panic",
            b"EXT4-fs error",
        ]
    ):
        print(seen.decode(errors="replace"))
        raise SystemExit(1)
    print(
        next(
            s
            for s in seen.decode(errors="replace").splitlines()
            if s.startswith("QEMU command")
        )
    )


def main(kernel, alpine):
    layer = (
        alpine
        / json.loads((alpine / "manifest.json").read_text())["layers"][0][
            "digest"
        ].split(":")[1]
    )
    for name, path in [
        ("agent", BIN),
        ("kernel", kernel),
        ("alpine", layer),
        ("job", JOB),
    ]:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(name, digest)
        if name == "alpine":
            assert layer.name == digest
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        tree = tmp / "tree"
        with tarfile.open(layer) as archive:
            # Only BusyBox and its dynamic loader are needed.
            for member in archive:
                if member.name == "bin/busybox" or member.name.startswith(
                    "lib/ld-musl-"
                ):
                    archive.extract(member, tree, filter="data")
        for link in ("cat", "sh", "sync", "sleep", "grep", "dmesg"):
            (tree / "bin" / link).symlink_to("busybox")
        for d in ("dev", "proc", "sys", "tmp"):
            (tree / d).mkdir()
        shutil.copy(BIN, tree / "init")
        shutil.copy(BIN, tree / "mulligan-agent")
        shutil.copy(JOB, tree / "job")
        subprocess.run(
            [
                "mkfs.ext4",
                "-q",
                "-F",
                "-O",
                "^orphan_file",
                "-d",
                tree,
                tmp / "root",
                "192M",
            ],
            check=True,
        )
        preflight = """grep -q 'mulligan.commands=3' /proc/cmdline
test -x /mulligan-agent && test -r /job && test -c /dev/mem && sync
echo present > /tmp/witness
id=$(cat /proc/sys/kernel/random/boot_id)
test -n "$id" && test "$(cat /tmp/witness)" = present
test "$id" = "$(cat /proc/sys/kernel/random/boot_id)"
dmesg > /tmp/kernel.log
test -s /tmp/kernel.log
if grep -Ei 'WARNING:|BUG:|detected stalls|kernel panic|soft lockup' /tmp/kernel.log; then exit 1; fi
echo ready"""
        boot(tmp, kernel, 1, ["/bin/sh", "-ec", preflight], "ready")
        boot(tmp, kernel, 12, ["/bin/sh", "/job", "12"], "done-12")
        boot(tmp, kernel, 13, ["/bin/sh", "-ec", "sleep 1; echo awake"], "awake")
        check = """echo marked > /tmp/mulligan && sync
test "$(cat /tmp/mulligan)" = marked
echo dirty-30 > /tmp/mulligan && sync && test "$(cat /tmp/mulligan)" = dirty-30
echo checked"""
        boot(tmp, kernel, 30, ["sh", "-ec", check], "checked")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
