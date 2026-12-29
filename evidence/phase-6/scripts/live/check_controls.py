"""Check the page and waiting controls and the four recovery trials."""

import json
import re
import sys
from pathlib import Path

from check_forks import returns


def quiet(root, case, stage, left):
    """The host audit, the pool and both outer checks of one case."""
    for suffix in (".before", ".after"):
        audit = (root / (case + suffix)).read_text().splitlines()
        assert audit[:2] == [
            "Apt inactive, storage and worker start times unchanged",
            "New host warnings 0",
        ], (case, suffix, audit)
    assert audit[-1] == f"regions={left} layers={left}"
    trace = (root / (case + ".err")).read_text().splitlines()
    assert not any("error" in s for s in trace)
    assert trace[-1].endswith(" close") or case == "verify"
    pools = [json.loads(s) for s in trace if s.startswith("{")]
    if stage:
        assert [p["stage"] for p in pools][:: len(pools) - 1] == [
            stage + "-before",
            stage + "-after",
        ]
        assert pools[0]["used"] == pools[-1]["used"]
    return (root / (case + ".log")).read_text().splitlines(), pools


def stock(root, case, count):
    lines, _ = quiet(root, case, "pages", 0)
    first = next(json.loads(s) for s in lines if s.startswith('{"machines"'))
    assert first["machines"] == len(first["each_ms"]) == count
    assert lines.count("guest kernel checked") == count
    return 20 * count / first["together_ms"] * 1e3


def marked(root, case, count):
    lines, _ = quiet(root, case, case, 1)
    rates = []
    for n, line in enumerate((s for s in lines if s.startswith("round")), 1):
        slowest, each = re.fullmatch(
            rf"round {n} forks {count} slowest_ms (\S+) host_ms \S+ "
            r"sent_apart_ms \S+ each_ms \[(.*)\]",
            line,
        ).groups()
        each = [float(x) for x in each.split(", ")]
        assert len(each) == count and max(each) == float(slowest)
        rates.append(20 * count / max(each) * 1e3)
    assert len(rates) == 6 and lines.count("neighbour same boot and marker") == 2
    returns(root / (case + ".log"), [6] * count)
    return rates


def waiting(root, case, count):
    lines, _ = quiet(root, case, case, 1)
    rows = [tuple(map(int, s.split())) for s in lines if s[0].isdigit()]
    assert sorted(r[2] for r in rows) == list(range(1, 65))
    assert all(r[3] >= 1_000_000 for r in rows)
    jobs = [sum(r[0] == slot for r in rows) for slot in range(count)]
    returns(root / (case + ".log"), jobs)
    (total,) = [s for s in lines if s.startswith("forks ")]
    assert total.startswith(f"forks {count} items 64 elapsed_us ")
    return int(total.split()[-1]) / 1e6


def recovery(root):
    wanted = {
        "space": ["scratch page limit reached during why, no finding"],
        "disconnect": [
            "controller ended before result",
            "abandoned run",
            "probe refused",
        ],
        "shared": [
            "second controller refused the first notebook",
            "test result: ok. 1 passed; 0 failed",
        ],
        "orphan": ["pool caught retained boot disk"],
    }
    for case, texts in wanted.items():
        lines, pools = quiet(root, case, case, 1)
        at = -1
        for text in texts:
            at = next(i for i, s in enumerate(lines) if i > at and s.startswith(text))
        assert lines.count("neighbour same boot and marker") == 2
        print(case, "passed, pool", *(p["used"] for p in pools))
    returns(root / "shared.log", [1, 1])
    returns(root / "space.log", [1])


if __name__ == "__main__":
    root = Path(sys.argv[1])
    one = [stock(root, c, 1) for c in ("pages1a", "pages1b")]
    eight = [stock(root, c, 8) for c in ("pages8a", "pages8b")]
    print("stock thousand pages/s, one", *(f"{x:.2f}" for x in one))
    print("stock thousand pages/s, eight", *(f"{x:.2f}" for x in eight))
    a, b = marked(root, "pageone", 1), marked(root, "pageeight", 8)
    print("marked thousand pages/s, one", *(f"{x:.2f}" for x in a))
    print("marked thousand pages/s, eight", *(f"{x:.2f}" for x in b))
    mean = lambda xs: sum(xs) / len(xs)
    print("eight over one, stock", round(mean(eight) / mean(one), 2))
    print("eight over one, marked rounds 1-4", round(mean(b[:4]) / mean(a[:4]), 2))
    a, b = waiting(root, "waitone", 1), waiting(root, "waiteight", 8)
    print("64 waits, one", a, "s, eight", b, "s,", round(a / b, 2), "times")
    recovery(root)
    _, held = quiet(root, "seed", "", 1)
    _, last = quiet(root, "retire", "", 0)
    assert held[0]["stage"] == "point-before" and last[-1]["stage"] == "point-after"
    assert held[0]["used"] == last[-1]["used"]
    lines, end = quiet(root, "verify", "", 0)
    assert end[-1]["used"] == held[0]["used"]
    assert lines == ["preserved 3 machines and 6 disks"]
    print("pool back at", last[-1]["used"], "segments, module 0 regions 0 layers")
