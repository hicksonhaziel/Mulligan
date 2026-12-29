"""Check completed orders and the recorded stop independently of the VMs."""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def returns(path, counts):
    # grep -h prints a whole file at a time, without machine IDs.
    raw = re.sub(rb"\x1b\[[0-9;]*m", b"", path.with_suffix(".raw").read_bytes())
    batches = []
    for line in raw.splitlines():
        job = int(re.search(rb"job rewound job=(\d+) full=false ", line)[1])
        if job == 1:
            batches.append(0)
        batches[-1] += 1
        assert batches[-1] == job
    assert sorted(batches) == sorted(counts), batches


def settled(path, count):
    lines = path.read_text().splitlines()
    assert lines.count("neighbour same boot and marker") == 2
    assert lines.count("guest kernel checked") == count * 2
    assert sum(line.startswith(f"restored {count} forks ") for line in lines) == 1
    trace = path.with_suffix(".err").read_text().splitlines()
    assert trace[-2].endswith(" complete " + path.stem)
    pools = [json.loads(line) for line in trace if line.startswith("{")]
    assert [e["stage"] for e in pools] == [path.stem + x for x in ("-before", "-after")]
    assert pools[0]["used"] == pools[1]["used"]
    assert (
        sum("exec timeout " in line and "/tmp/finished" in line for line in trace)
        == count
    )
    assert sum("delete machine and boot disk" in line for line in trace) == count
    assert sum("action complete release 0" in line for line in trace) == count
    for suffix in (".before", ".after"):
        audit = path.with_suffix(suffix).read_text().splitlines()
        assert audit[0] == "New host warnings 0" and audit[-1] == "regions=1 layers=1"


def hunt(path):
    order = [501, 502, 503, 507, 510, 513, 502]
    trials = [49, 81, 20, 31, 35, 35, 21]
    expected = [[404], [14, 404], [], [506], [508, 509], [511, 512], []]
    seq = [0, 0]
    step = 0
    rows = {}
    for line in path.read_text().splitlines():
        if line.startswith("["):
            n, slot, job, ids, schedule, failed, us = json.loads(line)
            assert slot in (0, 1) and type(failed) is bool
            seq[slot] += 1
            assert seq[slot] == job and us > 0
            assert ids[-1] == order[step] and n not in rows
            assert schedule == (n % 2 if step == 2 else 0)
            before = ids[:-1]
            if step == 2:
                assert failed == (schedule == 1)
            elif step == 6:
                assert not failed and before in ([], [14])
            else:
                want = expected[step]
                assert failed == ([i for i in before if i in want] == want)
            rows[n] = (before, failed, slot)
        if "Finding(" in line:
            assert len(rows) == int(line.split()[-1]) == trials[step]
            assert set(rows) == set(range(1, len(rows) + 1))
            assert all(not rows[n][0] for n in range(1, 21))
            if step == 2:
                assert len(rows) == 20 and {r[1] for r in rows.values()} == {
                    False,
                    True,
                }
                assert sum(row[1] for row in rows.values()) == 10
                assert "race or timing" in line
            elif step == 6:
                assert "not reproduced" in line and len(rows) == 21
                assert rows[21][0] == [14]
            else:
                assert "reason='reproduced'" in line
                assert rows[21][0] == (
                    list(range(1, 501)) if step < 2 else expected[step]
                )
                assert [rows[n][:2] for n in range(len(rows) - 9, len(rows) + 1)] == [
                    (expected[step], True),
                    ([], False),
                ] * 5
                if step < 2:
                    assert rows[22][2] != rows[23][2]
            print("victim", order[step], "trials", len(rows), "verified")
            step += 1
            rows = {}
    assert not rows and step == 7 and "both unmarked" in path.read_text()
    assert seq == [137, 135]
    returns(path, seq)
    settled(path, 2)
    print("fork jobs", seq)


def width(path, count, interrupted=False):
    items = 500
    seq = Counter()
    ids = set()
    elapsed = None
    for line in path.read_text().splitlines():
        if line[:1].isdigit():
            slot, n, i, us = map(int, line.split())
            seq[slot] += 1
            assert seq[slot] == n and i not in ids and us > 0
            ids.add(i)
        if line.startswith("forks "):
            assert elapsed is None and line.startswith(
                f"forks {count} items {items} elapsed_us "
            )
            elapsed = int(line.split()[-1])
    assert (
        set(seq) == set(range(count))
        and ids == set(range(1, items + 1))
        and elapsed > 0
    )
    returns(path, seq.values())
    if not interrupted:
        settled(path, count)
    print(count, "forks", elapsed, "us", sorted(seq.values()))
    return elapsed


def storage_stop(root):
    path = root / "longone.log"
    lines = path.read_text().splitlines()
    assert lines[0] == "guest kernel checked"
    assert lines[1].startswith("restored 1 forks with same boot and collection ")
    assert lines[2] == "neighbour same boot and marker"
    assert len(lines[3:]) == 73
    for n, line in enumerate(lines[3:], 1):
        slot, seq, item, us = map(int, line.split())
        assert (slot, seq, item) == (0, n, n) and us > 0
    returns(path, [72])
    trace = path.with_suffix(".err").read_text()
    assert "RuntimeError: failed to fill whole buffer" in trace
    assert "error Error: longone failed" in trace and "longone-after" not in trace
    assert (
        'the local run ended error=lost devices: ["boot"]'
        in (root / "vmm.log").read_text()
    )
    worker = (root / "worker.log").read_text()
    for machine in ("marked", "neighbour"):
        assert f'id=mch_{machine} lost=["boot"]' in worker
    joined, resumed, duration, init = (root / "recovery.log").read_text().splitlines()
    assert "joined to the storage server volume=dsk_neighbour " in joined
    assert "goes on device=boot" in resumed
    assert "joined again device=boot tries=6 took_ms=3205" in duration
    assert "init began what the machine runs machine=mch_neighbour " in init
    latest = worker.splitlines()[-1]
    assert 'id=mch_marked lost=["boot"]' in latest
    assert joined < resumed < duration < latest < init
    assert "Stop and inspect" in path.with_suffix(".after").read_text()
    print(
        "STOP: 73 replies, 72 rewinds, neighbour rejoined in 3.205 s, marked disk lost"
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    hunt(root / "hunt.log")
    stopped = root / "interrupted"
    width(stopped / "one.log", 1)
    width(stopped / "eight.log", 8, interrupted=True)
    assert "exec returned 143" in (stopped / "eight.err").read_text()
    assert (stopped / "teardown.log").read_text().splitlines().count("done") == 8
    a = width(root / "one.log", 1)
    b = width(root / "eight.log", 8)
    print("500 jobs, one / eight", round(a / b, 3))
    storage_stop(root / "stop")
