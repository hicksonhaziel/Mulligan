"""Render selected trials of the recorded MCP session, in order.

python3 tools/receipt.py          draw the recorded trials as an animation
python3 tools/receipt.py --check  compare it to the trial and VMM logs
python3 tools/receipt.py --html   write a self-contained player to stdout

Each scene holds for reading. The timestamps come from the VMM.
"""

import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "evidence/repairs/logs/virtax"
OUT = ROOT / ".github/assets/receipt.svg"
PAPER, INK = "#fff9e9", "#10213a"
BLUE, GRAY = "#84caff", "#9aafc7"
FONT = "'Inter','Segoe UI',Helvetica,Arial,sans-serif"
MONO = "'SFMono-Regular',Consolas,'Liberation Mono',monospace"


@dataclass(frozen=True)
class Scene:
    name: str
    first: str
    second: str
    prices: str
    outcome: str
    job: int
    elapsed: float
    sale: str
    receipt: str
    digest: str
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
                job,
                (stamps[job - 1] - stamps[0]).total_seconds(),
                expected[-2:-1],
                expected[-1],
                hashlib.sha256(lines[job - 1]).hexdigest(),
                evidence,
            )
        )
    return scenes


def text(
    x: int,
    y: int,
    words: str,
    fill: str,
    size: int,
    *,
    mono: bool = False,
    end: bool = False,
    weight: int = 500,
    tracking: float = 0,
) -> str:
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
        f'font-family="{MONO if mono else FONT}" font-weight="{weight}" '
        f'letter-spacing="{tracking}" text-anchor="{"end" if end else "start"}">'
        f"{escape(words)}</text>"
    )


def paper() -> str:
    # A fixed tear line and a cup with a tea bag. No external fonts or images.
    return "\n".join(
        [
            '<rect x="736" y="60" width="372" height="14" rx="7" fill="#050d1c"/>',
            f'<path fill="{PAPER}" d="M752 67h340v354' + "l-10 -8 -10 8" * 17 + 'Z"/>',
            '<path d="M752 67h340v8H752z" fill="#dad8cb"/>',
            f'<g fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">',
            '<path d="M787 125h35v7a17.5 17.5 0 0 1-35 0z M822 128h3a6 6 0 0 1-5 11 M784 154h43 M797 116c5-5-5-7 0-13 M807 116c5-5-5-7 0-13"/>',
            "</g>",
            text(845, 141, "TEA SHOP", INK, 25, weight=800, tracking=1.4),
            '<path d="M784 174H1060 M784 277H1060 M784 362H1060" stroke="#929382" stroke-width="1.8" stroke-dasharray="5 5"/>',
            text(784, 214, "test_sale", INK, 20, mono=True),
            text(784, 253, "test_receipt", INK, 20, mono=True),
            text(784, 313, "EXPECTED", INK, 17, mono=True, weight=700),
            text(784, 343, "RECEIPT", INK, 17, mono=True, weight=700),
            text(1059, 313, "3", INK, 23, mono=True, end=True, weight=700),
        ]
    )


def ticket(scene: Scene) -> str:
    labels = {"p": ("PASS", "#046951"), "f": ("FAIL", "#b02b28"), "": ("—", "#64716e")}
    result = []
    for y, state in ((214, scene.sale), (253, scene.receipt)):
        word, color = labels[state]
        result.append(text(1059, y, word, color, 20, mono=True, weight=800, end=True))
    # Use the first 64 bits of the event's hash as a printer stripe.
    bits = f"{int(scene.digest[:16], 16):064b}"
    bars = "".join(f"M{784 + j * 3} 378v17" for j, bit in enumerate(bits) if bit == "1")
    result.extend(
        [
            text(
                1059,
                343,
                scene.prices[-1],
                labels[scene.receipt][1],
                23,
                mono=True,
                end=True,
                weight=700,
            ),
            f'<path d="{bars}" stroke="{INK}" stroke-width="2"/>',
            text(
                1059, 393, f"#{scene.job:03d}", INK, 19, mono=True, end=True, weight=700
            ),
        ]
    )
    return "\n".join(result)


def frame(i: int, scene: Scene) -> str:
    ok = "f" not in (scene.sale, scene.receipt)
    accent = "#69e4c0" if ok else "#ff9786"
    mark = f"{i + 1:02d}  /  {len(CAPTIONS):02d}"
    ticks = "".join(
        f"M{67 + 8 * j} 463v{18 if (j + 1) % 10 == 0 else 10}" for j in range(scene.job)
    )
    active = 1 if i == 1 else 0
    return "\n".join(
        [
            f'<g id="scene{i}" opacity="{active}">',
            text(67, 135, mark, GRAY, 18, mono=True),
            text(188, 135, scene.name.upper(), BLUE, 19, weight=700, tracking=2),
            text(64, 210, scene.first, "#ffffff", 52, weight=700, tracking=-1.5),
            text(64, 269, scene.second, "#ffffff", 52, weight=700, tracking=-1.5),
            text(66, 332, 'prices["tea"]', GRAY, 25, mono=True),
            text(308, 332, scene.prices, "#f6fbff", 28, mono=True, weight=700),
            *[
                f'<circle class="trial{j}" cx="{77 + 27 * j}" cy="390" r="8" fill="{accent}"/>'
                for j in range(5)
            ],
            text(225, 398, f"{scene.outcome}  ·  5/5", accent, 24, weight=700),
            '<g class="slip"><g class="printing">',
            ticket(scene),
            "</g></g>",
            f'<path class="ticks" d="{ticks}" stroke="{BLUE}" stroke-width="4"/>',
            '<g class="timestamp">',
            text(
                1093,
                479,
                f"{scene.job:02d} / 96   +{scene.elapsed:.2f} s",
                "#e4f1ff",
                19,
                mono=True,
                end=True,
            ),
            "</g></g>",
        ]
    )


def css(n: int) -> str:
    # The second scene stays visible in static viewers and reduced motion.
    # Crossfade the captions. Bring in one dot for each trial.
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
        "0% { opacity:0 }",
        f"{end * 0.04:g}%, {end * 1.1:g}% {{ opacity:1 }}",
        f"{end * 1.12:g}%, 100% {{ opacity:0 }}",
        "}",
        "@keyframes feed {",
        "0% { transform:translateY(-13px) }",
        f"{end * 0.08:g}%, 100% {{ transform:translateY(0) }}",
        "}",
    ]
    for i in range(n):
        delay = 4 * (i - n) - 0.25
        timing = f"{duration}s {delay}s infinite"
        rules.append(f"#scene{i} {{ animation:show {timing} }}")
        rules.append(f"#scene{i} .printing {{ animation:feed {timing} }}")
        for j in range(5):
            rules.append(
                f"#scene{i} .trial{j} {{ animation:trial {duration}s {delay + 0.16 * j:g}s infinite }}"
            )
    return "\n".join([*rules, "}", "</style>"])


def draw(scenes: list[Scene]) -> str:
    ticks = "".join(
        f"M{67 + 8 * j} 463v{18 if (j + 1) % 10 == 0 else 10}" for j in range(96)
    )
    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="530" viewBox="0 0 1160 530" role="img" aria-labelledby="title summary">',
            '<title id="title">The price left by the sale</title>',
            '<desc id="summary">Seven selections from 96 returns to one prepared shop. '
            "Undoing the price change makes the receipt pass. Replaying just that change "
            "brings back the failure. Restoring the price in finally preserves the sale.</desc>",
            css(len(scenes)),
            '<rect width="1160" height="530" fill="#101e34" rx="22"/>',
            '<path d="M76 71h20a10 10 0 0 0 0-20H80l6-6M80 51l6 6" fill="none" '
            f'stroke="{BLUE}" stroke-width="3.8" stroke-linejoin="round" stroke-linecap="round"/>',
            f'<path d="M66 71l8-8 8 8-8 8z" fill="{BLUE}"/>',
            text(126, 69, "MULLIGAN", "#f7faff", 20, weight=800, tracking=2),
            text(
                302,
                69,
                "VIRTAX   /   ONE MARK   /   REPLAY",
                GRAY,
                17,
                mono=True,
                tracking=0.4,
            ),
            '<g class="slip">',
            paper(),
            "</g>",
            f'<path class="ticks" d="{ticks}" stroke="#3d506b" stroke-width="4"/>',
            *[frame(i, scene) for i, scene in enumerate(scenes)],
            "</svg>",
            "",
        ]
    )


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
    if sys.argv[1:] == ["--check"]:
        player(svg, scenes)
        if not OUT.exists() or OUT.read_text() != svg:
            sys.exit("draw again with python3 tools/receipt.py")
    elif sys.argv[1:] == ["--html"]:
        print(player(svg, scenes))
    elif len(sys.argv) == 1:
        OUT.write_text(svg)
    else:
        sys.exit("usage: python3 tools/receipt.py [--check | --html]")
