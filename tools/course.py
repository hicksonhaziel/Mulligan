"""The golf course that every figure of this repository is drawn on.

Colours for day and night, turf, trees, the flag, and words as outlines of the
National Park typeface (SIL Open Font License 1.1, see glyphs.LICENSE). The
outlines and an arrow of our own are in glyphs.json, so a figure looks the same on every computer.
"""

import json
import math
import re
from pathlib import Path
from random import Random

GLYPHS = json.loads((Path(__file__).parent / "glyphs.json").read_text())
Colors = dict[str, str]
DAY: Colors = {
    "rough": "#12603f", "contour": "#2b7d59", "shadow": "#0a3f2c", "cut": "#3f9a55",
    "tree": "#0a4430", "leaf": "#1b7a4e", "fair": "#93cf63", "stripe": "#a9dc78",
    "green": "#c9ee9a", "sand": "#f6e3ae", "lip": "#e4c985", "water": "#2d8fe3",
    "wave": "#6bb8f5", "flag": "#ff4a26", "line": "#ffffff", "ink": "#0b2f21",
    "card": "#ffffff", "rule": "#cfe0d2", "soft": "#4c6b5b",
}  # fmt: skip
NIGHT: Colors = {
    "rough": "#0b1f2a", "contour": "#1c3b48", "shadow": "#050f16", "cut": "#1d5148",
    "tree": "#06131b", "leaf": "#143341", "fair": "#4fa36a", "stripe": "#5db378",
    "green": "#b9f08a", "sand": "#d9c48c", "lip": "#b39c63", "water": "#1f6fd0",
    "wave": "#5aa6f2", "flag": "#ff5a36", "line": "#f4ffe9", "ink": "#050f16",
    "card": "#e9f3e4", "rule": "#b9ccb9", "soft": "#46604f",
}  # fmt: skip


def svg(width: int, height: int, label: str, body: list[str]) -> str:
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{label}">'
    )
    clip = f'<clipPath id="page"><rect width="{width}" height="{height}" rx="20"/>'
    return share(
        "\n".join(
            [
                head,
                clip + "</clipPath>",
                '<g clip-path="url(#page)">',
                *body,
                "</g></svg>",
                "",
            ]
        )
    )


def share(drawing: str) -> str:
    """Keep the outline of each letter once and point to it."""
    shapes: dict[str, str] = {}

    def point(found: re.Match[str]) -> str:
        name = shapes.setdefault(found[2], f"g{len(shapes)}")
        return f'<use href="#{name}" x="{found[1]}"/>'

    drawing = re.sub(
        r'<path transform="translate\((\d+)\)" d="([^"]+)"/>', point, drawing
    )
    kept = "".join(f'<path id="{name}" d="{shape}"/>' for shape, name in shapes.items())
    head, rest = drawing.split("\n", 1)
    return f"{head}\n<defs>{kept}</defs>\n{rest}"


def text(
    x: float,
    y: float,
    words: str,
    color: str,
    size: float = 28,
    weight: int = 500,
    anchor: str = "start",
) -> str:
    """Words as outlines, so no computer needs the typeface."""
    face = GLYPHS[str(weight)]
    scale, glyphs = size / face["units"], face["glyphs"]
    wide = sum(glyphs[one][0] for one in words) * scale
    x -= {"start": 0.0, "middle": wide / 2, "end": wide}[anchor]
    at, shapes = 0, []
    for one in words:
        step, shape = glyphs[one]
        if shape:
            shapes.append(f'<path transform="translate({at})" d="{shape}"/>')
        at += step
    return (
        f'<g fill="{color}" transform="translate({x:.1f} {y:.1f}) '
        f'scale({scale:.5f} {-scale:.5f})">{"".join(shapes)}</g>'
    )


def line(points: str, color: str, width: float = 5, more: str = "") -> str:
    return (
        f'<path d="{points}" fill="none" stroke="{color}" stroke-width="{width:g}" '
        f'stroke-linecap="round"{more}/>'
    )


def blob(x: float, y: float, wide: float, high: float, wobble: float, seed: int) -> str:
    """A closed shape with a soft, uneven edge."""
    dice = Random(seed)
    a, b = dice.random() * 6.28, dice.random() * 6.28
    points = []
    for step in range(48):
        turn = math.tau * step / 48
        reach = 1 + wobble * (
            math.sin(2 * turn + a) * 0.6 + math.sin(3 * turn + b) * 0.4
        )
        points.append(
            f"{x + wide * reach * math.cos(turn):.1f},"
            f"{y + high * reach * math.sin(turn):.1f}"
        )
    return "M" + "L".join(points) + "Z"


def crown(x: float, y: float, radius: float, lobes: int, turn: float) -> str:
    around = [
        (x + radius * math.cos(turn + math.tau * step / lobes),
         y + radius * math.sin(turn + math.tau * step / lobes))
        for step in range(lobes)
    ]  # fmt: skip
    lobe = radius * 2 * math.sin(math.pi / lobes) * 0.56
    arcs = "".join(
        f"A{lobe:.1f},{lobe:.1f} 0 0 1 {px:.1f},{py:.1f}"
        for px, py in around[1:] + around[:1]
    )
    return f"M{around[0][0]:.1f},{around[0][1]:.1f}{arcs}Z"


def trees(places: list[tuple[float, float, float]], c: Colors) -> list[str]:
    dice = Random(5)
    shade, dark, light = "", "", ""
    for x, y, radius in sorted(places, key=lambda one: one[1]):
        lobes, turn = 7 + int(dice.random() * 3), dice.random() * 6
        shade += crown(x + radius * 0.42, y + radius * 0.5, radius, lobes, turn)
        dark += crown(x, y, radius, lobes, turn)
        light += crown(x - radius * 0.2, y - radius * 0.24, radius * 0.5, lobes, turn)
    layers = (("shadow", shade), ("tree", dark), ("leaf", light))
    return [f'<path fill="{c[name]}" d="{shapes}"/>' for name, shapes in layers]


def turf(lanes: list[str], width: int, page: tuple[int, int], c: Colors) -> list[str]:
    """Mown lanes with the same edge, shadow and stripes as the letters of the logo."""
    joined = "".join(lanes)
    more = ' stroke-linejoin="round"'
    stripes = "".join(
        f"M{x},0h30L{x + 30 - page[1] * 0.36:.0f},{page[1]}h-30Z"
        for x in range(0, page[0] + 260, 60)
    )
    return [
        f'<g transform="translate(7 10)">{line(joined, c["shadow"], width + 18, more)}</g>',
        line(joined, c["cut"], width + 18, more),
        line(joined, c["fair"], width, more),
        '<mask id="turf" maskUnits="userSpaceOnUse" x="0" y="0" '
        f'width="{page[0]}" height="{page[1]}">{line(joined, "#fff", width, more)}</mask>',
        f'<path mask="url(#turf)" fill="{c["stripe"]}" d="{stripes}"/>',
    ]


def flag(x: float, y: float, c: Colors) -> list[str]:
    return [
        f'<ellipse cx="{x}" cy="{y}" rx="8" ry="6" fill="{c["ink"]}"/>',
        line(f"M{x},{y}l44,30", c["ink"], 5, ' opacity=".3"'),
        line(f"M{x},{y}v-104", c["line"], 6),
        f'<path fill="{c["flag"]}" d="M{x + 3},{y - 104}l58,20l-58,22z"/>',
    ]
