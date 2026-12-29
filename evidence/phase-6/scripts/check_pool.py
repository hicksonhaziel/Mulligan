"""Check one disposable installation, before timing and after both arms."""

import json
import re
import sys
from pathlib import Path


def check(root, complete):
    def lines(file):
        return (root / file).read_text().splitlines()

    header, *rows = lines("list.log")
    match = re.fullmatch(
        r"original 3 points (\d+) protected (\d+) unused writable (\d+)", header
    )
    assert match
    points, protected, n = map(int, match.groups())
    assert n > 0 and protected >= points + 3 and len(rows) == n
    for i, line in enumerate(rows, 1):
        assert re.fullmatch(rf"unused disk {i} from \w+ bytes [1-9]\d*", line)
    preserved = f"preserved 3 machines and {protected} disks"
    assert lines("clean.log") == [f"removed {n}", preserved]
    samples = [json.loads(line) for line in lines("usage.log")]
    for sample in samples:
        assert sample["size"] == 256 and sample["kept"] == 64
        assert sample["used"] + sample["available"] == 192
        assert 0 <= sample["used"] <= 192
    stages = [s["stage"] for s in samples]
    assert stages[:3] == ["list", "clean", "reclaimed"]
    before = samples[1]["used"]
    assert before == samples[0]["used"]
    end = 2
    while end + 1 < len(stages) and stages[end + 1] == "reclaimed":
        end += 1
    after = samples[end]["used"]
    assert before > after
    print(f"{n} disks removed, {protected} protected, segments {before} -> {after}")
    if not complete:
        return
    assert lines("verify.log") == [preserved]
    assert stages[end + 1 :] == [
        f"{arm}-{point}"
        for arm in ("replace", "rewind")
        for point in ("before", 10, 20, 30, "after")
    ] + ["verify"]
    for start in (end + 1, end + 6):
        group = samples[start : start + 5]
        assert group[0]["available"] >= 72
        assert group[0]["used"] == group[-1]["used"] == after
        print(group[0]["stage"].split("-")[0], "used", *(s["used"] for s in group))
    assert samples[-1]["used"] == after


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2:] != ["--cleanup-only"])
