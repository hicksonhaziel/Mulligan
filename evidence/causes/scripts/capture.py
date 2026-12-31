"""Identify one run's new VMM lines after the inventory and kernel checks."""

import json
import sys
from collections import Counter
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "projects/sources.json"


def pre_mark(directory, project):
    if project is None:
        return False
    entries = json.loads(CATALOG.read_bytes())["projects"]
    [revision] = [e["revision"] for e in entries if e["name"] == project]
    rows = list(map(json.loads, (directory / "result.jsonl").read_bytes().splitlines()))
    if not rows or rows[0] != {"project": project, "revision": revision}:
        raise ValueError("unexpected project or revision")
    if (
        len(rows) < 3
        or rows[-1] != {"retired": True}
        or rows[-1]["retired"] is not True
    ):
        raise ValueError("missing project retirement")
    if not any("collection_failed" in row for row in rows):
        return False
    if (
        rows[1:-1] != [{"collection_failed": True}]
        or rows[1]["collection_failed"] is not True
    ):
        raise ValueError("incomplete collection failure report")
    return True


def capture(directory, project=None):
    before = Counter(
        (directory / "begin-returns").read_bytes().splitlines(keepends=True)
    )
    current = (directory / "live-returns").read_bytes().splitlines(keepends=True)
    lines, logs = [], set()
    for line in current:
        if before[line]:
            before[line] -= 1
        else:
            path, raw = line.split(b"\t", 1)
            if not path or not raw.strip():
                raise ValueError("empty VMM path or record")
            logs.add(path)
            lines.append(raw)
    if +before:
        raise ValueError("a prior VMM record disappeared")
    if pre_mark(directory, project):
        if lines:
            raise ValueError("unexpected returns before collection")
    elif len(logs) != 1 or not lines:
        raise ValueError("expected returns from one VMM")
    with (directory / "returns.raw").open("xb") as stream:
        stream.write(b"".join(lines))


if __name__ == "__main__":
    directory, *project = sys.argv[1:]
    capture(Path(directory), *project)
