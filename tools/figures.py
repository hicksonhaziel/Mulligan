"""Draw the figures of the front page, for a light and a dark screen.

python3 tools/figures.py          write .github/assets/*.svg
python3 tools/figures.py --check  fail if a file differs from its data

The plot shows every run in the raw logs, not a summary of them.
"""

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".github/assets"
LOGS = ROOT / "evidence/phase-6/logs/final"
FONT = "Inter,-apple-system,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
LIGHT = {"paper": "#ffffff", "ink": "#191919", "soft": "#666666", "grid": "#e2e2e2"}
DARK = {"paper": "#191919", "ink": "#efefef", "soft": "#9c9c9c", "grid": "#383838"}
LIGHT |= {"blue": "#257de0", "gray": "#8a8a8a"}
DARK |= {"blue": "#338ced", "gray": "#8a8a8a"}
Colors = dict[str, str]


def svg(width: int, height: int, label: str, body: list[str]) -> str:
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{label}" '
        f'font-family="{FONT}">'
    )
    return "\n".join([head, *body, "</svg>", ""])


def text(
    x: float,
    y: float,
    words: str,
    color: str,
    size: int = 17,
    anchor: str = "start",
    more: str = "",
) -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
        f'text-anchor="{anchor}"{more}>{words}</text>'
    )


def line(points: str, color: str, more: str = "") -> str:
    return f'<path d="{points}" fill="none" stroke="{color}" stroke-width="2"{more}/>'


def logo(c: Colors) -> str:
    body = [
        # A line that leaves the mark and comes back to it.
        line("M34 60 H74 A20 20 0 0 0 74 20 H44", c["ink"], ' stroke-linecap="round"'),
        f'<path d="M50 11 L38 20 L50 29 Z" fill="{c["ink"]}"/>',
        f'<path d="M22 48 L34 60 L22 72 L10 60 Z" fill="{c["blue"]}"/>',
        text(116, 58, "Mulligan", c["ink"], 50, more=' font-weight="600"'),
    ]
    return svg(340, 84, "Mulligan", body)


def checked(name: str) -> list[float]:
    lines = (LOGS / name).read_text().splitlines()
    rows = [json.loads(one) for one in lines if '"checked_us"' in one]
    return [row["checked_us"] / 1000 for row in rows]


def runs(c: Colors) -> str:
    left, right, top = 40, 1160, 900

    def x(ms: float) -> float:
        return left + (right - left) * ms / top

    body = [f'<rect width="1200" height="330" rx="8" fill="{c["paper"]}"/>']
    for ms in range(0, top + 1, 100):
        body.append(line(f"M{x(ms):g} 40 V268", c["grid"], ' opacity="0.8"'))
        body.append(
            text(x(ms), 296, f"{ms} ms" if ms else "0", c["soft"], 15, "middle")
        )
    rows = [
        ("Rewind the same machine", "rewind.log", 110, "blue"),
        ("Replace it from a saved point", "replacement.log", 222, "gray"),
    ]
    halo = f' stroke="{c["paper"]}" stroke-width="6" paint-order="stroke"'
    for title, log, y, color in rows:
        values = checked(log)
        middle = statistics.median_low(values)
        for value in values:
            body.append(
                f'<circle cx="{x(value):.1f}" cy="{y}" r="7" fill="{c[color]}" '
                f'fill-opacity="0.55" stroke="{c["paper"]}" stroke-width="1.5"/>'
            )
        body.append(line(f"M{x(middle):.1f} {y - 17} V{y + 17}", c["ink"]))
        name = f'{title}, <tspan font-weight="600">median {middle:.0f} ms</tspan>'
        side = "start" if middle < top / 3 else "end"
        at = left if side == "start" else x(max(values))
        body.append(text(at, y - 30, name, c["ink"], 19, side, halo))
    body.append(text(x(statistics.mean(checked("rewind.log")[:3])) + 34, 116,
                     "the first three, while it learns", c["soft"], 15))  # fmt: skip
    label = "Every one of 30 rewinds and 30 replacements, until a file reads back"
    return svg(1200, 330, label, body)


def loop(c: Colors) -> str:
    caps = ' letter-spacing="2"'
    body = [
        f'<rect width="1200" height="380" rx="8" fill="{c["paper"]}"/>',
        text(40, 68, "PREPARE ONCE", c["soft"], 15, more=caps),
        text(40, 122, "boot, database, fixtures", c["soft"], 15),
        line("M40 92 H258", c["ink"]),
        f'<path d="M276 74 L294 92 L276 110 L258 92 Z" fill="{c["blue"]}"/>',
        text(276, 56, "MARK", c["ink"], 15, "middle", caps + ' font-weight="600"'),
        line("M294 92 H440 M360 92 V292 H440 M360 192 H440", c["ink"]),
        line("M276 336 V124", c["blue"], ' stroke-dasharray="6 5"'),
        f'<path d="M269 126 L276 113 L283 126 Z" fill="{c["blue"]}"/>',
        line("M1016 48 H1160 V336 H1016 Z", c["ink"]),
        text(1016, 34, "NOTEBOOK", c["ink"], 15, more=caps),
        text(1016, 362, "outside the machine", c["soft"], 15),
    ]
    jobs = [
        (92, "TEST 1", "adds a row", "pass"),
        (192, "TEST 2", "drops the database", "fail"),
        (292, "TEST 3", "panics the kernel", "crash"),
    ]
    for y, name, does, verdict in jobs:
        body += [
            f'<rect x="440" y="{y - 30}" width="300" height="60" fill="none" '
            f'stroke="{c["ink"]}" stroke-width="2"/>',
            text(460, y - 5, name, c["ink"], 15, more=caps),
            text(460, y + 17, does, c["soft"], 15),
            line(f"M740 {y} H1000", c["ink"]),
            f'<path d="M1000 {y - 6} L1012 {y} L1000 {y + 6} Z" fill="{c["ink"]}"/>',
            text(1032, y + 6, verdict, c["ink"], 17),
            line(f"M590 {y + 30} V{y + 44} H276", c["blue"], ' stroke-dasharray="6 5"'),
            text(604, y + 49, "rewind", c["soft"], 15),
        ]
    label = (
        "One prepared machine is marked. Each test starts at the mark, sends its "
        "result to a notebook outside the machine, and is undone by a rewind."
    )
    return svg(1200, 380, label, body)


def main() -> None:
    old = []
    for name, draw in (("logo", logo), ("runs", runs), ("loop", loop)):
        for shade, colors in (("light", LIGHT), ("dark", DARK)):
            path, new = OUT / f"{name}-{shade}.svg", draw(colors)
            if "--check" not in sys.argv:
                path.write_text(new)
            elif not path.exists() or path.read_text() != new:
                old.append(str(path.relative_to(ROOT)))
    if old:
        sys.exit("draw again with python3 tools/figures.py: " + " ".join(old))


if __name__ == "__main__":
    main()
