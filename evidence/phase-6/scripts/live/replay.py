"""Verify the live controller trace against VMM events without either engine."""

import random
import re
import sys
from pathlib import Path


def replay(folder):
    trace = (folder / "loop.log").read_text().splitlines()
    lines = iter(x.split() for x in trace if x[:1].isdigit())
    seq = 0
    for seed in [17, 29, 83, None]:
        items = list(range(1, 101))
        if seed is not None:
            random.Random(seed).shuffle(items)
        for n in items:
            if seed is None and n == 13:
                continue
            seq += 1
            step, indices, verdict, lost, us = next(lines)
            pair = seed is None and n == 12
            assert int(step) == seq and indices == ("12,13" if pair else str(n))
            assert verdict == (
                "passed,failed" if pair else "failed" if n in (7, 99) else "passed"
            )
            assert (int(lost) > 0) == (n == 42) and int(us) > 0
    assert next(lines, None) is None and seq == 399
    assert trace.count("neighbour same boot and marker") == 3
    for phrase in [
        "unmark acknowledged",
        "session teardown verified",
        "without return: item 13 sees left=True rows=[(12,)]",
    ]:
        assert trace.count(phrase) == 1
    raw = re.sub(rb"\x1b\[[0-9;]*m", b"", (folder / "jobs.raw").read_bytes())
    ids = [int(s) for s in re.findall(rb"job rewound job=(\d+) full=false", raw)]
    assert ids == list(range(1, 400))
    print("400 items, 399 jobs, 399 VMM returns, only 12 and 13 share a job")
    print("three seeded orders match, two intentional failures per order")
    print("negative control also fails item 13, teardown done, neighbour unchanged")


if __name__ == "__main__":
    replay(Path(sys.argv[1]))
