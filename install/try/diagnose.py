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
    "end of stream": (
        "failed to fill whole buffer",
        "unexpected eof",
        "connection reset",
        "broken pipe",
    ),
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


# A failed session can park the guest. The VMM records why on the host,
# sometimes with private details alongside. Emit only these fixed strings.
RUN_CLUES = (
    "the local run ended",
    "machine stopped",
    "guest stopped",
    "controller disconnected",
    "expected a mark bell",
    "missing fresh mark",
    "invalid or duplicate bell",
    "missing unmark",
    "a processor has ended",
    "stale mark",
    "scratch",
    "put-away",
    "module-backed ram",
    "release guest memory",
    "retained page",
    "private page",
    "identical but private",
    "checking processor",
    "restoring processor",
    "xsave",
    "msr",
    "tsc",
    "clock",
    "kvm",
    "differs",
    "mismatch",
    "os error",
    "no space left",
    "cannot allocate memory",
    "resource temporarily unavailable",
)


# Where a readback differed. The place is public. The values are not.
PLACE = re.compile(
    r"(general registers|special registers|mp state|xsave|xcrs|debug registers"
    r"|lapic|pending events) byte (0x[0-9a-f]{1,4}): expected"
    r"|(msr) (0x[0-9a-f]{1,8}): expected"
    r"|(tsc deadline) expected"
)


# A new line in the host's kernel log ends the audit. Its words say which
# driver spoke. Numbers, addresses and names with digits stay private.
def masked(line):
    # A register's number and value say nothing about this host.
    known = re.search(r"Unhandled (RD|WR)MSR\(0x[0-9a-f]+\)( = 0x[0-9a-f]+)?$", line)
    if known:
        return "register " + known[0]
    line = re.sub(r"^\[[ 0-9.]+\] *", "", line)
    line = re.sub(r"(?<!\S)([a-z_]+)[0-9]{1,2}(:?)(?!\S)", r"\1\2", line)
    line = re.sub(r"\S*[0-9@/]\S*", "N", line)
    return re.sub(r"[^A-Za-z_:,.()=<>\[\] -]", "?", line)[:160]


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
        "vmm",
        "release",
        "kernel",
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
        ("VMM", "vmm"),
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
        if label in ("VMM", "command"):
            for line in messages.splitlines():
                if label == "VMM" and "error" not in line:
                    continue
                for clue in RUN_CLUES:
                    if clue in line:
                        print(label, "error mentions", clue)
                for match in PLACE.finditer(line):
                    print(label, "error names", *filter(None, match.groups()))
    for line in read(folder / "added-warnings").decode("utf-8", "replace").splitlines():
        print("host kernel warned:", masked(line))
    for line in read(folder / "guest-warned").decode("utf-8", "replace").splitlines():
        print("guest kernel warned:", masked(line))
    for key in ("machine", "disk", "settings"):
        before, after = (folder / (when + "-" + key) for when in ("begin", "check"))
        if before.exists() and after.exists():
            print(key, "unchanged" if read(before) == read(after) else "changed")
    for line in read(folder / "audit.log").splitlines():
        if re.fullmatch(rb"exit [0-9]{1,3}", line):
            print("Suite command", line.decode())
        if re.fullmatch(
            rb"Same register warnings as [a-z ]+[0-9]+, [a-z ]+[0-9]+", line
        ):
            print(line.decode())


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
