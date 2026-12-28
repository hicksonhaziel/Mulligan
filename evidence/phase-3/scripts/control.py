"""Copy a mounted ext4 root from plain QEMU. No Virtax, no mark, no rewind.

    python3 control.py KERNEL IMAGE OUT

Shows what e2fsck says about a disk that was copied while it was mounted, once
without a freeze and once with one. IMAGE is never changed.
"""

import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time


def show(*args):
    done = subprocess.run(args, check=False, capture_output=True, text=True)
    text = "\n".join(
        line for line in (done.stdout + done.stderr).splitlines() if line.strip()
    )
    print("$", " ".join(os.path.basename(a) for a in args))
    print(text)
    print("exit", done.returncode, flush=True)
    return done.returncode, text


def totals(image):
    """Free totals from the superblock and the sum over the group descriptors."""
    text = subprocess.run(
        ["dumpe2fs", image], check=True, capture_output=True, text=True
    ).stdout
    head = [
        int(re.search(rf"^Free {w}:\s+(\d+)", text, re.MULTILINE)[1])
        for w in ("blocks", "inodes")
    ]
    groups = re.findall(r"^  (\d+) free blocks, (\d+) free inodes", text, re.MULTILINE)
    summed = [sum(int(g[i]) for g in groups) for i in (0, 1)]
    print(
        f"TOTALS {os.path.basename(image)} superblock={head} groups={summed}",
        flush=True,
    )
    return head, summed


class Guest:
    def __init__(self, kernel, disk, live):
        self.monitor = os.path.join(tempfile.mkdtemp(), "monitor")
        boot = (
            "console=ttyS0 root=/dev/vda rw init=/init panic=-1 "
            "mulligan.disposable=phase3 sysrq_always_enabled"
            + (" mulligan.unfrozen=1" if live else "")
        )
        self.qemu = subprocess.Popen(
            ["qemu-system-x86_64", "-M", "q35", "-accel", "tcg", "-cpu", "max",
             "-m", "512", "-nodefaults", "-nographic", "-no-reboot",
             "-kernel", kernel, "-append", boot,
             "-drive", f"file={disk},if=none,id=root,format=raw",
             "-device", "virtio-blk-pci,drive=root", "-serial", "stdio",
             "-monitor", f"unix:{self.monitor},server,nowait"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )  # fmt: skip
        self.seen = bytearray()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while chunk := os.read(self.qemu.stdout.fileno(), 4096):
            self.seen.extend(chunk)

    def wait(self, label, start=0, seconds=240):
        end = time.monotonic() + seconds
        while time.monotonic() < end and self.qemu.poll() is None:
            at = self.seen.find(label, start)
            if at >= 0 and self.seen.find(b"\n", at) >= 0:
                return self.seen[at:].splitlines()[0].decode()
            time.sleep(0.002)
        print(self.seen.decode(errors="replace"))
        raise SystemExit("no answer")

    def order(self, data, label):
        start = len(self.seen)
        self.qemu.stdin.write(data)
        self.qemu.stdin.flush()
        return self.wait(label, start)

    def ask(self, command):
        with socket.socket(socket.AF_UNIX) as line:
            line.connect(self.monitor)
            line.settimeout(20)
            got = b""
            while b"(qemu) " not in got:
                got += line.recv(4096)
            line.sendall(command.encode() + b"\n")
            got = b""
            while b"(qemu) " not in got:
                got += line.recv(4096)

    def copy(self, disk, to):
        self.ask("stop")  # waits for the disk requests in flight
        shutil.copyfile(disk, to)
        self.ask("cont")

    def end(self):
        self.qemu.kill()
        self.qemu.wait()
        shutil.rmtree(os.path.dirname(self.monitor))


def judge(copy):
    show("e2fsck", "-p", "-E", "journal_only", copy)
    totals(copy)
    show("e2fsck", "-fn", copy)


def main():
    kernel, image, out = sys.argv[1:4]
    os.makedirs(out)

    def path(name):
        return os.path.join(out, name)

    print("== template")
    totals(image)

    print("== mounted, never frozen")
    disk = path("live-disk.ext4")
    shutil.copyfile(image, disk)
    guest = Guest(kernel, disk, True)
    print(guest.wait(b"DISK live "))
    guest.copy(disk, path("live-now.ext4"))
    time.sleep(12)
    guest.copy(disk, path("live-later.ext4"))
    print(guest.order(struct.pack("<cI", b"i", 7), b"DISK inserted"))
    guest.copy(disk, path("live-insert.ext4"))
    guest.end()
    for name in ("live-now", "live-later", "live-insert"):
        print("--", name)
        judge(path(name + ".ext4"))

    print("== the same guest, frozen")
    disk = path("frozen-disk.ext4")
    shutil.copyfile(image, disk)
    guest = Guest(kernel, disk, False)
    print(guest.wait(b"DISK frozen"))
    guest.copy(disk, path("frozen.ext4"))
    guest.end()
    totals(path("frozen.ext4"))
    show("e2fsck", "-fn", path("frozen.ext4"))

    print("== repair only what e2fsck -p may repair, then check again")
    fixed = path("live-now-fixed.ext4")
    shutil.copyfile(path("live-now.ext4"), fixed)
    show("e2fsck", "-fp", fixed)
    totals(fixed)
    show("e2fsck", "-fn", fixed)


main()
