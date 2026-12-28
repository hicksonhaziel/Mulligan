"""Replay all challenges. Include relearning in the fast-round figures."""

import ast
import re
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "phase-2/closing/scripts"))
import check

require = check.require
rows = check.rows


def read(case):
    return (ROOT / "logs" / (case + ".log")).read_text()


def check_run(name, suffix):
    text = read(name + suffix)
    require(
        check.digest(text, "rewind_lab")
        == check.digest(read("checks" + suffix), "rewind_lab"),
        name,
    )
    image = (ROOT.parent / "phase-2/logs/root.log").read_text()
    for file in ["load.ext4", "../phase1/vmlinuz"]:
        require(check.digest(image, file) == check.digest(text, file), file)
    require(
        rows("CASE (.*)", text) == ["speed-" + name]
        and rows("test_exit=(.*)", text) == ["0"],
        name,
    )
    require(
        "test result: ok. 1 passed" in text and "Brought up 1 node, 1 CPU" in text, name
    )
    check.host(text)
    check.console(text, 120)
    seed = 1374496523
    require(rows("LOAD (.*)", text) == [f"seed={seed} rounds=120 full_every=25"], name)
    data = rows(r"(?:BOTH|SPEED|CHECK) .*", text)
    require(len(data) == 361 and data[0].startswith("BOTH 0 "), name)
    fast = []
    for n in range(1, 121):
        seed ^= (seed << 13) & 0xFFFFFFFF
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xFFFFFFFF
        full = n in (1, 120) or n % 25 == 0
        label = f"{name} round {n}"
        answer, speed, result = data[3 * n - 2 : 3 * n + 1]
        require(re.fullmatch(rf"BOTH {seed} \d+ \d+", answer), label)
        m = re.fullmatch(
            rf"SPEED run={n} kept=(\d+) calls=(\d+) rewind_us=(\d+) answered_us=(\d+) steps_us=(.+)",
            speed,
        )
        require(m, label)
        kept, calls, rewind, elapsed = map(int, m.groups()[:4])
        times = ast.literal_eval(m[5])
        require(
            [k for k, t in times] == check.STEPS
            and elapsed >= rewind >= sum(t for k, t in times) > 0,
            label,
        )
        c = re.fullmatch(
            rf"CHECK run={n} delay_us={seed % 8000} nonce={seed} pages=(\d+) full={str(full).lower()}",
            result,
        )
        require(c and int(c[1]) + kept > 0 and kept <= 256, label)
        require((kept > 0) == (name == "hot" and n not in (1, 2, 65, 66, 67)), label)
        if name == "all":
            require(calls == 1, label)
        if not full:
            fast.append(
                (
                    int(c[1]),
                    kept,
                    calls,
                    dict(times)["release"],
                    dict(times)["hash"] + dict(times)["check"],
                    rewind,
                    elapsed - rewind,
                    elapsed,
                )
            )
    require(len(fast) == 114, name)
    print(name, "120 rounds, 6 full, 114 fast")
    for k, values in zip(
        [
            "released",
            "kept",
            "calls",
            "release_us",
            "proof_us",
            "rewind_us",
            "reply_after_us",
            "total_us",
        ],
        zip(*fast),
        strict=True,
    ):
        print(k, median(values), sorted(values)[(len(values) * 99 - 1) // 100])


if __name__ == "__main__":
    probe = read("probe")
    check.host(probe)
    require(
        check.digest(probe, "virtax_vmm") == check.digest(read("checks"), "virtax_vmm"),
        "probe",
    )
    require(
        "after_entry=1" in probe
        and "after_entry=0" in probe
        and "no guest TLB flush" in probe,
        "flush",
    )
    print("fast rounds only, median and nearest-rank p99")
    failed = read("byte-slice")
    check.host(failed)
    require(
        check.digest(failed, "rewind_lab")
        == check.digest(read("checks-slice"), "rewind_lab"),
        "changed byte binary",
    )
    require(
        "test_exit=101" in failed
        and "error=restore: system time page" in failed
        and "offset 0x0 expected" in failed,
        "changed byte",
    )
    for suffix in ("", "-slice"):
        print("slice" if suffix else "byte search")
        for name in ("all", "runs", "hot"):
            check_run(name, suffix)
