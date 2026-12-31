"""Draw the figures of the front page, for a light and a dark screen.

python3 tools/figures.py          write .github/assets/*.svg
python3 tools/figures.py --check  fail if a file differs from its data

The plot shows every run in the raw logs, not a summary of them.
"""

import json
import math
import statistics
import sys
from pathlib import Path

from course import (
    DAY,
    NIGHT,
    Colors,
    blob,
    flag,
    line,
    svg,
    text,
    trees,
    turf,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".github/assets"
LOGS = ROOT / "evidence/phase-6/logs/final"


def checked(name: str) -> list[float]:
    lines = (LOGS / name).read_text().splitlines()
    rows = [json.loads(one) for one in lines if '"checked_us"' in one]
    return [row["checked_us"] / 1000 for row in rows]


def runs(c: Colors) -> str:
    """Closest to the pin: a ball lies as far from the flag as its run took."""
    wide, high, pin_x, pin_y, scale = 1760, 500, 190, 262, 1.66

    def at(ms: float, degrees: float) -> tuple[float, float]:
        turn = math.radians(degrees)
        return pin_x + ms * scale * math.cos(turn), pin_y + ms * scale * math.sin(turn)

    rewinds, replaced = checked("rewind.log"), checked("replacement.log")
    body = [f'<rect width="{wide}" height="{high}" fill="{c["rough"]}"/>']
    body += turf([f"M{pin_x},{pin_y}C500,{pin_y - 40} 1200,{pin_y + 40} 1800,{pin_y}"],
                 200, (wide, high), c)  # fmt: skip
    body.append(
        f'<path fill="{c["green"]}" d="{blob(pin_x, pin_y, 118, 104, 0.07, 3)}"/>'
    )
    body.append('<clipPath id="below"><path d="M0,122H1760V500H0Z"/></clipPath>')
    for ms in range(100, 901, 100):
        reach = ms * scale
        body.append(
            f'<circle cx="{pin_x}" cy="{pin_y}" r="{reach:.0f}" fill="none" '
            f'stroke="{c["line"]}" stroke-width="2" opacity=".38" clip-path="url(#below)"/>'
        )
        x, y = at(ms, math.degrees(math.asin(min(0.86, 204 / reach))))
        body.append(f'<path fill="{c["rough"]}" d="{blob(x, y - 9, 54, 20, 0, 1)}"/>')
        body.append(text(x, y, f"{ms} ms", c["line"], 25, 500, "middle"))
    body += flag(pin_x, pin_y, c)
    for values, spread in ((replaced, 5.0), (rewinds, 0.0)):
        for order, value in enumerate(values):
            # The golden angle keeps neighbours apart; only the distance has a meaning.
            around = order * 137.508 % 360
            sweep = spread or (9.0 if value > 100 else 180.0)
            x, y = at(value, (around / 180 - 1) * sweep)
            body.append(
                f'<circle cx="{x + 2:.1f}" cy="{y + 3:.1f}" r="8" fill="{c["ink"]}" opacity=".35"/>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="#fff" '
                f'stroke="{c["ink"]}" stroke-width="1.5"/>'
            )
    middle = [statistics.median_low(one) for one in (rewinds, replaced)]
    body += [
        text(40, 62, f"Rewind the same machine: {middle[0]:.0f} ms", c["line"], 34, 700),
        text(40, 98, "median of 30, first three near 200 ms", c["line"], 25),
        text(1720, 62, f"Replace it from a saved point: {middle[1]:.0f} ms",
             c["line"], 34, 700, "end"),
        text(1720, 98, "median of 30", c["line"], 25, 500, "end"),
    ]  # fmt: skip
    label = (
        "Thirty rewinds and thirty replacements as golf balls, each as far from the "
        "flag as it took until a file read back"
    )
    return svg(wide, high, label, body)


def loop(c: Colors) -> str:
    wide, high, tee_x, tee_y = 1760, 640, 330, 330
    ends = [(900, 128), (980, 330), (900, 530)]

    def lane(x: float, y: float, lift: float = 0) -> str:
        bend = y - tee_y
        return (
            f"M{tee_x},{tee_y}C{tee_x + 190},{tee_y + bend * 0.25 + lift:.0f} "
            f"{x - 290},{y + lift:.0f} {x},{y}"
        )

    body = [f'<rect width="{wide}" height="{high}" fill="{c["rough"]}"/>']
    for reach in range(120, 1500, 74):
        body.append(
            f'<path fill="none" stroke="{c["contour"]}" stroke-width="2" opacity=".6" '
            f'd="{blob(tee_x + 120, tee_y, reach * 1.25, reach, 0.08, 8)}"/>'
        )
    body += trees(
        [(60, 60, 30), (112, 40, 22), (40, 118, 24), (96, 98, 18), (50, 590, 32),
         (108, 612, 24), (152, 588, 18), (40, 528, 20), (470, 600, 26), (520, 616, 20),
         (420, 618, 18), (440, 40, 24), (492, 58, 18), (396, 28, 18), (1150, 216, 20),
         (1118, 232, 15), (1130, 440, 22), (1166, 456, 16)], c)  # fmt: skip
    # The road to the tee: everything that has to happen only once.
    body += [
        line(f"M-20,{tee_y}H{tee_x}", c["shadow"], 40, ' opacity=".55"'),
        line(f"M-20,{tee_y}H{tee_x}", c["sand"], 26),
    ]
    body += turf([lane(*end) for end in ends], 74, (wide, high), c)
    rows = [("adds a row", "pass"), ("drops the database", "fail"),
            ("panics the kernel", "crash")]  # fmt: skip
    # Where each test comes down.
    (gx, gy), (sx, sy), (wx, wy) = ends
    body += [
        f'<path fill="{c["cut"]}" d="{blob(gx, gy, 92, 74, 0.08, 4)}"/>',
        f'<path fill="{c["green"]}" d="{blob(gx, gy, 80, 62, 0.08, 4)}"/>',
        f'<path fill="{c["cut"]}" d="{blob(sx, sy, 88, 66, 0.13, 9)}"/>',
        f'<path fill="{c["lip"]}" d="{blob(sx, sy, 76, 54, 0.13, 9)}"/>',
        f'<path fill="{c["sand"]}" d="{blob(sx + 2, sy + 4, 71, 49, 0.13, 9)}"/>',
        f'<path fill="{c["cut"]}" d="{blob(wx, wy, 96, 72, 0.1, 2)}"/>',
        f'<path fill="{c["water"]}" d="{blob(wx, wy, 84, 60, 0.1, 2)}"/>',
        line(f"M{wx + 20},{wy - 30}q8,-7 16,0t16,0M{wx - 50},{wy + 32}q8,-7 16,0t16,0",
             c["wave"], 4),
        f'<circle cx="{wx}" cy="{wy}" r="20" fill="none" stroke="{c["line"]}" '
        'stroke-width="3" opacity=".7"/>',
    ]  # fmt: skip
    body += flag(gx + 26, gy - 8, c)
    for x, y in ends:
        body.append(line(lane(x, y, -22), c["line"], 5))
        body.append(line(lane(x, y, 24), c["line"], 5, ' stroke-dasharray="1 13"'))
        body.append(f'<circle cx="{x}" cy="{y}" r="10" fill="#fff"/>')
    body += [
        f'<circle cx="{tee_x}" cy="{tee_y - 24}" r="7" fill="{c["flag"]}"/>',
        f'<circle cx="{tee_x}" cy="{tee_y + 24}" r="7" fill="{c["flag"]}"/>',
        f'<circle cx="{tee_x}" cy="{tee_y}" r="12" fill="#fff"/>',
        text(tee_x - 20, tee_y - 66, "the mark", c["line"], 38, 700, "middle"),
        text(40, tee_y + 66, "prepare once:", c["line"], 28, 700),
        text(40, tee_y + 102, "boot, database, fixtures", c["line"], 28),
        text(545, 122, "test", c["line"], 30, 700),
        text(545, 556, "rewind", c["line"], 30, 700),
    ]
    # The notebook stays outside the machine, so a rewind cannot change it.
    left, right, top, bottom = 1220, 1712, 40, 600
    body += [
        f'<path fill="{c["shadow"]}" d="M{left + 8},{top + 11}H{right + 8}V{bottom + 11}H{left + 8}Z"/>',
        f'<path fill="{c["card"]}" d="M{left},{top}H{right}V{bottom}H{left}Z"/>',
        text(left + 32, top + 54, "Notebook", c["ink"], 38, 700),
        text(left + 32, top + 90, "outside the machine, never rewound", c["soft"], 25),
    ]
    for order, (does, verdict) in enumerate(rows):
        y = top + 118 + order * 147
        middle, x = y + 73, right - 86
        body.append(line(f"M{left + 32},{y}H{right - 32}", c["rule"], 3))
        body.append(text(left + 32, middle - 6, f"test {order + 1}", c["ink"], 32, 700))
        body.append(text(left + 32, middle + 30, does, c["soft"], 27))
        # A golf card circles a good hole and boxes a bad one.
        body.append(
            f'<circle cx="{x}" cy="{middle}" r="44" fill="none" stroke="{c["cut"]}" stroke-width="5"/>'
            if verdict == "pass"
            else f'<path fill="none" stroke="{c["flag"]}" stroke-width="5" '
            f'd="M{x - 54},{middle - 34}h108v68h-108z"/>'
        )
        body.append(text(x, middle + 9, verdict, c["ink"], 28, 700, "middle"))
    label = (
        "One prepared machine is marked, like a tee. Each test is a shot from it, and "
        "a rewind brings the ball back. The results are kept in a notebook outside the machine."
    )
    return svg(wide, high, label, body)


def main() -> None:
    old = []
    for name, draw in (("runs", runs), ("loop", loop)):
        for shade, colors in (("light", DAY), ("dark", NIGHT)):
            path, new = OUT / f"{name}-{shade}.svg", draw(colors)
            if "--check" not in sys.argv:
                path.write_text(new)
            elif not path.exists() or path.read_text() != new:
                old.append(str(path.relative_to(ROOT)))
    if old:
        sys.exit("draw again with python3 tools/figures.py: " + " ".join(old))


if __name__ == "__main__":
    main()
