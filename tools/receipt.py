"""Render selected trials of the recorded MCP session, in order.

python3 tools/receipt.py          draw the animation and the README diagram
python3 tools/receipt.py --check  compare both to the trial and VMM logs
python3 tools/receipt.py --html   write a self-contained player to stdout

Each scene holds for reading. The timestamps come from the VMM.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path

from course import DAY, blob, flag, line, share, text, trees, turf

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "evidence/repairs/logs/virtax"
OUT = ROOT / ".github/assets/receipt.svg"
DIAGRAM = OUT.with_name("mark.svg")
# Seven scenes share one hole. Five balls, one for each trial, fly from the tee.
# They reach the green when the whole order passes, and the pond when it fails.
TEE, POND, PIN = (92, 372), (356, 372), (574, 372)
BALLS = ((-34, 6), (-14, -18), (4, 14), (24, -8), (-10, 2))


@dataclass(frozen=True)
class Scene:
    name: str
    first: str
    second: str
    prices: str
    outcome: str
    first_job: int
    job: int
    elapsed: float
    sale: str
    receipt: str
    evidence: str


# The captions describe the fixed shop fixture. Check its measurements
# against both the guest results and the VMM before rendering them.
CAPTIONS = {
    "alone": ("Control", "Run the receipt", "on its own.", "3", "p", "Receipt passes"),
    "after": (
        "Failure",
        "Run the sale first.",
        "It leaves tea at 2.",
        "3 → 2",
        "pf",
        "Receipt fails",
    ),
    "undo": ("Undo", "Restore only", "the price.", "3 → 2 → 3", "pp", "Receipt passes"),
    "replay": (
        "Replay",
        "Set the price to 2.",
        "Skip the sale.",
        "3 → 2",
        "f",
        "Same failure",
    ),
    "replace": (
        "Patch 1",
        "The receipt passes.",
        "The sale breaks.",
        "3 → 3",
        "pfp",
        "Sale fails",
    ),
    "append": (
        "Patch 2",
        "Raise it to 4?",
        "Still wrong.",
        "3 → 2 → 4",
        "ppf",
        "Receipt fails",
    ),
    "restore": (
        "Patch 3",
        "Keep the sale.",
        "Restore in finally.",
        "3 → 2 → 3",
        "ppp",
        "All tests pass",
    ),
}


def recording() -> list[Scene]:
    rows = [
        json.loads(line) for line in (LOGS / "trials.jsonl").read_bytes().splitlines()
    ]
    proof = rows[1]["proof"]
    [change] = proof["changes"]
    assert proof["verdict"] == "proved"
    assert change == {
        "kind": "global",
        "target": 'test_shop.prices["tea"]',
        "before": "3",
        "after": "2",
    }
    lines = (LOGS / "returns.raw").read_bytes().splitlines()
    assert rows[-1]["answer"]["jobs"] == len(lines) == 96
    stamps = []
    for number, raw in enumerate(lines, 1):
        line = re.sub(r"\x1b\[[0-9;]+m", "", raw.decode())
        assert f"job rewound job={number} full={str(number % 10 == 0).lower()} " in line
        stamps.append(datetime.fromisoformat(line.split()[0].replace("Z", "+00:00")))
    assert stamps == sorted(stamps)
    scenes: list[Scene] = []
    for key, (name, first, second, prices, expected, outcome) in CAPTIONS.items():
        patch = ""
        if key in proof["checks"]:
            history = proof["trials"]
            end = rows[1]["answer"]["jobs"]
            stage = key
            # The illustrated price is the value at the receipt test.
            field = "before" if stage in ("alone", "undo") else "after"
            assert prices.split()[-1] == change[field]
        else:
            [row] = [r for r in rows[3:6] if r["answer"]["report"]["mode"] == key]
            patch = row["answer"]["report"]["diff"]
            history = row["trials"]
            end = row["answer"]["jobs"]
            stage = "candidate"
        selected = [
            (i, trial)
            for i, trial in enumerate(history, end - len(history) + 1)
            if trial["stage"] == stage
        ]
        job, chosen = selected[-1]
        verdicts = chosen["results"]
        assert len(selected) == 5 and all(t["results"] == verdicts for _, t in selected)
        assert "".join(v[0] for v in verdicts) == expected
        if key in ("after", "replay"):
            assert verdicts[-1] == proof["trials"][0]["results"][-1]
        assert not scenes or scenes[-1].job < job
        evidence = "\n\n".join(
            part
            for part in (
                re.sub(r"\x1b\[[0-9;]+m", "", lines[job - 1].decode()),
                json.dumps(chosen, indent=2),
                patch,
            )
            if part
        )
        scenes.append(
            Scene(
                name,
                first,
                second,
                prices,
                outcome,
                selected[0][0],
                job,
                (stamps[job - 1] - stamps[0]).total_seconds(),
                expected[-2:-1],
                expected[-1],
                evidence,
            )
        )
    return scenes


def card() -> str:
    """The part of the scorecard that never changes."""
    c = DAY
    return "\n".join(
        [
            f'<path fill="{c["shadow"]}" d="M760 59h340v372h-340z"/>',
            f'<path fill="{c["card"]}" d="M752 50h340v372h-340z"/>',
            text(780, 98, "Tea shop", c["ink"], 32, 700),
            line("M780 122h284M780 268h284M780 370h284", c["rule"], 2.5),
            text(780, 168, "test_sale", c["ink"], 23),
            text(780, 234, "test_receipt", c["ink"], 23),
            text(780, 306, "tea should cost", c["soft"], 22),
            text(780, 344, "the receipt says", c["soft"], 22),
            text(1064, 306, "3", c["ink"], 26, 700, "end"),
        ]
    )


def verdict(y: int, state: str) -> str:
    """A golf card circles a good hole and boxes a bad one."""
    c = DAY
    if not state:
        return text(1064, y + 8, "not run", c["soft"], 22, 500, "end")
    if state == "p":
        shape = f'<rect x="994" y="{y - 20}" width="70" height="40" rx="20"'
        word, color = "pass", c["cut"]
    else:
        shape = f'<rect x="994" y="{y - 20}" width="70" height="40"'
        word, color = "fail", c["flag"]
    return f'{shape} fill="none" stroke="{color}" stroke-width="4"/>' + text(
        1029, y + 7, word, c["ink"], 22, 700, "middle"
    )


def hole() -> str:
    c = DAY
    (px, py), (gx, gy) = POND, PIN
    return "\n".join(
        [
            *turf([f"M{TEE[0]},{TEE[1]}H{gx}"], 62, (1160, 530), c),
            f'<path fill="{c["cut"]}" d="{blob(px, py, 74, 46, 0.09, 2)}"/>',
            f'<path fill="{c["water"]}" d="{blob(px, py, 66, 38, 0.09, 2)}"/>',
            line(f"M{px + 26},{py - 18}q6,-5 12,0t12,0", c["wave"], 3),
            f'<path fill="{c["cut"]}" d="{blob(gx, gy, 72, 52, 0.07, 4)}"/>',
            f'<path fill="{c["green"]}" d="{blob(gx, gy, 64, 44, 0.07, 4)}"/>',
            *flag(gx, gy - 14, c),
            f'<circle cx="{TEE[0]}" cy="{TEE[1] - 17}" r="5" fill="{c["flag"]}"/>',
            f'<circle cx="{TEE[0]}" cy="{TEE[1] + 17}" r="5" fill="{c["flag"]}"/>',
        ]
    )


def ticks(first: int, last: int, color: str) -> str:
    """One line for each return, longer where the monitor compared all RAM."""
    marks = "".join(
        f"M{67 + 8 * (j - 1)} 463v{18 if j % 10 == 0 else 10}"
        for j in range(first, last + 1)
    )
    return f'<path class="ticks" d="{marks}" stroke="{color}" stroke-width="4"/>'


def frame(i: int, scene: Scene) -> str:
    c = DAY
    ok = "f" not in (scene.sale, scene.receipt)
    x, y = PIN if ok else POND
    balls = [
        f'<circle class="trial{j}" style="--x:{TEE[0] - x - dx}px;--y:{TEE[1] - y - dy}px" '
        f'cx="{x + dx}" cy="{y + dy}" r="8" fill="#fff" stroke="{c["ink"]}" stroke-width="1.5"/>'
        for j, (dx, dy) in enumerate(BALLS)
    ]
    says = DAY["ink"] if scene.receipt == "p" else DAY["flag"]
    return "\n".join(
        [
            f'<g id="scene{i}" opacity="{1 if i == 1 else 0}">',
            text(64, 84, scene.name, c["green"], 27, 700),
            text(62, 150, scene.first, c["line"], 52, 700),
            text(62, 208, scene.second, c["line"], 52, 700),
            text(64, 270, 'prices["tea"]', c["green"], 26),
            text(222, 270, scene.prices, c["line"], 28, 700),
            text(620, 84, f"{scene.outcome}, 5 of 5", c["line"], 26, 700, "end"),
            *balls,
            '<g class="slip">',
            verdict(161, scene.sale),
            verdict(227, scene.receipt),
            text(1064, 344, scene.prices[-1], says, 26, 700, "end"),
            text(780, 403, f"return {scene.job}", c["ink"], 23, 700),
            "</g>",
            ticks(1, scene.job, c["line"]),
            '<g class="timestamp">',
            text(1093, 479, f"{scene.job} of 96, +{scene.elapsed:.2f} s", c["line"],
                 22, 500, "end"),
            "</g></g>",
        ]
    )  # fmt: skip


def css(n: int) -> str:
    # The second scene stays visible in static viewers and reduced motion.
    # Crossfade the captions. Play one ball for each trial.
    end = 100 / n
    duration = 4 * n
    rules = [
        "<style>",
        "@media (prefers-reduced-motion: no-preference) {",
        "@keyframes show {",
        "0% { opacity:0 }",
        f"{end * 0.05:g}%, {end:g}% {{ opacity:1 }}",
        f"{end * 1.05:g}%, 100% {{ opacity:0 }}",
        "}",
        "@keyframes trial {",
        "0% { opacity:1; transform:translate(var(--x),var(--y)); "
        "animation-timing-function:cubic-bezier(.2,.6,.4,1) }",
        f"{end * 0.2:g}%, {end * 1.1:g}% {{ opacity:1; transform:none }}",
        f"{end * 1.12:g}%, 100% {{ opacity:0; transform:none }}",
        "}",
    ]
    for i in range(n):
        delay = 4 * (i - n) - 0.25
        timing = f"{duration}s {delay}s infinite"
        rules.append(f"#scene{i} {{ animation:show {timing} }}")
        for j in range(5):
            rules.append(
                f"#scene{i} .trial{j} {{ animation:trial {duration}s {delay + 0.22 * j:g}s infinite }}"
            )
    return "\n".join([*rules, "}", "</style>"])


def draw(scenes: list[Scene]) -> str:
    c = DAY
    return share(
        "\n".join(
            [
                '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="530" viewBox="0 0 1160 530" role="img" aria-labelledby="title summary">',
                '<title id="title">The price left by the sale</title>',
                '<desc id="summary">Seven selections from 96 returns to one prepared shop. '
                "Undoing the price change makes the receipt pass. Replaying just that change "
                "brings back the failure. Restoring the price in finally preserves the sale.</desc>",
                css(len(scenes)),
                f'<rect width="1160" height="530" fill="{c["rough"]}" rx="20"/>',
                *[
                    f'<path fill="none" stroke="{c["contour"]}" stroke-width="2" opacity=".6" '
                    f'd="{blob(470, 300, reach, reach * 0.42, 0.06, 8)}"/>'
                    for reach in range(130, 440, 62)
                ],
                *trees(
                    [
                        (690, 318, 17),
                        (704, 346, 12),
                        (682, 428, 15),
                        (34, 306, 13),
                        (44, 432, 15),
                        (1128, 300, 14),
                        (1124, 330, 10),
                    ],
                    c,
                ),
                hole(),
                '<g class="slip">',
                card(),
                "</g>",
                ticks(1, 96, c["cut"]),
                *[frame(i, scene) for i, scene in enumerate(scenes)],
                "</svg>",
                "",
            ]
        )
    )


def diagram(scenes: list[Scene]) -> str:
    """The README follows the first set of four checks, in return order."""
    tests = scenes[:4]
    assert [t.first_job for t in tests] == [44, 45, 46, 47]
    assert [t.name for t in tests] == ["Control", "Failure", "Undo", "Replay"]
    labels = ("Alone", "Sale first", "Undo", "Replay")
    rows = []
    for i, (label, trial) in enumerate(zip(labels, tests, strict=True)):
        price = trial.prices.split()[-1]
        word, color = (
            ("PASS", "#215f3a") if trial.receipt == "p" else ("FAIL", "#b32d14")
        )
        rows.append(f"""<g transform="translate(0 {110 + 55 * i})">
<path d="M89 0h16m-6-6 6 6-6 6" stroke="#ffbd0a" fill="none" stroke-width="3"/>
<text x="121" y="10" text-anchor="start">{label}</text>
<text x="326" y="10" fill="#ffbd0a" font-weight="700">{price}</text>
<path d="M355 0h28m-8-8 8 8-8 8" stroke="#acb5ae" fill="none" stroke-width="3"/>
<text x="444" y="9" fill="#1a1d1b" font-size="25" font-family="monospace">#{trial.first_job}</text>
<g transform="translate(544 0) rotate(-4)">
<rect x="-51" y="-22" width="102" height="44" rx="4" stroke="{color}" stroke-width="2.5" fill="none"/>
<text y="9" font-size="26" font-weight="700" fill="{color}">{word}</text>
</g>
</g>""")
    teeth = "l6 6 6-6" * 18
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 338" role="img" aria-labelledby="title desc">
<title id="title">Four jobs from one mark</title>
<desc id="desc">Each job begins with tea at 3. The host keeps the verdict after each rewind.
The receipt passes alone, fails after the sale, passes on undo and fails on replay.</desc>
<rect width="640" height="338" rx="18" fill="#1a1d1b"/>
<rect x="392" y="9" width="233" height="22" rx="10" fill="#0c0f0e"/>
<path fill="#fffdf5" d="M400 311{teeth}V21H400Z"/>
<g font-family="Arial, Helvetica, sans-serif" font-size="31" text-anchor="middle" fill="#fffdf5">
<path fill="#ffbd0a" d="M23 51l15-11v22zm18 0 15-11v22z"/>
<text x="70" y="61" font-size="29" font-weight="700" text-anchor="start">Same mark</text>
<text x="326" y="61" font-size="25" fill="#acb5ae">Price</text>
<text x="508" y="61" font-size="28" font-weight="700" fill="#1a1d1b">Host report</text>
<path d="M22 79H378" stroke="#5c645e"/><path d="M415 79H599" stroke="#777b71"/>
<path d="M89 110V275M67 193H89" stroke="#ffbd0a" stroke-width="3"/>
<rect x="17" y="150" width="55" height="87" rx="8" fill="#ffbd0a"/>
<text x="44" y="180" fill="#1a1d1b" font-size="23" font-weight="700">Tea</text>
<text x="44" y="220" fill="#1a1d1b" font-size="36" font-weight="700">{tests[0].prices}</text>
{chr(10).join(rows)}
</g>
</svg>
"""


def player(svg: str, scenes: list[Scene]) -> str:
    panels = []
    for s in scenes:
        panels.append(
            f"<section hidden><h2>Return {s.job} · {escape(s.name)}</h2>"
            f"<pre>{escape(s.evidence)}</pre></section>"
        )
    template = Path(__file__).with_suffix(".html").read_text()
    assert template.count("<!-- replay -->") == template.count("<!-- trials -->") == 1
    return template.replace("<!-- replay -->", svg).replace(
        "<!-- trials -->", "\n".join(panels)
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to check the recording")
    subprocess.run(
        [sys.executable, str(LOGS.parents[1] / "scripts/check.py")],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    scenes = recording()
    svg = draw(scenes)
    images = {OUT: svg, DIAGRAM: diagram(scenes)}
    if sys.argv[1:] == ["--check"]:
        player(svg, scenes)
        for path, content in images.items():
            if not path.exists() or path.read_text() != content:
                sys.exit(
                    f"{path.name} changed. Draw again with python3 tools/receipt.py"
                )
    elif sys.argv[1:] == ["--html"]:
        print(player(svg, scenes))
    elif len(sys.argv) == 1:
        for path, content in images.items():
            path.write_text(content)
    else:
        sys.exit("usage: python3 tools/receipt.py [--check | --html]")
