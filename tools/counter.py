"""Plot the guest's counter against its recorded output clock.

Run python3 tools/counter.py to redraw it, or pass --check to compare.
The two statements on the host fall between ticks. A sample is complete
when its last byte arrives. These timestamps do not measure rewind speed.
"""

import json
import re
import sys
from bisect import bisect_left
from itertools import accumulate
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "evidence/film/logs"
OUT = ROOT / ".github/assets/counter.svg"
TICK = re.compile(r"\x1b7\x1b\[1;80H\x1b\[7m counter +(\d+) \x1b\[0m\x1b8")


class Clock:
    def __init__(self, side: str):
        path = LOGS / f"r1-break-it-{side}.cast"
        head, *events = map(json.loads, path.read_text().splitlines())
        self.start = head["timestamp"]
        self.seconds, kind, chunks = zip(*events, strict=True)
        assert set(kind) == {"o"} and sorted(self.seconds) == list(self.seconds)
        self.ends = list(accumulate(map(len, chunks)))
        self.text = "".join(chunks)

    def at(self, end: int) -> float:
        return float(self.seconds[bisect_left(self.ends, end)])

    def reply(self, line: str) -> float:
        text = f"\r\n{line}\r\n"
        assert self.text.count(text) == 1
        return self.at(self.text.index(text) + len(text))


def chart() -> str:
    guest, host = Clock("guest"), Clock("host")
    assert guest.start == host.start
    mark = host.reply("mark ok released=0")
    rewind = host.reply("rewind ok released=5407")
    points = [(guest.at(m.end()), int(m[1])) for m in TICK.finditer(guest.text)]
    assert [value for _, value in points] == [*range(1, 58), *range(29, 59)]
    assert points[27][0] <= mark < points[28][0]
    assert points[56][0] < rewind < points[57][0]

    def x(seconds: float) -> int:
        return round(seconds * 13.4)

    def y(n: int) -> int:
        return round(289 - n * 3.35)

    # Mark the last count before each host reply, then the first new count.
    dots = "\n".join(f'<circle cx="{x(t)}" cy="{y(n)}" r="2.65"/>' for t, n in points)
    guides = "\n".join(
        f'<path d="M{x(t)} 72V298" stroke="#3d423f" stroke-dasharray="3 7"/>'
        f'<text x="{x(t)}" y="332">{t}s</text>'
        for t in (5, 15, 25, 35, 45)
    )
    labels = []
    for i, word, dx, dy in (
        (27, "Mark at", -57, -42),
        (56, "Rewind at", 0, -41),
        (57, "Next tick", 59, 78),
    ):
        seconds, n = points[i]
        u, v = x(seconds), y(n)
        labels.append(f"""<g transform="translate({u} {v})">
<circle r="3.4" fill="#1a1d1b" stroke="#fffdf5" stroke-width="2.1"/>
<path d="M0 {5 if dy > 0 else -5}V{42 if dy > 0 else -30}" stroke="#ffbd0a" stroke-width="2.5"/>
<text x="{dx}" y="{dy}" font-size="29">{word} <tspan font-size="42" font-weight="700">{n}</tspan></text>
</g>""")
    a, b = x(points[56][0]), x(points[57][0])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 355" role="img" aria-labelledby="title desc">
<title id="title">The next number after 57 was 29</title>
<desc id="desc">Counter in a Linux guest by seconds of recorded output.
The mark was at 28. After 57 the guest rewound and counted on from 29.</desc>
<rect width="640" height="355" rx="18" fill="#1a1d1b"/>
<g font-family="Arial, Helvetica, sans-serif" text-anchor="middle" fill="#fffdf5">
<path d="M23 44l15 -11v22zm18 0 15 -11v22z" fill="#ffbd0a"/>
<text x="68" y="53" font-size="28" font-weight="700" text-anchor="start">Guest counter</text>
<g font-size="26" fill="#c7cbc5">
{guides}
</g>
<path d="M28 298H615" stroke="#646864"/>
<path d="M{x(mark)} {y(28)}H{b}" stroke="#9a8650" stroke-width="2" stroke-dasharray="5 6"/>
<path d="M{a} {y(57) + 5}L{b} {y(29) - 5}" stroke="#ffbd0a" stroke-width="3" stroke-dasharray="4 6"/>
<g fill="#ffbd0a">
{dots}
</g>
{chr(10).join(labels)}
</g>
</svg>
"""


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to check the recording")
    svg = chart()
    if sys.argv[1:] == ["--check"]:
        if OUT.read_text() != svg:
            raise SystemExit(
                "The counter differs from the recording. Run tools/counter.py."
            )
    elif len(sys.argv) == 1:
        OUT.write_text(svg)
    else:
        raise SystemExit("usage: python3 tools/counter.py [--check]")
