"""Replay the wide load, console boundaries and the KVM regression offline."""

import ast
import hashlib
import re
import subprocess
from pathlib import Path
from statistics import median

from clock import digest, read, require, rows

HERE = Path(__file__).resolve().parent

OLD = HERE.parents[1]
STEPS = [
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
]
DANGER = r"WARNING:|BUG:|detected stalls|soft lockup|hard LOCKUP|blocked for more than|COUNTER ERROR"


def host(text):
    require(rows(r"Clock source after=(.*)", text) == ["tsc"], "clock")
    [(before, after)] = rows(r"Host warning/error lines before=(\d+) after=(\d+)", text)
    warnings = rows("HOST (.*)", text)
    require(int(after) - int(before) == len(warnings), "host warning count")
    for line in warnings:
        require(not re.search("kvm|virtax_host|BUG|WARNING", line, re.IGNORECASE), line)
        require(
            re.fullmatch(
                r"\[ *[0-9.]+\] (kauditd_printk_skb: [0-9]+ callbacks suppressed|hrtimer: interrupt took [0-9]+ ns|perf: interrupt took too long .*|workqueue: .* hogged CPU .*)",
                line,
            ),
            line,
        )
        print(line)


def console(text, count, panic=False):
    [(kernel, cuts)] = rows(r"CONSOLE kernel=(\d+) cuts=(\d+)", text)
    seen = [0, 0]
    previous = 0
    for line in text.splitlines():
        if line.startswith(("CUT", "KERNEL")):
            m = re.fullmatch(r"(KERNEL|CUT) run=(\d+) (.+)", line)
            require(m and previous <= int(m[2]) <= count, line)
            previous = int(m[2])
            cut = m[1] == "CUT"
            if cut:
                require(
                    isinstance(ast.literal_eval(m[3]), str) and ast.literal_eval(m[3]),
                    line,
                )
            seen[cut] += 1
    require(seen == [int(kernel), int(cuts)], "console totals")
    require(not re.search(DANGER, text), "guest diagnostic")
    require(text.count("Kernel panic") == (20 if panic else 0), "panic count")
    return seen


def case(name, count):
    text = read(name + "-framed")
    require(
        text.startswith("7.0.0-56-generic\n") and rows(r"CASE (.+)", text) == [name],
        name,
    )
    require(digest(text, "rewind_lab") == digest(read("checks"), "rewind_lab"), name)
    for file in ["../phase1/vmlinuz", "framed.ext4"]:
        require(digest(text, file) == digest(read("root-framed"), file), file)
    require(
        text.count("GUEST uname -r 6.18.66") == 1
        and f"Brought up 1 node, {2 if name == 'fall' else 1} CPU" in text,
        name,
    )
    require(
        rows(r"test_exit=(.*)", text) == ["0"]
        and "test result: ok. 1 passed" in text
        and "FAILED" not in text,
        name,
    )
    host(text)
    kernel, cuts = console(text, count, name == "panic")
    print(f"{name}  kernel {kernel}, cuts {cuts}")
    return text


def load(text, count):
    seed = 1374496523
    require(
        rows(r"LOAD (.+)", text) == [f"seed={seed} rounds={count} full_every=25"],
        "seed",
    )
    require(len(rows("MARK hash=[a-f0-9]{64}", text)) == 1, "mark")
    [(initial, marked)] = rows(r"AT_MARK loops=(\d+) forks=(\d+)", text)
    require(int(initial) // 16 == int(marked), "progress at mark")
    data = rows(r"(?:BOTH|WORK|CHECK) .*", text)
    require(
        len(data) == 3 * count + 1 and re.fullmatch(r"BOTH 0 \d+ \d+", data[0]), "count"
    )
    fast = []
    crossed = 0
    for n in range(1, count + 1):
        seed ^= (seed << 13) & 0xFFFFFFFF
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xFFFFFFFF
        label = f"round {n}"
        full = n in (1, count) or n % 25 == 0
        answer, work, check = data[3 * n - 2 : 3 * n + 1]
        require(re.fullmatch(rf"BOTH {seed} \d+ \d+", answer), label)
        m = re.fullmatch(
            rf"WORK run={n} loops=(\d+) forks=(\d+) rewind_us=(\d+) answered_us=(\d+) steps_us=(.+)",
            work,
        )
        require(m, label)
        loops, forks, rewind, answered = map(int, m.groups()[:4])
        times = ast.literal_eval(m[5])
        require(
            [k for k, _ in times] == STEPS
            and all(type(t) is int and t >= 0 for _, t in times),
            label,
        )
        require(
            loops // 16 == forks
            and loops >= int(initial)
            and answered >= rewind >= sum(t for _, t in times) > 0,
            label,
        )
        crossed += forks > int(marked)
        c = re.fullmatch(
            rf"CHECK run={n} delay_us={seed % 300000} nonce={seed} pages=([1-9]\d*) full={str(full).lower()}",
            check,
        )
        require(c, label)
        if not full:
            fast.append((rewind, answered, int(c[1]), *dict(times).values()))
    require(rows(r"CROSSED runs=(\d+)", text) == [str(crossed)], "crossed")
    require(count != 1000 or crossed >= 200, "fork coverage")
    return crossed, fast


def summary(name, count):
    crossed, fast = load(case(name, count), count)
    print(
        f"{count} ordered rounds, {count - len(fast)} full, {crossed} past fork and mapping drop"
    )
    if count == 1000:
        print("fast rounds, median / nearest-rank p99, microseconds except pages")
        for key, values in zip(
            ["rewind", "answered", "pages", *STEPS], zip(*fast), strict=True
        ):
            print(key, median(values), sorted(values)[(99 * len(values) - 1) // 100])


def survival(name):
    text = case(name, 20)
    fall = name == "fall"
    event = "PowerOff source=power" if fall else "Reset source=keyboard"
    data = rows(r"(?:FALL|BOTH|SURVIVED) .*", text)
    if not fall:
        require(
            text.count("Kernel panic - not syncing: sysrq triggered crash") == 20, name
        )
    hashes = set()
    for i in range(1, 21):
        if fall:
            require(data.pop(0) == f"FALL run={i} parked=true unmark=refused", name)
        require(data.pop(0) == f"BOTH {i} 1 0", name)
        m = re.fullmatch(
            rf"SURVIVED case={name} run={i} event={event} pages=[1-9]\d* hash=([a-f0-9]{{64}})",
            data.pop(0),
        )
        require(m, name)
        hashes.add(m[1])
    require(not data and len(hashes) == 1, name)
    print(f"{name}  20 recoveries, one hash")


def environment():
    image = read("root-framed")
    for p in [OLD / "scripts/load.c", HERE / "load.patch"]:
        require(
            hashlib.sha256(p.read_bytes()).hexdigest() == digest(image, p.name), p.name
        )
    source = subprocess.check_output(
        ["patch", "-s", "-o", "-", OLD / "scripts/load.c", HERE / "load.patch"]
    )
    require(hashlib.sha256(source).hexdigest() == digest(image, "framed.c"), "framed.c")
    require(
        digest(image, "../phase1/vmlinuz")
        == digest((OLD / "logs/root.log").read_text(), "../phase1/vmlinuz"),
        "kernel",
    )
    tests = read("checks")
    offline = read("offline")
    [extra] = rows(r"test result: ok\. (\d+) passed; .*", offline)
    counts = lambda s: list(map(int, re.findall(r"test result: ok\. (\d+) passed", s)))
    require(
        int(extra) >= 7
        and sum(counts(tests)) == 284 + int(extra)
        and "--prove" in tests
        and "FAILED" not in tests,
        "crate tests",
    )
    reg = read("regress")
    host(reg)
    for binary in ("virtax_vmm", "carry", "save_cost"):
        require(digest(tests, binary) == digest(reg, "../phase2/" + binary), binary)
    require(
        counts(reg) == [4, 2, 1, 1, 3]
        and "LACKING" not in reg
        and "FAILED" not in reg
        and not re.search(DANGER, reg),
        "regression",
    )
    for test in [
        "a_split_access_and_a_rep_string_held_at_their_first_part_give_each_byte_once",
        "a_start_whose_thread_cannot_be_made_ends_the_threads_it_had_made",
    ]:
        require("settle_tests::" + test in reg, test)
    print(sum(counts(tests)), "crate tests, 4 KVM, 2 settle, 2 save, 3 carry")


if __name__ == "__main__":
    summary("sample", 10)
    survival("fall")
    survival("panic")
    summary("wide", 1000)
    environment()
