"""Check the two clocks and the shop transcript. Never run recorded commands."""

import json
import re
from bisect import bisect_left
from itertools import accumulate
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOGS = HERE / "logs"
COUNTER = re.compile(r"\x1b7\x1b\[1;80H\x1b\[7m counter +(\d+) \x1b\[0m\x1b8")
CONTROL = re.compile(r"\x1b\[[\d;?]*[a-zA-Z]|\r")


def require(ok, what):
    if not ok:
        raise ValueError(what)


class Take:
    def __init__(self, name):
        header, *events = map(json.loads, (LOGS / name).read_text().splitlines())
        self.start = header["timestamp"]
        self.times, kinds, chunks = zip(*events, strict=True)
        require(header["version"] == 2 and set(kinds) == {"o"}, name)
        require(self.times[0] >= 0 and sorted(self.times) == list(self.times), name)
        # An escape sequence can span reads. Time it at the last byte.
        self.ends = list(accumulate(map(len, chunks)))
        self.raw = "".join(chunks)
        self.text = CONTROL.sub("", COUNTER.sub("", self.raw))

    def at(self, end):
        return self.times[bisect_left(self.ends, end)]

    def reply(self, line):
        needle = f"\r\n{line}\r\n"
        require(self.raw.count(needle) == 1, line)
        return self.at(self.raw.index(needle) + len(needle))


def rewind():
    host = Take("r1-break-it-host.cast")
    guest = Take("r1-break-it-guest.cast")
    require(host.start == guest.start, "recording clocks")
    mark = host.reply("mark ok released=0")
    back = host.reply("rewind ok released=5407")
    require(mark < back < host.reply("unmark ok released=0"), "host replies")
    require("ready cpus=1 bytes=1073741824 nets=0 boots=1" in host.text, "guest size")
    pids = re.findall(r"^ +(\d+) virtax-cpu-0$", host.text, re.M)
    require(len(pids) == 2 and pids[0] == pids[1], "host process")

    ticks = [(guest.at(m.end()), int(m[1])) for m in COUNTER.finditer(guest.raw)]
    times, values = zip(*ticks, strict=True)
    require(list(values) == [*range(1, 58), *range(29, 59)], "counter sequence")
    require(times[27] <= mark < times[28], "mark while showing 28")
    require(times[56] <= back < times[57], "rewind between 57 and 29")

    before, after = guest.text.split("# rm -rf /* 2>/dev/null\n")
    boot = r"^# cat /proc/sys/kernel/random/boot_id\n([a-f0-9-]{36})$"
    listing = r"^# ls /\n(bin .+\ncounter .+\ndev .+)$"
    for pattern in (boot, listing):
        first = re.findall(pattern, before, re.M)
        last = re.findall(pattern, after, re.M)
        require(len(first) == 1 and first == last, "boot ID or root listing")
    for name in ("ls", "cat"):
        failed = guest.reply(f"/bin/sh: {name}: not found")
        require(mark < failed < back, f"missing {name} after deletion")
    print(f"mark {mark:.3f}s at 28, rewind {back:.3f}s after 57, next 29")
    print(f"same boot ID, root listing and host PID {pids[0]}")


def shop():
    take = Take("r3-tea-shop.cast")
    example = HERE.parents[1] / "examples/leaky-suite/test_shop.py"
    require(example.read_text() in take.text, "recorded shop source")
    require("--prove --verify-every 10" in take.text, "shop command")
    result = """3 tests, 1 failed in order
  no failure alone  test_shop.py::test_receipt
test_shop.py::test_receipt  reproduced
  after  test_shop.py::test_sale
  test_shop.prices["tea"]  3 -> 2
  alone passes  5/5
  after fails  5/5
  undo passes  5/5
  replay fails the same way  5/5
  restore after test_shop.py::test_sale  passed in full order"""
    require(take.text.endswith("\n" + result + "\n$ "), "shop results")
    print(result)


if __name__ == "__main__":
    rewind()
    shop()
