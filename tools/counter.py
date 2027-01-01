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
        return round(30 + seconds * 20)

    def y(n: int) -> int:
        return 332 - n * 4

    # Mark the last count before each host reply, then the first new count.
    dots = "\n".join(f'<circle cx="{x(t)}" cy="{y(n)}" r="4.3"/>' for t, n in points)
    guides = "\n".join(
        f'<path d="M{x(t)} 58V340" stroke="#3d423f" stroke-dasharray="3 7"/>'
        f'<text x="{x(t)}" y="382">{t}s</text>'
        for t in (5, 15, 25, 35, 45)
    )
    labels = []
    for i, word, offset in (
        (27, "Mark at", -47),
        (56, "Rewind at", -44),
        (57, "Next tick", 76),
    ):
        seconds, n = points[i]
        u, v = x(seconds), y(n)
        labels.append(f"""<g transform="translate({u} {v})">
<circle r="9" fill="#1b1e1d" stroke="#ffbd0a" stroke-width="4"/>
<path d="M0 {12 if offset > 0 else -12}V{offset * 0.45:.0f}" stroke="#ffbd0a" stroke-width="2"/>
<text y="{offset}" font-size="29">{word} <tspan font-size="42" font-weight="bold">{n}</tspan></text>
</g>""")
    a, b = x(points[56][0]), x(points[57][0])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 410" role="img" aria-labelledby="title desc">
<title id="title">The next number after 57 was 29</title>
<desc id="desc">Counter in a Linux guest by seconds of recorded output.
The mark was at 28. After 57 the guest rewound and counted on from 29.</desc>
<rect width="1000" height="410" rx="20" fill="#1b1e1d"/>
<g font-family="Arial, sans-serif" text-anchor="middle" fill="#f5f4ef">
<path d="M46 48l15 -11v22zm18 0 15 -11v22z" fill="#ffbd0a"/>
<text x="94" y="55" font-size="22" fill="#f5f4ef" text-anchor="start">Guest counter</text>
<g font-size="22" fill="#c7cbc5">
{guides}
</g>
<path d="M48 348H952" stroke="#646864"/>
<path d="M{x(mark)} {y(28)}H{b}" stroke="#9a8650" stroke-width="2" stroke-dasharray="5 6"/>
<path d="M{a} {y(57) + 12}L{b} {y(29) - 12}" stroke="#ffbd0a" stroke-width="3" stroke-dasharray="4 6"/>
<g fill="#ffbd0a">
{dots}
</g>
{chr(10).join(labels)}
</g>
</svg>
"""


if __name__ == "__main__":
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
