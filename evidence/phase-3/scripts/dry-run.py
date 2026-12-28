"""Drive the Phase 3 guest in plain QEMU: no Virtax, no mark, no rewind.

A step that fails here is a fault of the guest or of the test, not of ours.

    python3 dry-run.py KERNEL IMAGE ORDERS [SECONDS]

ORDERS are the letters init.c reads, for example "vm" (check, then format).
The image is never changed: QEMU keeps the writes in a temporary file.
"""

import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time


def main():
    kernel, image, orders = sys.argv[1:4]
    limit = float(sys.argv[4]) if len(sys.argv) > 4 else 90
    live = orders.startswith("live-")
    orders = orders.removeprefix("live-")
    expected = {
        "v": "empty amcheck=ok",
        "m": "formatted label=REPLACED",
        "f": "full",
        "d": r"removed rc=[01]",
        "i": "inserted 7 checkpoint",
        "k": "kept 301 direct=written",
        "u": "kept 301,302 direct=ok",
    }
    if not os.path.isfile(image) or os.stat(image).st_size != 384 << 20:
        raise ValueError("expected a 384 MiB test image")
    with open(image, "rb") as source:
        source.seek(1144)
        if source.read(12) != b"MULLIGAN_LAB":
            raise ValueError("missing test label")
    monitor = os.path.join(tempfile.mkdtemp(), "monitor")
    boot = (
        "console=ttyS0 root=/dev/vda rw init=/init panic=-1 "
        "mulligan.disposable=phase3 sysrq_always_enabled"
    )
    if live:
        boot += " mulligan.unfrozen=1"
    guest = subprocess.Popen(
        ["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg",
         "-cpu", "max", "-m", "512", "-nodefaults", "-nographic", "-no-reboot",
         "-kernel", kernel, "-append", boot,
         "-drive", f"file={image},if=none,id=root,format=raw,snapshot=on",
         "-device", "virtio-blk-pci,drive=root", "-serial", "stdio",
         "-monitor", f"unix:{monitor},server,nowait"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )  # fmt: skip
    seen = bytearray()

    def read():
        while chunk := os.read(guest.stdout.fileno(), 4096):
            seen.extend(chunk)

    threading.Thread(target=read, daemon=True).start()

    def wait(label, start, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end and guest.poll() is None:
            for text in (label, b"COUNTER ERROR"):
                at = seen.find(text, start)
                if at >= 0 and seen.find(b"\n", at) >= 0:
                    return text == label
            time.sleep(0.05)
        return None

    result = 0
    try:
        if not wait(b"DISK live " if live else b"DISK frozen", 0, 240):
            print(seen.decode(errors="replace"))
            return 1
        status = seen.split(b"DISK ")[-1].splitlines()[0].decode()
        print("ROOT", status)
        if live and int(status.split("=")[1]) < 1024:
            return 1
        for order in orders:
            start, began = len(seen), time.monotonic()
            guest.stdin.write(
                struct.pack("<cI", b"i", 7) if order == "i" else order.encode()
            )
            guest.stdin.flush()
            answered = wait(b"DISK ", start, limit)
            took = time.monotonic() - began
            print(f"ORDER {order} answered={answered} seconds={took:.1f}")
            if answered is None and guest.poll() is None:
                # Ask the guest kernel which tasks are blocked, and where.
                with socket.socket(socket.AF_UNIX) as keys:
                    keys.connect(monitor)
                    keys.sendall(b"sendkey alt-sysrq-w\n")
                    time.sleep(5)
            print(seen[start:].decode(errors="replace").strip())
            response = seen[start:].decode(errors="replace").replace("\r", "")
            if (
                not answered
                or not re.search(
                    "^DISK " + expected[order] + "$", response, re.MULTILINE
                )
                or (order == "f" and " ENOSPC" not in response)
                or re.search(
                    r"COUNTER ERROR|Kernel panic|BUG:|^\[\s*[\d.]+\].*WARNING:|detected stalls|soft lockup|hard LOCKUP|blocked for more than|SLOW order",
                    seen.decode(errors="replace"),
                    re.MULTILINE,
                )
            ):
                result = 1
                break
    finally:
        guest.kill()
        guest.wait()
        if os.path.exists(monitor):
            os.unlink(monitor)
        os.rmdir(os.path.dirname(monitor))
    return result


if __name__ == "__main__":
    sys.exit(main())
