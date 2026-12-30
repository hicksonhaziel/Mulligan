"""Keep raw output private. Print only action names, counts and fixed labels."""

import re
import sys
from pathlib import Path

ACTION = re.compile(
    rb"(disk|machine) (from-image|wait|list|create|exec|fs|stop|get|start|remove|logs) ([0-9]{1,3})"
)

# Short clues, not diagnoses. A message about memory need not mean OOM.
CLUES = {
    "rate limit": ("rate limit", "too many requests", "toomanyrequests", "429 too"),
    "image pull": ("manifest unknown", "pull access", "failed to pull", "image pull"),
    "registry": ("registry-1.docker.io", "docker.io/library", "auth.docker.io"),
    "permissions": ("permission denied", "operation not permitted", "unauthorized"),
    "capacity": ("insufficient", "no space left", "out of memory", "capacity"),
    "unavailable": ("unavailable", "refused", "unreachable", "no such host"),
    "timeout": ("timeout", "timed out", "deadline exceeded"),
    "bad argument": ("invalid argument", "unexpected argument"),
    "busy": ("busy", "already in use"),
    "not found": ("not found", "no such file"),
    "worker": ("worker", "scheduling"),
    "machine identity": ("confirm ownership", "ambiguous", "replaced machine"),
    "controller": ("controller", "control tool", "the run is lost"),
    "order": ("order failed", "incomplete trial", "misdirected", "job failed"),
    "return": ("rewind", "restore", "mismatch", "disagrees"),
    "kernel diagnostic": (
        "warning:",
        "bug:",
        "panic",
        "detected stalls",
        "soft lockup",
    ),
    "test collection": ("collection", "importerror", "modulenotfounderror"),
    "python error": ("traceback", "exception", "syntaxerror"),
}


def read(path):
    return path.read_bytes() if path.is_file() else b""


def summary(folder):
    steps = read(folder / "steps").splitlines()
    print("Completed CLI calls", len(steps))
    for line in steps:
        match = ACTION.fullmatch(line)
        if match:
            kind, action, code = match.groups()
            print("  vx", kind.decode(), action.decode(), int(code))
    for name in (
        "result.jsonl",
        "error",
        "audit.log",
        "live-returns",
        "returns.raw",
        "added-warnings",
        "kernel-checked",
        "guest-errors",
        "pytest-log",
    ):
        path = folder / name
        if path.is_file():
            print(name, len(path.read_bytes().splitlines()), "lines")
    for label, pattern in (
        ("command", "error"),
        ("CLI", "cli.*"),
        ("audit", "audit.log"),
        ("guest", "kernel"),
        ("pytest", "pytest-log"),
        ("console", "console"),
        ("services", "services"),
    ):
        messages = (
            b"\n".join(read(file) for file in folder.glob(pattern))
            .decode("utf-8", "replace")
            .lower()
        )
        for hint, words in CLUES.items():
            if any(word in messages for word in words):
                print(label, "mentions", hint)
    for key in ("machine", "disk", "settings"):
        before, after = (folder / (when + "-" + key) for when in ("begin", "check"))
        if before.exists() and after.exists():
            print(key, "unchanged" if read(before) == read(after) else "changed")
    for line in read(folder / "audit.log").splitlines():
        if re.fullmatch(rb"exit [0-9]{1,3}", line):
            print("Suite command", line.decode())


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
