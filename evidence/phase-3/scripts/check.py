"""Check the raw disk transcripts and reproduce the timing table without a VM."""

import hashlib
import re
import sys
from pathlib import Path

from root_check import replay, report

HERE = Path(__file__).resolve().parent
LOGS = HERE.parent / "logs"
CASES = {
    "disk-smoke": 1,
    "disk": 200,
    "disk-unfrozen": 20,
}
SHA = r"[a-f0-9]{64}"


def need(ok, where):
    if not ok:
        raise ValueError(where)


def log(name):
    return (LOGS / (name + ".log")).read_text()


def one(pattern, data):
    matches = re.findall(pattern, data, re.MULTILINE)
    need(len(matches) == 1, (pattern, len(matches)))
    return matches[0]


def offline():
    old = LOGS / "smoke.log"
    need(
        hashlib.sha256(old.read_bytes()).hexdigest()
        == "7a1eebe9a92eddb70a789f0ddbf1d0c3d9e8edd79589fb0308e73f97629b1339",
        "trial",
    )
    need(
        "test result: FAILED" in log("smoke") and 'waiting for "DISK "' in log("smoke"),
        "deadline",
    )
    need(
        re.search(
            r"task:mkfs.ext4\s+state:D.*mnt_want_write.*open_last_lookups",
            log("plain-hang"),
            re.DOTALL,
        ),
        "format stack",
    )
    model = log("model-t28")
    one("operations=1000000 differences=0 sweeps=100", model)
    one("test result: ok. 13 passed; 0 failed", model)
    need(model.count("should panic") == 10, "mutations")
    tests = log("offline-t28")
    for count in [8, 1]:
        one(f"test result: ok. {count} passed; 0 failed", tests)
    one("test result: ok. 163 passed; 0 failed", log("storage"))
    checks = log("checks-t28")
    need(
        sum(
            int(n)
            for n in re.findall(
                r"^test result: ok. (\d+) passed; 0 failed", checks, re.MULTILINE
            )
        )
        == 294,
        "VMM suite",
    )
    root = log("root-t28")
    image = one(rf"^({SHA})  template\.ext4$", root)
    kernel = one(rf"^({SHA})  \.\./phase1/vmlinuz$", root)
    binary = one(rf"^({SHA})  rewind_lab$", log("checks-t28"))
    dry = log("dry-run")
    for source, record in [("init.c", root), ("dry-run.py", dry)]:
        need(
            hashlib.sha256((HERE / source).read_bytes()).hexdigest() + "  " + source
            in record,
            source,
        )
    need(dry.count(image + "  template.ext4") == 2 and kernel in dry, "QEMU inputs")
    steps = ["i", "vi", "vd", "vm", "vf", "vku", "live-i", "live-vi", "live-vku"]
    need(re.findall("^ORDERS (.*)$", dry, re.MULTILINE) == steps, "sequences")
    for part in dry.split("ORDERS ")[1:]:
        letters = part.splitlines()[0].removeprefix("live-")
        need(
            "".join(re.findall(r"^ORDER (.) answered=True ", part, re.MULTILINE))
            == letters,
            letters,
        )
    print(
        "Trial timeout preserved. Plain QEMU verified 9 sequences. Model matched 1000000 operations and caught 10 faults."
    )
    return image, kernel, binary


def stats(values):
    seq = sorted(values)
    return "/".join(str(seq[(p * len(seq) - 1) // 100]) for p in (50, 99))


def check(case, inputs):
    data = log(case)
    for digest in inputs:
        one("^" + digest + "  ", data)
    one("^CASE " + case + "$", data)
    one("test result: ok. 1 passed; 0 failed", data)
    one("^Clock source after=tsc$", data)
    before, after = one(r"^Host warning/error lines before=(\d+) after=(\d+)$", data)
    need(
        int(after) - int(before) == len(re.findall("^HOST ", data, re.MULTILINE)),
        "host diagnostics",
    )
    need(
        not re.search(
            r"COUNTER ERROR|Kernel panic|BUG:|SLOW order|detected stalls|soft lockup|hard LOCKUP|blocked for more than|^\S*.*\[\s*\d+\.\d+\].*WARNING:|^HOST .*?(?:kvm|virtax_host|WARNING)",
            data,
            re.MULTILINE,
        ),
        case,
    )
    base = one(
        rf"^BASE writes=\d+ flushes=\d+ mark_flush=1 sha256=({SHA}) ram={SHA}$", data
    )
    one("^BACKING writes=0 flushes=0 sha256=" + base + "$", data)
    file = one(rf"^{base}  (volume\.\w+/root.ext4)$", data)
    one("^" + re.escape(file) + ": OK$", data)
    one("^fsck_exit=0$", data)
    body = data.split(base + "  " + file + "\n")[1].split(file + ": OK")[0]
    live = case == "disk-unfrozen"
    if live:
        need(int(one(r"^DISK live dirty_kib=(\d+)$", data)) >= 1024, "dirty root")
        one("^journal_only " + file.replace("root.ext4", "replay.ext4") + "$", data)
        journal, body = body.split("replay_exit=0\n")
        replay(journal.split("\n", 1)[1], 0)
    else:
        one("^DISK frozen$", data)
    stale = report(body.replace("fsck_exit=0\n", ""), 0, live)
    if live:
        need(stale == {"blocks": 59, "inodes": 5}, "live totals")
        control = log("control")
        for key, delta in stale.items():
            a, b = one(
                rf"Free {key} count wrong \((\d+), counted=(\d+)\)\.",
                control.split("-- live-now\n")[1].split("-- live-later")[0],
            )
            need(int(a) - int(b) == delta, key)
        print("Live and plain QEMU totals agree (59 blocks and 5 inodes).")
    n = CASES[case]
    wreck = case in {"disk", "disk-smoke"}
    ops = "i" * n + ("dmf" if wreck else "")
    for line in data.splitlines():
        if "EXT4-fs error" in line or " PANIC:" in line:
            need(wreck and line.startswith(f"KERNEL run={n + 1} "), line)
    replies = [
        "ready postgres=16 root=vda",
        one(r"^DISK (frozen|live dirty_kib=\d+)$", data),
    ]
    rows = [
        dict(pair.split("=") for pair in row.split())
        for row in re.findall("^RETURN (.+)$", data, re.MULTILINE)
    ]
    need(len(rows) == len(ops), case)
    if wreck:
        removed = one("^DISK (removed rc=[01])$", data)
        one(r"FILLED bytes=[1-9]\d+ ENOSPC", data)
    full = 0
    ordered = []
    for i, (op, r) in enumerate(zip(ops, rows, strict=True), 1):
        expected = i == 1 or i % 25 == 0 or i >= n
        full += int(expected)
        need(
            r["run"] == str(i)
            and r["op"] == op
            and int(r["generation"]) == i + 1
            and r["full"] == str(expected).lower(),
            (case, i),
        )
        need(int(r["pages"]) > 0 and r["writes"] == r["flushes"] == "0", r)
        need(0 <= int(r["kept"]) == 0, r)
        need(0 <= int(r["disk_us"]) <= int(r["rewind_us"]) <= int(r["verified_us"]), r)
        reply = (
            f"inserted {i} checkpoint"
            if op == "i"
            else {"d": removed, "m": "formatted label=REPLACED", "f": "full"}[op]
        )
        replies.extend([reply, "empty amcheck=ok"])
        ordered.extend(["DISK " + reply, "DISK empty amcheck=ok", f"RETURN run={i}"])
    need(
        re.findall(
            r"^DISK (?:inserted .*|empty .*|removed .*|formatted .*|full)$|^RETURN run=\d+",
            data,
            re.MULTILINE,
        )
        == ordered,
        "interleaved replies",
    )
    replies.extend(["kept 301 direct=written", "kept 301,302 direct=ok"])
    need(re.findall("^DISK (.+)$", data, re.MULTILINE) == replies, "guest transcript")
    one("^UNMARK scratch retained through attachment$", data)
    print(
        f"{case} returns={len(rows)} full_ram={full} disk_us_p50/p99={stats([int(r['disk_us']) for r in rows])} backing={base[:12]} fsck=0"
    )


if __name__ == "__main__":
    evidence = offline()
    for name in sys.argv[1:] or CASES:
        check(name, evidence)
