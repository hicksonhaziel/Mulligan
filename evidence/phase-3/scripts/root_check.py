"""Verify a frozen image or a disposable copy of a mounted ext4 image."""

import os
import re
import subprocess
import sys
from pathlib import Path

PASSES = """Pass 1: Checking inodes, blocks, and sizes
Pass 2: Checking directory structure
Pass 3: Checking directory connectivity
Pass 4: Checking reference counts
Pass 5: Checking group summary information""".splitlines()
JOURNAL = "MULLIGAN_LAB: recovering journal"
SUMMARY = r"MULLIGAN_LAB: \d+/\d+ files \(\d+\.\d% non-contiguous\), \d+/\d+ blocks"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def replay(text, status):
    # Preen can silently correct a damaged group and exit 1.
    require(status == 0 and text.splitlines() == [JOURNAL], "unexpected journal replay")


def report(text, status, live):
    require(status == 0, "read-only check failed")
    lines = [s for s in text.splitlines() if s]
    # Old captures merged stdout and stderr after the check.
    banners = [s for s in lines if re.fullmatch(r"e2fsck [0-9.]+ \([^)]+\)", s)]
    require(len(banners) == 1, "missing or duplicate e2fsck banner")
    lines.remove(banners[0])
    require(lines[:5] == PASSES, "unexpected filesystem passes")
    rest = lines[5:]
    stale = {}
    if live:
        for name in ("blocks", "inodes"):
            match = re.fullmatch(
                rf"Free {name} count wrong \((\d+), counted=(\d+)\)\.",
                rest[0] if rest else "",
            )
            if match:
                require(rest[1:2] == ["Fix? no"], "missing refusal")
                stale[name] = int(match[1]) - int(match[2])
                rest = rest[2:]
    require(
        len(rest) == 1 and re.fullmatch(SUMMARY, rest[0]),
        f"unexpected filesystem report {rest!r}",
    )
    return stale


def check(mode, image):
    require(mode in ("frozen", "unfrozen"), "invalid mode")
    require(image.is_file() and not image.is_symlink(), "expected regular image")
    live = mode == "unfrozen"

    def run(*args):
        result = subprocess.run(
            ["e2fsck", *args, image],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, "LC_ALL": "C"},
            timeout=120,
            check=False,
        )
        print(result.stdout, end="", flush=True)
        return result.stdout, result.returncode

    if live:
        text, rc = run("-p", "-E", "journal_only")
        print(f"replay_exit={rc}", flush=True)
        replay(text, rc)
    text, rc = run("-fn")
    print(f"fsck_exit={rc}", flush=True)
    stale = report(text, rc, live)
    if live:
        # A writable check is safe only on the private copy, and only after
        # examining *all* read-only diagnostics, before any corrections.
        if stale:
            text, rc = run("-fp")
            print(f"totals_exit={rc}", flush=True)
            require(
                rc in (0, 1) and re.fullmatch(SUMMARY, text.rstrip("\n")),
                "unexpected correction",
            )
        text, rc = run("-fn")
        print(f"final_exit={rc}", flush=True)
        report(text, rc, False)
    print(f"root={mode} clean")


if __name__ == "__main__":
    check(sys.argv[1], Path(sys.argv[2]))
