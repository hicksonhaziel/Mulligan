"""Report nearest-rank percentiles for one complete rollback run."""

import json
import math
import sys


def report(stream):
    meta, *rows = [json.loads(line) for line in stream]
    count = meta["runs"]
    if count < 30 or [row["run"] for row in rows] != list(range(1, count + 1)):
        raise ValueError("expected at least 30 consecutive, complete observations")
    mode = meta["mode"]
    if mode not in ("live", "settled", "forced"):
        raise ValueError("unknown rollback mode")
    fields = ["returned_us", "running_us", "checked_us"]
    for row in rows:
        stopped = row["stopped_us"]
        if type(stopped) is not int or stopped < 0 or (mode == "live") != (stopped == 0):
            raise ValueError(f"invalid pre-stop timing for run {row['run']}")
        times = [row[field] for field in fields]
        if any(type(t) is not int or t <= stopped for t in times) or times != sorted(times):
            raise ValueError(f"invalid timing for run {row['run']}")
        row["read_after_running_us"] = row["checked_us"] - row["running_us"]
        row["example_only_us"] = row["returned_us"] - stopped
    if mode != "live":
        fields = ["stopped_us", "example_only_us", *fields]
    fields.append("read_after_running_us")
    print(f"{count} runs, {mode}, nearest rank, milliseconds")
    for field in fields:
        values = sorted(row[field] for row in rows)
        p50, p99 = (values[math.ceil(count * p / 100) - 1] for p in (50, 99))
        print(f"{field[:-3]} p50={p50 / 1000:.3f} p99={p99 / 1000:.3f}")


if __name__ == "__main__":
    report(sys.stdin)
