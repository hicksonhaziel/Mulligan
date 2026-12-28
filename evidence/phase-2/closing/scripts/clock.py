"""Check the restore traces against the addresses saved by each boot."""

import re
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "logs"


def read(name):
    return (LOG / (name + ".log")).read_text()


def require(value, label):
    if not value:
        raise ValueError(label)


def rows(pattern, text):
    return re.findall("^" + pattern + "$", text, re.MULTILINE)


def digest(text, file):
    hashes = rows(r"([a-f0-9]{64})  " + re.escape(file), text)
    require(len(hashes) == 1, file)
    return hashes[0]


def trace(name, cpus, omit=False):
    text = read(name)
    require(
        digest(text, "rewind_lab") == digest(read("trace-load"), "rewind_lab"), name
    )
    require(f"T26 omit_time={str(omit).lower()}" in text, name)
    require("T26 after=devices runs_page_count=[]" in text, name)
    values = rows(
        r"T26 cpu=(\d+) msr=0x4b564d01 saved=(0x[0-9a-f]+) bit0=1 guest_page=(\d+)",
        text,
    )
    require(len(values) == cpus, name)
    pages = set()
    for index, (cpu, value, reported) in enumerate(values):
        page = (int(value, 16) & ~1) >> 12
        require(int(cpu) == index and int(reported) == page, name)
        pages.add(page)
        expected = [] if omit else [(page, 1)]
        require(f"T26 after=cpu{cpu} runs_page_count={expected}" in text, name)
    require(len(pages) == 1, name)
    held = rows(r"T26 held region_page=\d+ guest_page=(\d+) identical=(\w+)", text)
    require(held == ([] if omit else [(str(pages.pop()), "true")] * cpus), name)
    require(rows(r"test_exit=(\d+)", text) == ["0" if omit else "101"], name)
    if omit:
        require("BOTH 1418431533 " in text, name)
    else:
        require(
            "writable pages appeared during device or processor restore" in text, name
        )
    print(name, "saved page", values[0][2], "held after restore", len(set(held)))


def controls():
    for name, detail in [
        (
            "fast-wall",
            "wall clock (0x4b564d00) page 45837 offset 0x8 expected 0x2, read 0x6, allowed {45838}",
        ),
        (
            "clock-byte",
            "system time page 54030 offset 0x0 expected 0x2, read 0x3, allowed {54030}",
        ),
    ]:
        text = read(name)
        require(digest(text, "rewind_lab") == digest(read("fall"), "rewind_lab"), name)
        require(
            f"REFUSED case={name} run=1 paused=true error=restore: {detail}" in text
            and "test_exit=101" in text,
            name,
        )
        print(name, "refused while parked")
    text = read("fall")
    require("Brought up 1 node, 2 CPU" in text and "test_exit=0" in text, "fall")
    require(
        rows(r"FALL run=(\d+) parked=true unmark=refused", text)
        == list(map(str, range(1, 21))),
        "park",
    )
    hashes = rows(
        r"SURVIVED case=fall run=\d+ event=PowerOff source=power pages=\d+ hash=([0-9a-f]{64})",
        text,
    )
    require(len(hashes) == 20 and len(set(hashes)) == 1, "fall")
    print("fall 20 recoveries and one digest")


if __name__ == "__main__":
    trace("trace-fall", 2)
    trace("trace-load", 1)
    trace("trace-omit", 1, True)
    controls()
