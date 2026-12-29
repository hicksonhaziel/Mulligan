"""Keep end-to-end observations separate from returns and stop time."""

import json
import math
import re
import sys
from pathlib import Path


def observations(path, replacement):
    lines = Path(path).read_text().splitlines()
    if replacement:
        meta = json.loads(lines.pop(0))
        assert meta["image"] == "docker.io/library/alpine:3.24"
        assert meta["runs"] == 30 and meta["mode"] == "forced"
    else:
        assert (
            lines.pop(0) == "created manual docker.io/library/alpine:3.24 1 CPU 1 GiB"
        )
        assert lines.pop(0) == "profile manual running"
        assert lines.pop(0) == "ready cpus=1 bytes=1073741824 nets=0 boots=1"
        assert lines.pop(0) == "mark ok released=0"
        assert lines.pop() == "guest kernel checked"
        assert lines.pop() == "unmark ok released=0"
    rows = [json.loads(line) for line in lines]
    assert [r["run"] for r in rows] == list(range(1, 31))
    for row in rows:
        assert 0 < row["returned_us"] <= row["checked_us"]
        if replacement:
            assert (
                0
                < row["stopped_us"]
                <= row["returned_us"]
                <= row["running_us"]
                <= row["checked_us"]
            )
        else:
            assert row["response"].startswith("rewind ok released=")
            assert int(row["response"].split("=")[1]) >= 0
    return rows


def summarize(path, rows):
    for key in ["returned_us", "checked_us"]:
        samples = sorted(row[key] for row in rows)
        values = [samples[math.ceil(p * len(rows)) - 1] / 1000 for p in (0.5, 0.99)]
        print(Path(path).name, key, f"n=30 p50={values[0]:.3f} p99={values[1]:.3f} ms")


def interrupted(root):
    lines = (root / "replacement.log").read_text().splitlines()
    meta, *rows, last = map(json.loads, lines)
    assert meta == {
        "mode": "forced",
        "image": "docker.io/library/alpine:3.24",
        "runs": 30,
    }
    assert [r["run"] for r in rows] == list(range(1, 23))
    for r in rows:
        assert (
            0
            < r["stopped_us"]
            <= r["returned_us"]
            <= r["running_us"]
            <= r["checked_us"]
        )
    assert last == {"run": 23, "step": "dirty", "code": "local-error"}
    assert (
        "Guest check failed with status 128" in (root / "replacement.err").read_text()
    )
    records = re.sub(
        r"\x1b\[[0-9;]*m", "", (root / "pool.log").read_text()
    ).splitlines()
    copies = [r for r in records if "a sync of this frozen layer's copy failed" in r]
    refused = [r for r in records if "64 segments free and keeps 64" in r]
    waiting = [r for r in records if "a write waits for room in the pool" in r]
    assert len(copies) == 8 and all("NotFound" in r for r in copies)
    assert len(refused) == 49 and len(waiting) == 8
    assert all("<layer-9>" in r for r in refused + waiting)
    assert all("<layer-9>" not in r for r in copies)
    assert max(int(r.split("waited_ms=")[-1]) for r in waiting) > 20_000
    print("22 replacements checked, SDK status 128 on dirty step 23, no comparison")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        interrupted(Path(__file__).resolve().parents[1] / "logs" / "installed")
    else:
        replacement, rewind = sys.argv[1:]
        checked = observations(replacement, True), observations(rewind, False)
        summarize(replacement, checked[0])
        summarize(rewind, checked[1])
