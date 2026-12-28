"""Check the lab transcript without a VM or network connection."""

import ast
import hashlib
import re
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
LOG = HERE.parent / "logs"
HEX = r"[0-9a-f]{64}"


def read(name):
    return (LOG / f"{name}.log").read_text()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def checksum(text, filename):
    lines = re.findall(rf"^({HEX})  {re.escape(filename)}$", text, re.MULTILINE)
    require(len(lines) == 1, filename)
    return lines[0]


def case(name, failure=False):
    text = read(name)
    require(f"\nCASE {name}\n" in text, name)
    require(text.startswith("7.0.0-56-generic\n"), name)
    require(
        checksum(text, "rewind_lab") == checksum(read("checks"), "rewind_lab"), name
    )
    require(
        checksum(text, "../phase1/vmlinuz")
        == checksum(read("root"), "../phase1/vmlinuz"),
        name,
    )
    if name in ("half", "msr", "xsave", "nohash", "smoke"):
        require(
            checksum(text, "../phase1/root.ext4")
            == checksum(read("half"), "../phase1/root.ext4"),
            name,
        )
    else:
        require(
            checksum(text, "load.ext4") == checksum(read("root"), "load.ext4"), name
        )
    require(
        re.findall(r"^test_exit=(\d+)$", text, re.MULTILINE)
        == ["101" if failure else "0"],
        name,
    )
    require("Host warning/error lines before=9 after=9" in text, name)
    require(
        "COUNTER ERROR" not in text
        and (name == "rpc" or "GUEST uname -r 6.18.66" in text),
        name,
    )
    require(
        ("test result: FAILED" if failure else "test result: ok. 1 passed") in text,
        name,
    )
    return text


def load(name, count, cpus):
    text = case(name)
    require(f"Brought up 1 node, {cpus} CPU" in text, name)
    seed = 1374496523
    require(f"LOAD seed={seed} rounds={count} full_every=25" in text, name)
    require(len(re.findall(rf"^MARK hash={HEX}$", text, re.MULTILINE)) == 1, name)
    rows = [s for s in text.splitlines() if s.startswith(("CHECK ", "BOTH "))]
    require(len(rows) == count * 2 + 1 and rows[0].startswith("BOTH 0 "), name)
    full = 0
    pages = []
    for i in range(1, count + 1):
        seed ^= (seed << 13) & 0xFFFFFFFF
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xFFFFFFFF
        proof = i in (1, count) or i % 25 == 0
        full += proof
        label = f"{name} round {i}"
        require(re.fullmatch(rf"BOTH {seed} \d+ \d+", rows[2 * i - 1]), label)
        expect = rf"CHECK run={i} delay_us={seed % 8000} nonce={seed} pages=(\d+) full={str(proof).lower()}"
        match = re.fullmatch(expect, rows[2 * i])
        require(match and int(match[1]) > 0, label)
        pages.append(int(match[1]))
    print(
        f"{name}  {count} ordered pairs, {full} full checks, {min(pages)}..{max(pages)} pages released"
    )


def death(name, event, source):
    text = case(name)
    require(text.count("GUEST uname -r") == 1, name)
    if name == "panic":
        require(
            text.count("Kernel panic - not syncing: sysrq triggered crash") == 20, name
        )
    if name == "triple":
        require("reboot=t" in text, name)
    rows = [s for s in text.splitlines() if s.startswith(("BOTH ", "SURVIVED "))]
    require(len(rows) == 40, name)
    hashes = set()
    for n in range(1, 21):
        require(rows[2 * n - 2] == f"BOTH {n} 1 0", name)
        expect = rf"SURVIVED case={name} run={n} event={event} source={source} pages=[1-9]\d* hash=({HEX})"
        match = re.fullmatch(expect, rows[2 * n - 1])
        require(match, f"{name} round {n}")
        hashes.add(match[1])
    require(len(hashes) == 1, name)
    print(f"{name}  20 returns via {source}, one hash and one boot")


def controls():
    before = read("trial-held")
    require(
        "test_exit=0" in before and "BOTH 0 " not in before, "original missed fault"
    )
    print("held  first test missed the stale queue without a completed read")
    for name, error in {
        "held": "root queue 0:",
        "queue": "root queue 0:",
        "ioapic": "IOAPIC byte 0x10:",
        "serial": "serial state differs",
        "early": "device active before RAM proof",
        "msr": "MSR 0xc0000081:",
        "xsave": "XSAVE byte 0xa0:",
        "end": "machine ended instead of parking: Some(PowerOff)",
        "t3": "TSC outside host interval",
    }.items():
        text = case(name, True)
        if name == "end":
            require(error in text, name)
        elif name in ("msr", "xsave"):
            require(
                f"REFUSED case={name} run=1 paused=true error=checking processor 0: {error}"
                in text,
                name,
            )
        else:
            n = 2 if name == "t3" else 1
            require(f"REFUSED {name} run={n} parked=true: {error}" in text, name)
        print(f"{name}  expected failure, {error.rstrip(':')}")
    text = case("half")
    total, left = map(int, re.findall(r"HALF held=(\d+) retained=(\d+)", text)[0])
    require(total > 1 and left == total - total // 2, "half release")
    require(
        "Invalid argument (os error 22)" in text and "PARKED release failed" in text,
        "half",
    )
    print(f"half  {total - left} of {total} dropped, EINVAL and parked")
    probe = read("probe")
    require(
        checksum(probe, "virtax_vmm") == checksum(read("checks"), "virtax_vmm"),
        "KVM test",
    )
    require(probe.count("TSC_ADJUST marked=0 guest_write=7") == 3, "guest write")
    _, clean, tlb, adjust = re.split(
        r"^CASE (?:clean|tlb|adjust)$", probe, flags=re.MULTILINE
    )
    require(
        "TSC_ADJUST restored=0" in clean
        and "before=0 staged=0 after_entry=1" in clean
        and "exit 0" in clean,
        "clean",
    )
    require(
        "no guest TLB flush" in tlb and "after_entry=0" in tlb and "exit 101" in tlb,
        "tlb",
    )
    require(
        "TSC_ADJUST restored=7" in adjust
        and "TSC_ADJUST differs" in adjust
        and "exit 101" in adjust,
        "adjust",
    )
    print("KVM  flushes 1 vs 0, TSC_ADJUST 0 vs 7")


def counter(name, rounds):
    text = case(name)
    mark = re.search(
        rf"MARK pid=(\d+) count=(\d+) checksum=(\w+) clock_ns=(\d+) hash=({HEX})", text
    )
    require(mark, name)
    require("UNMARKED stale handle refused, VM running" in text, name)
    digest = mark[5] if name == "smoke" else ""
    rows = re.findall(
        r"^VERIFIED run=(\d+) pid=(\d+) count=(\d+) checksum=(\w+) hash=(\w*) "
        r"released=(\d+) checked_us=(\d+) steps_us=(.*)$",
        text,
        re.MULTILINE,
    )
    require(len(rows) == rounds, name)
    elapsed, steps, scan = [], [], []
    counts = re.findall(
        r"^COUNT (\d+) (\d+) (\w+) (\d+)\nVERIFIED ", text, re.MULTILINE
    )
    require(len(counts) == rounds, name)
    for i, row in enumerate(rows, 1):
        require(row[:5] == (str(i), mark[1], mark[2], mark[3], digest), name)
        require(counts[i - 1][:3] == row[1:4] and int(row[5]) >= 16384, name)
        scan.append((int(counts[i - 1][3]) - int(mark[4])) / 1e6)
        elapsed.append(int(row[6]) / 1000)
        times = ast.literal_eval(row[7])
        require(
            [k for k, _ in times]
            == [
                "pause",
                "quiesce",
                "validate",
                "release",
                "hash",
                "devices",
                "processor",
                "check",
                "clocks",
                "resume",
            ],
            name,
        )
        steps.append(sum(us for _, us in times) / 1000)
    require(text.count("CLOCK run=") == 3, name)
    print(
        f"{name}  {rounds} rounds, medians in ms, VMM steps {median(steps):.3f}, "
        f"guest scan {median(scan):.3f}, through read {median(elapsed):.3f}"
    )


def orders():
    text = case("rpc")
    mark = re.search(rf"RPC no_mark busy stale_mark pause_refused mark=({HEX})", text)
    rows = re.findall(
        r"^RPC rewind=(\d+) pages=\d+ steps=10 digest=(\w*)$", text, re.MULTILINE
    )
    require(mark and rows == [("1", ""), ("2", mark[1]), ("3", mark[1])], "RPC cadence")
    require(
        "RECOVERED failed mark resumed and a new mark was possible" in case("capture"),
        "mark",
    )
    print(
        "orders  three refusals, periodic and explicit proofs, failed capture recovered"
    )


def environment():
    for name in ("anon", "first"):
        text = read(name)
        require(
            checksum(text, "first.c")
            == hashlib.sha256((HERE / "first.c").read_bytes()).hexdigest(),
            name,
        )
        binaries = re.findall(rf"^({HEX})  first$", text, re.MULTILINE)
        require(len(binaries) == 2 and binaries[0] == binaries[1], name)
        require(text.count("verified every page") == 2, name)
        outer, inner = map(int, re.findall(r"pass=1 pages=16384 ns=(\d+)", text))
        print(
            f"{name}  first stores {outer / 1e6:.3f} ms outer, {inner / 1e6:.3f} ms inner, {inner / outer:.2f}x"
        )
    require(
        checksum(read("root"), "load.c")
        == hashlib.sha256((HERE / "load.c").read_bytes()).hexdigest(),
        "load.c",
    )
    tests = read("checks")
    passed = sum(map(int, re.findall(r"test result: ok. (\d+) passed", tests)))
    require(
        passed == 284 and "FAILED" not in tests and "--prove" in tests, "crate tests"
    )
    reg = read("regress")
    for binary in ("carry", "save_cost", "virtax_vmm"):
        require(checksum(tests, binary) == checksum(reg, "../phase2/" + binary), binary)
    require("LACKING" not in reg and "FAILED" not in reg, "KVM regression")
    require(
        re.findall(r"test result: ok. (\d+) passed", reg) == ["4", "1", "1", "3"],
        "regression counts",
    )
    require("kvm-clock" in read("kernel"), "clock cleanup")
    print(f"regression  {passed} crate tests, 4 KVM tests, 2 save cases, 3 carry tests")


if __name__ == "__main__":
    load("load", 1000, 1)
    load("two", 10, 2)
    death("power", "PowerOff", "power")
    death("reboot", "Reset", "keyboard")
    death("triple", "Reset", "KVM")
    death("panic", "Reset", "keyboard")
    orders()
    controls()
    counter("nohash", 5)
    counter("smoke", 3)
    environment()
