"""Check the raw measurements independently of the VMM."""

import re
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parents[1]


def read(name):
    path = HERE / "logs" / (name + ".log")
    return path.read_text()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def rows(text, pattern):
    return re.findall("^" + pattern + "$", text, re.MULTILINE)


def one(text, pattern):
    found = rows(text, pattern)
    require(len(found) == 1, pattern)
    return found[0]


def digest(text, name):
    found = set(rows(text, r"([0-9a-f]{64})  " + re.escape(name)))
    require(len(found) == 1, name)
    return found.pop()


def measured(values):
    ordered = sorted(values)
    return f"{median(ordered) / 1000:.3f}/{ordered[(99 * len(ordered) - 1) // 100] / 1000:.3f}"


def host(name, case, cpus=None):
    text = read(name)
    require(one(text, "CASE (.+)") == case, name)
    require(one(text, "Clock source after=(.*)") == "tsc", name)
    before, after = one(text, r"Host warning/error lines before=(\d+) after=(\d+)")
    require(before == after and not rows(text, "HOST .*"), name)
    for file in ("rewind_lab", "virtax_vmm"):
        require(digest(text, file) == digest(read("build"), file), file)
    require(
        digest(text, "../phase1/vmlinuz")
        == digest(read("preflight"), "../phase1/vmlinuz"),
        name,
    )
    if cpus:
        require(f"Brought up 1 node, {cpus} CPU" in text, "processor count")
    if case != "flush":
        one(text, r"test result: ok\. 1 passed; 0 failed;.*")
        require(
            not re.search(
                r"WARNING:|BUG:|EXT4-fs error|panicked at|soft lockup|detected stalls|hard LOCKUP|blocked for more than|COUNTER ERROR|^REFUSED ",
                text,
                re.MULTILINE,
            ),
            name,
        )
    return text


def book(name, policy, n, curve=False):
    text = host(name, f"{'curve' if curve else 'notebook'} {policy} {n}", 2)
    require(
        digest(text, "notebook.ext4") == digest(read("dry"), "notebook.ext4"), "image"
    )
    require(
        digest(text, "mulligan-host") == digest(read("dry"), "mulligan-host"), "host"
    )
    one(text, "POLICY " + policy.capitalize() + " cpus=2")
    one(text, "KERNEL run=0 PAIRED agent=0 busy=1 mapped=2")
    one(text, "KERNEL run=0 AGENT ready gpa=0xe0200000 seen=0")
    size = (768 if curve else 512) << 20
    mapped = rows(
        text, rf"LAYER name=(\S+) runs=\d+ size={size} notebook=0xe0200000 outside=true"
    )
    require(
        len(mapped) == 4 and mapped[:2] == mapped[2:] and mapped[0] != mapped[1],
        "two layers",
    )
    normal = ("Echo", "B", 3, "Passed")
    expected = [normal] * n + [
        ("Panic", "F", 2, "Crashed"),
        normal,
        ("Kill", "T", 4, "Timeout"),
        normal,
        ("Silent", "T", 3, "Timeout"),
        normal,
        ("Fail", "B", 3, "Failed"),
        ("Empty", "B", 3, "Passed"),
        ("Long", "B", 3, "Passed"),
        ("BadBell", "I", 3, "Invalid"),
    ]
    lines = rows(text, r"(?:RESULT|BOUNDARY) .*")
    require(len(lines) == 2 * len(expected), "missing or doubled record")
    full_count = 0
    fast = []
    retained = []
    for i, (task, event, state, verdict) in enumerate(expected, 1):
        label = f"{name} job {i}"
        result, boundary = lines[i * 2 - 2 : i * 2]
        require(
            result
            == f"RESULT seq={i} epoch={i} task={task} event={event} state={state} verdict={verdict}",
            label,
        )
        full = i == 1 or i % 100 == 0 or i >= n
        full_count += int(full)
        ms = (
            0
            if i == n + 10
            else 3000
            if i in (n + 2, n + 4)
            else 120000
            if curve
            else 30000
        )
        m = re.fullmatch(
            rf"BOUNDARY job={i} event={event} full={str(full).lower()} released=(\d+) next_ms={ms} kept=(\d+) limit=(\d+) calls=(\d+) rewind_us=(\d+) release_us=(\d+)",
            boundary,
        )
        require(m, label)
        released, kept, limit, calls, rewind, release = map(int, m.groups())
        require(calls == 1 if policy == "all" else calls <= released, label)
        require(
            kept <= limit <= 16384 and released + kept > 0 and rewind >= release > 0,
            label,
        )
        expected_cap = min(
            1 << (released + kept - 1).bit_length(), size // 65536, 16384
        )
        require(limit == (expected_cap if policy == "hot" else 0), label)
        if i < 3:
            require(kept == 0, "early retention")
        if i <= n:
            retained.append(kept)
            if not full:
                fast.append(rewind)
    require((max(retained) > 0) == (policy == "hot"), "retention")
    one(
        text, rf"KERNEL run={n + 1} .*Kernel panic - not syncing: sysrq triggered crash"
    )
    one(text, rf"KERNEL run={n + 3} AGENT exit=.*signal=Some\(9\)")
    one(text, rf"NOTEBOOK done jobs={n + 10} panics=1")
    one(text, rf"JOBS ordinary={n} records={n + 10} offline=false")
    for j, (status, kept, cut) in enumerate(
        [(1, 24, 0), (0, 0, 0), (0, 4096, 6)], n + 7
    ):
        one(text, f"OUTPUT seq={j} status={status} kept={kept} omitted={cut}")
    print(
        f"{name} ordinary={n} total={len(expected)} full={full_count} retained_max={max(retained)} fast={len(fast)} rewind_ms={measured(fast)}"
    )
    if policy == "hot" and not curve:
        require(min(retained[2:]) > 0, "hot set dropped")
        print(f"{name} after training min={min(retained[2:])} max={max(retained[2:])}")
    return text


def load_case(name, count, cpus=1):
    import ast

    case = name.removesuffix("-repeat")
    text = host(name, case, cpus)
    if case.startswith("speed-"):
        require(
            digest(text, "../phase2/load.ext4")
            == digest(read("two"), "../phase2/load.ext4"),
            "load image",
        )
    seed = 1374496523
    one(text, f"LOAD seed={seed} rounds={count} full_every=25")
    one(text, "MARK hash=[0-9a-f]{64}")
    wide = name == "wide"
    answers = rows(text, r"BOTH (\d+) \d+ \d+")
    speeds = rows(
        text,
        r"SPEED run=(\d+) kept=(\d+) calls=(\d+) rewind_us=(\d+) answered_us=(\d+) steps_us=(.+)",
    )
    checks = rows(
        text,
        r"CHECK run=(\d+) delay_us=(\d+) nonce=(\d+) pages=(\d+) full=(true|false)",
    )
    require(
        len(speeds) == len(checks) == count
        and len(answers) == count + 1
        and answers[0] == "0",
        name,
    )
    if wide:
        initial, marked = map(int, one(text, r"AT_MARK loops=(\d+) forks=(\d+)"))
        require(initial // 16 == marked, "mark progress")
        work = rows(
            text,
            r"WORK run=(\d+) loops=(\d+) forks=(\d+) rewind_us=(\d+) answered_us=(\d+) steps_us=(.+)",
        )
        require(len(work) == count, "work")
    crossed = 0
    fast = []
    for n, (speed, check) in enumerate(zip(speeds, checks, strict=True), 1):
        seed ^= (seed << 13) & 0xFFFFFFFF
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xFFFFFFFF
        full = n == 1 or n % 25 == 0 or n == count
        label = f"{name} round {n}"
        require(
            answers[n] == str(seed)
            and check[:3] == (str(n), str(seed % (300000 if wide else 8000)), str(seed))
            and check[4] == str(full).lower(),
            label,
        )
        run, kept, calls, rewind, answered = map(int, speed[:5])
        require(calls == 1 if case == "speed-all" else calls <= int(check[3]), label)
        steps = ast.literal_eval(speed[5])
        require(
            [k for k, _ in steps]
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
            label,
        )
        require(run == n and 0 < sum(t for _, t in steps) <= rewind <= answered, label)
        if wide:
            rnd, loops, forks = map(int, work[n - 1][:3])
            require(
                rnd == n
                and loops // 16 == forks
                and loops >= initial
                and work[n - 1][3:] == speed[3:],
                label,
            )
            crossed += forks > marked
        if not full:
            fast.append(
                (rewind, answered, answered - rewind, kept, dict(steps)["release"])
            )
    if wide:
        require(
            crossed >= 200 and int(one(text, r"CROSSED runs=(\d+)")) == crossed,
            "crossed",
        )
        print(f"wide completed forks beyond mark in {crossed}/{count} returns")
    rewind, answer, after, keep, release = zip(*fast, strict=True)
    require((max(keep) > 0) == (case not in ("speed-runs", "speed-all")), name)
    print(
        f"{name} n={count} fast={len(fast)} retained_max={max(keep)} release={measured(release)} rewind={measured(rewind)} post={measured(after)} cycle={measured(answer)}"
    )
    return after


def compare_delay(suffix=""):
    all_pages = load_case("speed-all" + suffix, 120)
    runs = load_case("speed-runs" + suffix, 120)
    delta = [b - a for a, b in zip(all_pages, runs, strict=True)]
    print(
        f"same delays, post runs minus all ms={measured(delta)} runs slower={sum(t > 0 for t in delta)}/{len(delta)}"
    )


def fall():
    text = host("fall", "fall", 2)
    replies = rows(text, r"BOTH (\d+) \d+ \d+")
    parked = rows(text, r"FALL run=(\d+) parked=true unmark=refused")
    survived = rows(
        text,
        r"SURVIVED case=fall run=(\d+) event=PowerOff source=power pages=\d+ hash=([0-9a-f]{64}) kept=(\d+)",
    )
    ids = [str(i) for i in range(1, 21)]
    require(parked == replies == [s[0] for s in survived] == ids, "fall order")
    require(
        len({s[1] for s in survived}) == 1 and max(int(s[2]) for s in survived) > 0,
        "fall mark",
    )
    print("fall two processors parked, unmark refused and guest replied 20/20")


def flush():
    text = host("flush", "flush")
    require(
        rows(text, "PROBE (.+)") == ["clean", "tlb"]
        and rows(text, r"exit (\d+)") == ["0", "101"],
        "probe status",
    )
    stats = rows(text, r"tlb_flush before=(\d+) staged=(\d+) after_entry=(\d+)")
    require(len(stats) == 2 and "no guest TLB flush" in text, "probe control")
    for i, (before, staged, after) in enumerate(stats):
        require(
            before == staged and int(after) - int(before) == 1 - i, "flush difference"
        )
    print("flush after entry +1, omitted flush +0 detected")


def controls():
    text = read("offline")
    usual = ("Echo", "B", 3, "Passed")
    jobs = [usual] * 1000 + [
        ("Kill", "T", 4, "Timeout"),
        usual,
        ("Silent", "T", 3, "Timeout"),
        usual,
        ("Double", "D", 3, "Invalid"),
        usual,
        ("Fail", "B", 3, "Failed"),
        ("Empty", "B", 3, "Passed"),
        ("Long", "B", 3, "Passed"),
        ("BadBell", "I", 3, "Invalid"),
    ]
    require(
        rows(text, "RESULT .*")
        == [
            f"RESULT seq={i} epoch={i} task={task} event={event} state={state} verdict={verdict}"
            for i, (task, event, state, verdict) in enumerate(jobs, 1)
        ],
        "process verdicts",
    )
    one(text, "JOBS ordinary=1000 records=1010 offline=true")
    for name in ("paired", "dry"):
        text = read(name)
        require(
            rows(text, r"DRY task=(\d+) ok=True")
            == list("13456789") + ["10", "2"] + ["1"] * 5,
            name,
        )
        require(len(rows(text, "PAIRED agent=0 busy=1 mapped=2")) == 15, name)
        require(
            rows(text, r"TOUCHED seq=(\d+) pages=(\d+)")
            == [
                (str(i * 20 + 1), str(n))
                for i, n in enumerate((0, 100, 1000, 10000, 100000))
            ],
            name,
        )
    build = read("build")
    require("[optimized]" in build and "FAILED" not in build, "build")
    require(
        sorted(map(int, re.findall(r"\bcaught (\d+)\b", build)))
        == [2, 3, 4, 5, 6, 8, 9, 10],
        "faults",
    )
    print("process jobs=1010 plain QEMU=15+15 memory controls=8")


def preflight(suffix=""):
    text = read("preflight" + suffix)
    one(text, r"7\.0\.0-56-generic")
    one(text, "tsc")
    one(text, r"test result: ok\. 1 passed; 0 failed;.*")
    require(
        digest(text, "stock/virtax_host.ko")
        == "443ab9b1b699271148d2fe32b7d141c5e5652fc5d4c2759b96d6b617bec9d060",
        "stock module",
    )
    require(
        digest(text, "../phase1/vmlinuz") == digest(read("dry"), "vmlinuz"), "kernel"
    )


def correctness():
    controls()
    preflight()
    book("baseline", "all", 1000)
    load_case("two", 100, 2)
    fall()
    flush()
    load_case("wide", 1000)
    book("hot", "hot", 1000)


def pressure():
    text = host("pressure", "pressure")
    one(text, "caught 7 skipped evicted page: .*offset 0xfff .*")
    require(
        rows(text, r"PRESSURE round=(\d+) away=1024 hot_before=1008") == ["4", "5"],
        "eviction",
    )
    restored = rows(
        text, r"RESTORED round=(\d+) released=(\d+) kept=(\d+) bytes=ok ownership=ok"
    )
    require(len(restored) == 5, "pressure count")
    for i, values in enumerate(restored, 1):
        require(
            tuple(map(int, values)) == (i, 1024 if i < 3 else 16, 0 if i < 3 else 1008),
            "pressure",
        )
    print("pressure 1024 pages evicted twice, skipped page detected, 5 full checks")


def disk(name):
    text = host(name, name, 1)
    base = one(
        text,
        r"BASE writes=\d+ flushes=\d+ mark_flush=1 sha256=([a-f0-9]{64}) ram=[a-f0-9]{64}",
    )
    one(text, f"BACKING writes=0 flushes=0 sha256={base}")
    one(text, base + r"  volume\.\w+/root.ext4")
    one(text, "UNMARK scratch retained through attachment")
    one(text, "root=frozen clean")
    require(
        rows(text, r"DISK inserted (\d+) checkpoint") == [str(i) for i in range(1, 51)],
        "checkpoints",
    )
    one(text, "DISK kept 301 direct=written")
    one(text, "DISK kept 301,302 direct=ok")
    one(text, "fsck_exit=0")
    require(
        digest(text, "../phase3/template.ext4")
        == digest(read("disk-all"), "../phase3/template.ext4"),
        "database template",
    )
    one(text, r"volume\.\w+/root.ext4: OK")
    answers = rows(text, "DISK empty amcheck=ok")
    require(len(answers) == 50, "amcheck")
    held = rows(text, r"HELD run=(\d+) private=(\d+) common=(\d+)")
    returns = rows(
        text,
        r"RETURN run=(\d+) op=i pages=([1-9]\d*) generation=(\d+) full=(true|false) disk_us=(\d+) writes=0 flushes=0 released=(\d+) kept=(\d+) rewind_us=(\d+) verified_us=(\d+)",
    )
    memory = rows(text, r"MEMORY run=(\d+) kept=(\d+) limit=(\d+) calls=(\d+)")
    require(len(held) == len(returns) == len(memory) == 50, "database count")
    fast = []
    common = None
    for n, (sample, retained, back) in enumerate(
        zip(held, memory, returns, strict=True), 1
    ):
        require(
            sample[0] == retained[0] == back[0] == str(n) and int(back[2]) == n + 1,
            "storage generation",
        )
        require(
            retained[1] == back[6] and int(retained[1]) <= int(retained[2]), "retained"
        )
        held_count = int(back[5]) + int(back[6])
        cap = min(1 << (held_count - 1).bit_length(), 8192) if name == "disk-hot" else 0
        require(
            int(retained[2]) == cap and 0 <= int(sample[2]) <= int(sample[1]),
            "private set",
        )
        require(
            int(retained[3]) == 1
            if name == "disk-all"
            else int(retained[3]) <= int(back[5]),
            "release calls",
        )
        require(common is None or common >= int(sample[2]), "intersection")
        common = int(sample[2])
        full = n in (1, 25, 50)
        require(
            back[3] == str(full).lower()
            and int(back[8]) >= int(back[7]) >= int(back[4]),
            "database steps",
        )
        if not full:
            fast.append(tuple(map(int, back[6:])))
    keep, rewind, verified = zip(*fast, strict=True)
    require((max(keep) > 256) == (name == "disk-hot"), "real working set")
    print(
        f"{name} n=50 fast={len(keep)} common={common} retained_max={max(keep)} rewind={measured(rewind)} verified={measured(verified)}"
    )


if __name__ == "__main__":
    correctness()
    preflight("2")
    disk("disk-all")
    disk("disk-hot")
    pressure()
    book("soak", "hot", 10000)
