"""Check the serial transcript against the counter's closed-form sum and VMM reports."""
import ast
import re
from pathlib import Path

LOGS = Path(__file__).resolve().parents[1] / "logs"
WORDS = (64 << 20) // 8


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def values(line):
    return dict(re.findall(r"(\w+)=([a-z0-9]+)", line))


def transcript(mode, failed=False):
    log = (LOGS / f"{mode}.log").read_text()
    require(f"mode={mode}\n" in log and "LACKING" not in log, f"bad setup for {mode}")
    expect = "0 passed; 1 failed" if failed else "1 passed; 0 failed"
    require(expect in log and f"test_exit={101 if failed else 0}\n" in log, mode)
    warnings = re.findall(r"Host warning/error lines before=(\d+) after=(\d+)", log)
    require(len(warnings) == 1 and warnings[0][0] == warnings[0][1], f"host warnings in {mode}")
    if mode != "release":
        require("GUEST uname -r 6.18.66\n" in log, f"wrong guest in {mode}")
        require(re.search(r"mounted filesystem .* ro with ", log), f"root in {mode}")
        require("Kernel panic" not in log and "COUNTER ERROR" not in log, mode)
    return log


def checksum(count):
    indices = WORDS * (WORDS - 1) // 2
    total = 0x9E3779B97F4A7C15 * indices + count * WORDS
    return f"{total % (1 << 64):016x}"


def summary(label, samples, unit):
    ordered = sorted(samples)
    n = len(ordered)
    lo, hi = ordered[(n - 1) // 2], ordered[(99 * n - 1) // 100]
    print(f"{label} n={n} p50={lo} p99={hi} {unit}")


def gate(log, rounds=100):
    lines = iter(line for line in log.splitlines() if line.startswith(
        ("COUNT ", "MARK ", "IMMEDIATE ", "VERIFIED ", "SLEEP ", "CLOCK ")
    ))

    def take(prefix):
        line = next(lines, "")
        require(line.startswith(prefix + " "), f"expected {prefix}, got {line[:80]}")
        return line

    def counter():
        _, pid, count, reported, ns = take("COUNT").split()
        require(reported == checksum(int(count)), "counter sum differs from expected pattern")
        return (int(pid), int(count), reported), int(ns)

    start, when = counter()
    mark = values(take("MARK"))
    require(start == (int(mark["pid"]), 1, mark["checksum"]) and mark["count"] == "1", "mark")
    require(int(mark["clock_ns"]) == when, "wrong initial time")
    require(re.fullmatch(r"[0-9a-f]{64}", mark["hash"]), "invalid RAM digest")
    for n in (1, 2):
        require(values(take(f"IMMEDIATE {n}"))["hash"] == mark["hash"], "immediate mismatch")
    sleeps, times, cold, warm, writes = [], [], [], [], []
    steps = {}
    previous = when
    for n in range(1, rounds + 1):
        dirty, written = counter()
        writes.append(written - previous)
        require(dirty == (start[0], 2, checksum(2)), f"dirty {n}")
        restored, ns = counter()
        require(restored == start and ns >= when, f"wrong guest after {n}")
        cold.append(ns - when)
        previous = ns
        line = take("VERIFIED")
        row = values(line)
        pairs = ast.literal_eval(line.split("steps_us=", 1)[1])
        require([k for k, _ in pairs] == [
            "pause", "quiesce", "validate", "release", "hash", "processor",
            "check", "clocks", "resume"
        ], f"wrong steps at {n}")
        for name, value in pairs:
            steps.setdefault(name, []).append(value)
        other = sum(v for k, v in pairs if k not in ("hash", "check"))
        steps.setdefault("sum excluding hash and check", []).append(other)
        require(int(row["run"]) == n and int(row["released"]) >= 16384, f"bad iteration {n}")
        require(row["hash"] == mark["hash"], f"RAM mismatch {n}")
        require((int(row["pid"]), int(row["count"]), row["checksum"]) == start, f"report {n}")
        times.append(int(row["checked_us"]))
        if n in (1, 2, 3, 100):
            slept = int(take("SLEEP").split()[1])
            later, end = counter()
            clock = values(take("CLOCK"))
            require(int(clock["run"]) == n and int(clock["sleep_ns"]) == slept, "sleep report")
            host = int(clock["host_ns"])
            require(later == start and end >= ns + slept, f"time did not advance at {n}")
            require(slept // 10**9 == host // 10**9 == 1, f"sleep duration at {n}")
            sleeps.append((n, slept, host))
            warm.append(end - ns - slept)
            previous = end
    require(next(lines, None) is None, "unexpected extra observation")
    print(f"{rounds} verified dirty rewinds and two immediate rewinds, PID {start[0]}")
    print("RAM SHA-256", mark["hash"])
    for run, ns, host in sleeps:
        print(f"sleep run={run} guest_ns={ns} host_ns={host}")
    summary("rewind through checked 64 MiB read", times, "us")
    for name, observations in steps.items():
        summary(name, observations, "us")
    summary("mark report to restored count", cold, "ns")
    summary("sleep check less sleep", warm, "ns")
    print(f"warm interval min={min(warm)} max={max(warm)} ns")
    print(f"first write and read {writes[0]} ns")
    summary("subsequent write and read", writes[1:], "ns")


def release():
    memory = transcript("memory")
    row = values(next(s for s in memory.splitlines() if s.startswith("all 268435456 bytes: ")))
    require(row["mark"] == row["after"] != row["dirty"], "module read after release")
    require(int(row["released"]) >= 16384, "insufficient changes")
    print("module read returned to the mark after", row["released"], "pages")
    text = transcript("release")
    for count in (0, 1000):
        rows = re.findall(rf"release run=(\d+) size=1073741824 pages={count} ns=(\d+)", text)
        require([int(n) for n, _ in rows] == list(range(1, 11)), "incomplete release measurements")
        summary(f"1 GiB release with {count} pages", [int(ns) for _, ns in rows], "ns")


def controls():
    reasons = {
        "page": "writable pages remain after release",
        "register": "general register mismatch",
        "still": "TSC outside host interval",
        "offset": "TSC outside host interval",
        "wall": "register restore wrote RAM",
        "release-error": "cannot release guest memory: Invalid argument (os error 22)",
    }
    for mode, reason in reasons.items():
        log = transcript(mode, failed=mode != "release-error")
        n = 2 if mode == "offset" else 1
        require(f"REFUSED case={mode} run={n} paused=true error={reason}" in log, mode)
        require(re.findall(r"^VERIFIED run=(\d+)", log, re.M) == (["1"] if n == 2 else []), mode)
        if mode == "release-error":
            require("PARKED release failed and the guest has not resumed" in log, mode)
        print(f"{mode} refused on rewind {n}")
    tlb = transcript("tlb")
    require(re.findall(r"^VERIFIED run=(\d+)", tlb, re.M) == ["1", "2", "3"], "TLB control")
    print("omitted translation flush undetected in 3 rewinds")


if __name__ == "__main__":
    logs = ["gate", "memory", "release", "page", "register", "still", "offset", "wall",
            "release-error", "tlb"]
    headers = {(LOGS / f"{name}.log").read_text().split("mode=", 1)[0] for name in logs}
    require(len(headers) == 1, "host kernel, test executable or boot inputs differ")
    gate(transcript("gate"))
    release()
    controls()
