"""Draw the two architecture pictures on the front page.

    uv run --with fonttools --with brotli python tools/drawings.py

The facts come from docs/architecture.md and docs/state.md. Letters become
outlines, so the pictures look the same on every computer.
"""

from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "demo/page/fonts/familjen-grotesk.woff2"
OUT = ROOT / ".github/assets"
THEMES = {
    "light": {"bg": "#f5f4ee", "ink": "#191a18", "soft": "#62635c", "hot": "#ffbd0a"},
    "dark": {"bg": "#191a18", "ink": "#f5f4ee", "soft": "#a5a69d", "hot": "#ffbd0a"},
}


class Sheet:
    def __init__(self, theme: str, size: tuple[int, int], title: str):
        self.c = THEMES[theme]
        self.size, self.title = size, title
        self.parts: list[str] = []
        self.fonts = {
            w: instantiateVariableFont(TTFont(FONT), {"wght": w}) for w in (500, 700)
        }

    def text(
        self,
        x: float,
        y: float,
        words: str,
        color: str = "ink",
        size: float = 18,
        weight: int = 500,
        anchor: str = "start",
        track: float = 0,
    ) -> None:
        font = self.fonts[weight]
        glyphs, names, widths = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
        scale = size / font["head"].unitsPerEm
        steps = [widths[names[ord(c)]][0] * scale + track for c in words]
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * (sum(steps) - track)
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".removesuffix(".0"))
        for c, step in zip(words, steps, strict=True):
            glyphs[names[ord(c)]].draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
            x += step
        self.parts.append(f'<path fill="{self.c[color]}" d="{pen.getCommands()}"/>')

    def label(self, x: float, y: float, words: str, anchor: str = "start") -> None:
        self.text(x, y, words.upper(), "soft", 15, 500, anchor, 1.9)

    def line(
        self, d: str, color: str = "ink", width: float = 2, more: str = ""
    ) -> None:
        self.parts.append(
            f'<path d="{d}" fill="none" stroke="{self.c[color]}" stroke-width="{width}"{more}/>'
        )

    def tip(self, x: float, y: float, way: str) -> None:
        """An arrow head with its point at x, y."""
        d = {
            "r": "l-13 -6.5v13z",
            "l": "l13 -6.5v13z",
            "d": "l-6.5 -13h13z",
            "u": "l-6.5 13h13z",
        }[way]
        self.parts.append(f'<path d="M{x} {y}{d}" fill="{self.c["ink"]}"/>')

    def box(
        self, x: float, y: float, w: float, name: str, note: str, kind: str
    ) -> None:
        """New parts are solid, changed ones outlined, unchanged ones thin."""
        h = 76
        fill = self.c["ink"] if kind == "new" else "none"
        edge = self.c["soft"] if kind == "same" else self.c["ink"]
        width = 1.2 if kind == "same" else 2.2
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{edge}" stroke-width="{width}"/>'
        )
        ink = "bg" if kind == "new" else "ink"
        self.text(x + w / 2, y + 33, name, ink, 20, 700, "middle", 0.2)
        self.text(
            x + w / 2, y + 57, note, ink if kind == "new" else "soft", 16, 500, "middle"
        )

    def cell(self, x: float, y: float, state: str) -> None:
        """One piece of state, 22 wide."""
        fill = {"marked": self.c["ink"], "changed": self.c["hot"]}.get(state, "none")
        edge = self.c["soft"] if state == "empty" else self.c["ink"]
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="22" height="22" fill="{fill}" stroke="{edge}" stroke-width="1.6"/>'
        )

    def svg(self) -> str:
        w, h = self.size
        body = "\n".join(self.parts)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{self.title}">\n'
            f'<rect width="{w}" height="{h}" fill="{self.c["bg"]}"/>\n{body}\n</svg>\n'
        )


def parts(theme: str) -> Sheet:
    s = Sheet(theme, (1200, 640), "The parts of Mulligan and virtax on one server")
    # The server, with the bracket that virtax draws over a worker.
    s.label(600, 50, "One server", "middle")
    s.line("M40 70H1160M40 62v16M1160 62v16", width=1.6)

    s.box(40, 250, 190, "Your program", "pytest, SDK or MCP", "same")
    s.box(300, 110, 220, "Notebook", "4 MiB, never rewound", "new")
    s.box(300, 250, 220, "mulligan-host", "queue, deadlines, report", "new")
    s.box(630, 250, 200, "virtax-vmm", "mark and rewind", "changed")

    s.line("M230 288H288")
    s.tip(300, 288, "r")
    s.label(40, 350, "One line per job")
    s.line("M410 198V238")
    s.tip(410, 186, "u")
    s.tip(410, 250, "d")
    s.line("M532 288H618")
    s.tip(520, 288, "l")
    s.tip(630, 288, "r")
    s.label(575, 350, "Local socket", "middle")

    # The machine. Everything inside goes back.
    s.line("M930 110H1160V326H930Z", width=2.2)
    s.label(1045, 354, "The machine", "middle")
    s.text(1045, 378, "everything inside goes back", "soft", 16, 500, "middle")
    s.parts.append(
        f'<rect x="950" y="126" width="190" height="58" fill="{s.c["ink"]}"/>'
    )
    s.text(1045, 162, "mulligan-agent", "bg", 20, 700, "middle", 0.2)
    s.line("M1045 184V214")
    s.tip(1045, 226, "d")
    s.line("M950 226H1140V284H950Z", width=1.6)
    s.text(1045, 262, "one job", "ink", 20, 700, "middle", 0.2)
    s.line("M532 155H938")
    s.tip(520, 155, "l")
    s.tip(950, 155, "r")
    s.label(725, 142, "Job in, result out", "middle")
    s.line("M842 288H918")
    s.tip(830, 288, "l")
    s.tip(930, 288, "r")
    s.label(880, 274, "Bell", "middle")
    s.label(880, 312, "Rewind", "middle")

    # What the monitor asks of virtax.
    s.line("M690 326V392H480V418M770 326V392H860V418")
    s.tip(480, 430, "d")
    s.tip(860, 430, "d")
    s.box(360, 430, 240, "virtax_host", "kernel module, memory layers", "same")
    s.box(740, 430, 240, "Storage server", "writes go to a scratch map", "changed")
    s.line("M860 518V556", more=' stroke-dasharray="5 5"')
    s.tip(860, 506, "u")
    s.line("M740 560H980M740 569H980M740 578H980", width=1.8)
    s.label(1000, 566, "Real disk")
    s.text(1000, 589, "only read while marked", "soft", 16)

    for y, kind, words in (
        (470, "new", "new in Mulligan"),
        (502, "changed", "virtax, changed in our fork"),
        (534, "same", "as it was"),
    ):
        fill = s.c["ink"] if kind == "new" else "none"
        edge, width = (s.c["soft"], 1.2) if kind == "same" else (s.c["ink"], 2.2)
        s.parts.append(
            f'<rect x="40" y="{y}" width="26" height="18" fill="{fill}" stroke="{edge}" stroke-width="{width}"/>'
        )
        s.text(78, y + 15, words, "soft", 16)
    return s


def rewind(theme: str) -> Sheet:
    s = Sheet(
        theme, (1200, 640), "What a job changes, and what a rewind puts back or leaves"
    )
    columns = (270, 580, 890)
    for x, name in zip(columns, ("Mark", "One job", "Rewind"), strict=True):
        s.text(x, 104, name, "ink", 26, 700)
    s.line("M360 96H556")
    s.tip(570, 96, "r")
    s.line("M700 96H866")
    s.tip(880, 96, "r")
    s.line("M1000 96H1130V40H300V66")
    s.tip(300, 78, "d")
    s.parts.append(f'<rect x="590" y="28" width="250" height="24" fill="{s.c["bg"]}"/>')
    s.label(715, 45, "Next job, same boot", "middle")

    m, c, e = "marked", "changed", "empty"
    rows = (
        (
            "Processors",
            "KVM",
            (m, m),
            (c, c),
            (m, m),
            ("registers saved", "run the job", "put back, then checked"),
        ),
        (
            "Devices, clocks",
            "virtax-vmm",
            (m, m, m),
            (c, m, c),
            (m, m, m),
            ("stopped and saved", "move on", "put back, then checked"),
        ),
        (
            "Memory",
            "virtax_host",
            (m,) * 8,
            (m, c, m, m, c, c, m, m),
            (m,) * 8,
            (
                "frozen as a layer",
                "writes get private pages",
                "dropped, or copied back",
            ),
        ),
        (
            "Disk",
            "storage server",
            (m,) * 8,
            (m, m, c, m, m, m, c, m),
            (m,) * 8,
            (
                "writes held from now on",
                "writes go to a scratch map",
                "map emptied",
            ),
        ),
    )
    y = 132
    for name, owner, *states, notes in rows:
        s.line(f"M40 {y}H1160", "soft", 0.8)
        s.text(40, y + 36, name, "ink", 20, 700)
        s.text(40, y + 62, owner, "soft", 16)
        for x, cells, note in zip(columns, states, notes, strict=True):
            for i, state in enumerate(cells):
                s.cell(x + 29 * i, y + 18, state)
            s.text(x, y + 64, note, "soft", 16)
        y += 88
    y += 14
    s.line(f"M40 {y}H1160", "ink", 2.2)
    s.text(40, y + 36, "Notebook", "ink", 20, 700)
    s.text(40, y + 62, "outside the mark", "soft", 16)
    for x, full, note in zip(
        columns,
        (0, 1, 1),
        ("holds the next job", "takes the result", "keeps it for the host"),
        strict=True,
    ):
        for i in range(8):
            s.cell(x + 29 * i, y + 18, c if i < full else e)
        s.text(x, y + 64, note, "soft", 16)
    s.cell(40, 596, m)
    s.text(72, 613, "as marked", "soft", 16)
    s.cell(170, 596, c)
    s.text(202, 613, "written by the job", "soft", 16)
    return s


if __name__ == "__main__":
    for theme in THEMES:
        (OUT / f"parts-{theme}.svg").write_text(parts(theme).svg())
        (OUT / f"rewind-{theme}.svg").write_text(rewind(theme).svg())
