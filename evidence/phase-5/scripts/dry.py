"""Exercise each guest action on its own plain QEMU snapshot."""

import os
import re
import selectors
import subprocess
import tempfile
import time
from pathlib import Path


def one(n, answer, seq=0):
    with tempfile.TemporaryDirectory() as tmp:
        boot = (
            "console=ttyS0 root=/dev/vda rw init=/init panic=-1 reboot=k "
            f"mulligan.disposable=phase4 mulligan.paired=1 mulligan.dry={n}"
        )
        if seq:
            boot += f" mulligan.curve=1 mulligan.seq={seq}"
        args = [
            "qemu-system-x86_64","-M","q35","-accel","tcg","-cpu","max",
            "-smp","2","-m","768" if seq else "512","-nodefaults","-nographic","-no-reboot","-kernel","vmlinuz",
            "-append",boot,"-drive","file=notebook.ext4,if=none,id=root,format=raw,snapshot=on",
            "-device","virtio-blk-pci,drive=root","-serial","stdio",
            "-object",f"memory-backend-file,id=nb,size=4M,mem-path={tmp}/file,share=on",
            "-device","ivshmem-plain,memdev=nb",
        ]  # fmt: skip
        with subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        ) as proc:
            seen = bytearray()
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                until = time.monotonic() + 150
                try:
                    while time.monotonic() < until:
                        if not sel.select(1):
                            continue
                        chunk = os.read(proc.stdout.fileno(), 8192)
                        if not chunk:
                            break
                        seen.extend(chunk)
                        if answer in seen and b"\n" in seen[seen.index(answer) :]:
                            break
                finally:
                    proc.kill()
                    proc.wait()
        text = seen.decode(errors="replace")
        passed = (
            answer in seen
            and b"PAIRED agent=0 busy=1 mapped=2" in seen
            and b"AGENT ready" in seen
            and b"SETTLED" in seen
            and not re.search(
                r"WARNING:|BUG:|EXT4-fs error|panicked at|detected stalls|soft lockup",
                text,
            )
        )
        if (
            seq
            and f"TOUCHED seq={seq} pages={dict(zip([1, 21, 41, 61, 81, 96], [0, 100, 1000, 10000, 100000, 0], strict=True))[seq]}"
            not in text
        ):
            passed = False
        if n != 2 and "Kernel panic" in text:
            passed = False
        print(f"DRY task={n} ok={passed}")
        for line in text.splitlines():
            if (
                line.startswith(("AGENT", "TOUCHED", "PAIRED", "SETTLED", "DRY"))
                or "Kernel panic" in line
            ):
                print(line)
        if not passed:
            print(text[-3000:])
            raise SystemExit(1)


if __name__ == "__main__":
    if (
        Path("notebook.ext4").stat().st_size != 384 << 20
        or not Path("notebook.ext4").is_file()
    ):
        raise ValueError("expected disposable image")
    for case, marker in [
        (1, b"DRY record=ok task=Echo"),
        (3, b"signal=Some(9)"),
        (4, b"DRY record=ok task=Silent"),
        (5, b"DRY record=ok task=Double"),
        (6, b"DRY stopped"),
        (7, b"DRY record=ok task=Fail"),
        (8, b"DRY record=ok task=Empty"),
        (9, b"DRY record=ok task=Long"),
        (10, b"DRY record=ok task=BadBell"),
        (2, b"Kernel panic - not syncing"),
    ]:
        one(case, marker)
    for seq in [1, 21, 41, 61, 81]:
        one(1, b"DRY record=ok task=Echo", seq)
