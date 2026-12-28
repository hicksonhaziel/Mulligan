"""Replay the controller and guest evidence without running KVM."""

import hashlib
import re
import sys
from pathlib import Path

LOGS = Path(__file__).resolve().parents[1] / "logs"
DISK = LOGS.parents[1] / "phase-3"
ECHO = "Echo B 3 Passed"
KILL = "Kill T 4 Timeout"
LOST = "Silent T 3 Timeout"


def require(ok, where):
    if not ok:
        raise ValueError(where)


def read(name):
    return (LOGS / (name + ".log")).read_text()


def rows(text, prefix):
    return [line for line in text.splitlines() if line.startswith(prefix)]


def expect(text, expr):
    require(len(re.findall(expr, text, re.MULTILINE)) == 1, expr)


def sequence(text, n, offline):
    tail = (
        [KILL, ECHO, LOST, ECHO, "Double D 3 Invalid", ECHO]
        if offline
        else ["Panic F 2 Crashed", ECHO, KILL, ECHO, LOST, ECHO]
    )
    wanted = [ECHO] * n + tail
    result = rows(text, "RESULT")
    require(len(result) == len(wanted), "record count")
    for i, (entry, line) in enumerate(zip(wanted, result, strict=True), 1):
        task, event, state, verdict = entry.split()
        require(
            line
            == f"RESULT seq={i} epoch={i} task={task} event={event} state={state} verdict={verdict}",
            line,
        )
    expect(text, f"^JOBS ordinary={n} records={n + 6} offline={str(offline).lower()}$")
    if offline:
        expect(text, "^AGENT signal=9$")
        print(
            f"fork ordinary={n} total={n + 6} kill=timeout missing=timeout duplicate=invalid"
        )
        return
    pairs = rows(text, "BOUNDARY")
    require(len(pairs) == len(wanted), "boundary count")
    ordered = [s for s in text.splitlines() if s.startswith(("RESULT", "BOUNDARY"))]
    require(
        ordered[::2] == result and ordered[1::2] == pairs, "result outside boundary"
    )
    proofs = 0
    for i, (line, entry) in enumerate(zip(pairs, wanted, strict=True), 1):
        full = i == 1 or i % 100 == 0 or i >= n
        proofs += int(full)
        event = entry.split()[1]
        ms = 0 if i == n + 6 else (3000 if i in (n + 2, n + 4) else 30000)
        require(
            re.fullmatch(
                rf"BOUNDARY job={i} event={event} full={str(full).lower()} released=[1-9]\d* next_ms={ms}",
                line,
            ),
            line,
        )
    expect(
        text,
        rf"^KERNEL run={n + 1} .*Kernel panic - not syncing: sysrq triggered crash",
    )
    expect(text, rf"^KERNEL run={n + 3} AGENT exit=.*signal=Some\(9\)$")
    expect(text, rf"^NOTEBOOK done jobs={n + 6} panics=1$")
    expect(text, r"^NOTEBOOK mark=[0-9a-f]{64} ms=30000$")
    layers = re.findall(
        r"^LAYER name=(\S+) runs=\d+ size=536870912 notebook=0xe0200000 outside=true$",
        text,
        re.MULTILINE,
    )
    require(
        len(layers) == 4 and layers[:2] == layers[2:] and layers[0] != layers[1],
        "memory layers",
    )
    healthy(text)
    print(
        f"vm ordinary={n} total={n + 6} full_ram={proofs} panic=crashed kill=timeout missing=timeout following=passed layers=2"
    )


def healthy(text):
    expect(text, r"^test result: ok\. 1 passed; 0 failed;")
    expect(text, r"^Host warning/error lines before=(\d+) after=\1$")
    expect(text, "^Clock source after=tsc$")
    require(
        not re.search(
            r"WARNING:|BUG:|EXT4-fs error|panicked at|soft lockup|detected stalls|^HOST ",
            text,
            re.MULTILINE,
        ),
        "unexpected diagnostic",
    )


def check_root(control):
    # Apply the original filesystem rules to the full transcript again.
    sys.path.insert(0, str(DISK / "scripts"))
    import root_check

    old = (DISK / "logs/disk-unfrozen.log").read_text()
    digest = re.findall(r"^[0-9a-f]{64}  volume\.\w+/root\.ext4$", old, re.MULTILINE)
    require(len(digest) == 1 and digest[0] in control.splitlines(), "saved original")
    first, body = control.split("\n", 1)
    require(first == digest[0].split()[1] + ": OK", "original before copy")
    journal, body = body.split("replay_exit=0\n")
    root_check.replay(journal, 0)
    report, body = body.split("fsck_exit=0\n")
    require(root_check.report(report, 0, True) == {"blocks": 59, "inodes": 5}, "totals")
    correction, body = body.split("totals_exit=1\n")
    require(re.fullmatch(root_check.SUMMARY, correction.strip()), "refresh")
    final, trailer = body.split("final_exit=0\n")
    root_check.report(final, 0, False)
    require(
        trailer.startswith("root=unfrozen clean\n" + digest[0] + "\n"), "final hash"
    )


def same_file(name, *logs):
    digests = set()
    for log in logs:
        matches = re.findall(
            r"^([0-9a-f]{64})  (?:\S+/)?" + re.escape(name) + "$", log, re.MULTILINE
        )
        require(matches, "missing digest for " + name)
        digests.update(matches)
    require(len(digests) == 1, "inconsistent digest for " + name)


def guards():
    log = read("guards")
    # Compare with the measured sources at 1428708, even if the workspace
    # has since moved on to a different runner.
    for path, digest in [
        (
            "runner/src/main.rs",
            "d18742c7bfbc3850d6aa5132e24c168cb860b443d9f7d7c7dd49d2941968b25b",
        ),
        (
            "notebook/src/lib.rs",
            "2476641f557e934aae5f857ba4b73a48ba30b663a1b5f67c03a119515c8926ee",
        ),
        (
            "evidence/phase-4/scripts/guards.py",
            hashlib.sha256(
                Path(__file__).with_name("guards.py").read_bytes()
            ).hexdigest(),
        ),
    ]:
        require(f"{digest}  {path}" in log.splitlines(), path)
    tests = read("unit-drained")
    outcomes = [line for line in log.splitlines() if "test result:" in line]
    require(
        len(outcomes) == 11
        and all(
            outcomes[i].startswith("0 test result: ok. 9 passed; 0 failed")
            for i in (0, -1)
        ),
        "baseline",
    )
    cases = re.findall(
        r"^fault=(\d+) test=(\w+)\n101 test result: FAILED\. 0 passed; 1 failed;",
        log,
        re.MULTILINE,
    )
    require([int(n) for n, _ in cases] == [1, 2, 3, 4, 5, 6, 7, 9, 10], "host faults")
    require(len({name for _, name in cases}) == 9, "unique guard tests")
    for _, name in cases:
        expect(tests, rf"^test tests::{name} (?:- should panic )?\.\.\. ok$")
    expect(
        read("socket-after"),
        r"the_exit_thread_cannot_coordinate_its_own_rewind \.\.\. ok$",
    )
    print("host test failures with guard removed=9, processor thread refused")


def main():
    guards()
    check_root(read("root-recheck"))
    ordinary = read("ordinary-resume")
    healthy(ordinary)
    expect(ordinary, "^REFUSED ordinary volume has no scratch layer$")
    expect(ordinary, "^ORDINARY running=true guest=ok$")
    expect(ordinary, "^DISK empty amcheck=ok$")
    expect(read("socket-before"), "^ordinary_socket_exit=124$")
    expect(
        read("socket-after"),
        r"ordinary_disk_refuses_probe_and_remains_available \.\.\. ok",
    )
    print("root final scan clean, ordinary disk refused before mark, guest responsive")
    dry = read("drained")
    require(
        sorted(re.findall(r"^DRY task=(\d) ok=True$", dry, re.MULTILINE))
        == list("123456"),
        "guest actions",
    )
    require(
        hashlib.sha256(Path(__file__).with_name("dry.py").read_bytes()).hexdigest()
        in dry,
        "QEMU driver",
    )
    live = read("notebook")
    unit = read("unit-drained")
    same_file("mulligan-host", dry, unit, live)
    same_file("mulligan-agent", dry, unit)
    same_file("notebook.ext4", dry, live)
    same_file("vmlinuz", dry, read("preflight"), live, ordinary)
    same_file("rewind_lab", read("checks-final"), read("socket-after"), live, ordinary)
    same_file("rewind_lab", read("vmm-checks"), read("ordinary"))
    same_file("template.ext4", read("ordinary"), ordinary)
    same_file(
        "notebook.ext4", read("image-final"), read("dry-final"), read("notebook-smoke")
    )
    expect(live, r"^KERNEL run=0 SETTLED dirty_kib=0 running=1$")
    expect(live, r"^KERNEL run=0 AGENT ready gpa=0xe0200000 seen=0$")
    require(
        live.count("AGENT ready") == 1 and live.count("SETTLED dirty_kib") == 1,
        "pending tty output",
    )
    sequence(read("offline-drained"), 1000, True)
    sequence(read("notebook-smoke"), 3, False)
    sequence(live, 1000, False)


if __name__ == "__main__":
    main()
