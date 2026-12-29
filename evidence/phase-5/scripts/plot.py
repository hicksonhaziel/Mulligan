"""Draw both quantiles from the checked measurements, in milliseconds."""

import math
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
SERIES = (
    ("all", "Full release", "#5b608d", "circle"),
    ("runs", "Held ranges", "#bd4b16", "rect"),
    ("hot", "Hot pages", "#007766", "diamond"),
)
SIZES = (0, 100, 1000, 10000, 100000)


def points(summary):
    result = {}
    for policy, n, k, p50, p99 in re.findall(
        r"^(all|runs|hot) pages=(\d+) .* fast=(\d+) rewind_fast=([\d.]+)/([\d.]+)$",
        summary,
        re.MULTILINE,
    ):
        key = policy, int(n)
        pair = float(p50), float(p99)
        if key in result or not 1 <= pair[0] <= pair[1] <= 200:
            raise ValueError(key)
        if int(k) != {0: 19, 100000: 4}.get(key[1], 20):
            raise ValueError("sample count")
        result[key] = pair
    if set(result) != {(policy, n) for policy, *_ in SERIES for n in SIZES}:
        raise ValueError("missing or extra curve point")
    return result


def marker(x, y, color, shape):
    if shape == "circle":
        path = f'<circle cx="{x}" cy="{y}" r="5"/>'
    else:
        angle = 45 if shape == "diamond" else 0
        path = f'<rect x="-4.5" y="-4.5" width="9" height="9" transform="translate({x} {y}) rotate({angle})"/>'
    return f'<g stroke="{color}" stroke-width="2.5" fill="white">{path}</g>'


def draw(values):
    yield '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 466" role="img" aria-labelledby="title">'
    yield '<title id="title">Rewind duration by number of extra pages written</title>'
    yield '<rect width="940" height="466" fill="white"/>'
    yield '<g font-family="DejaVu Sans, sans-serif" font-size="14" fill="#243550">'
    yield '<text x="34" y="37" font-size="22" font-weight="bold">Rewind time in milliseconds</text>'
    yield '<text x="34" y="64">Two processors · 768 MiB · Log scale · Excludes full RAM hashes</text>'
    for i, (_, title, color, shape) in enumerate(SERIES):
        x = 492 + 140 * i
        yield marker(x, 32, color, shape)
        yield f'<text x="{x + 13}" y="37">{title}</text>'
    for panel, caption in enumerate(("Median", "99th percentile")):
        x = 82 + 456 * panel
        yield f'<text x="{x}" y="101" font-size="17" font-weight="bold">{caption}</text>'

        def y(t):
            return round(350 - 228 * math.log10(t) / math.log10(200), 1)

        for t in (1, 3, 10, 30, 100, 200):
            yield f'<path d="M{x - 12},{y(t)}h373" stroke="#d5dee8"/>'
            yield f'<text x="{x - 21}" y="{y(t) + 5}" text-anchor="end">{t:,}</text>'
        for j, n in enumerate(SIZES):
            yield f'<text x="{x + 86 * j}" y="378" text-anchor="middle">{n:,}</text>'
        for key, _, color, shape in SERIES:
            xy = [(x + 86 * j, y(values[key, n][panel])) for j, n in enumerate(SIZES)]
            line = " ".join(f"{a},{b}" for a, b in xy)
            yield f'<polyline points="{line}" stroke="{color}" fill="none" stroke-width="2.5"/>'
            for a, b in xy:
                yield marker(a, b, color, shape)
    yield '<text x="470" y="411" text-anchor="middle" font-weight="bold">Extra 4 KiB pages written per job</text>'
    yield '<text x="470" y="445" text-anchor="middle">19, 20, 20, 20 and 4 timed returns per policy. At these counts p99 is the sample maximum.</text>'
    yield "</g></svg>"


if __name__ == "__main__":
    print("\n".join(draw(points((DATA / "summary.txt").read_text()))))
