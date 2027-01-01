"""Render selected trials of the recorded MCP session, in order.

python3 tools/receipt.py          draw the diagram
python3 tools/receipt.py --check  compare it to the trial and VMM logs
python3 tools/receipt.py --html   write a page with every selected trial to stdout

The timestamps come from the VMM.
"""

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
DIAGRAM = ROOT / ".github/assets/mark.svg"


@dataclass(frozen=True)
class Scene:
    name: str
    prices: str
    first_job: int
    job: int
    elapsed: float
    sale: str
    receipt: str
    evidence: str


# The captions describe the fixed shop fixture. Check its measurements
# against both the guest results and the VMM before rendering them.
CAPTIONS = {
    "alone": ("Control", "3", "p"),
    "after": ("Failure", "3 → 2", "pf"),
    "undo": ("Undo", "3 → 2 → 3", "pp"),
    "replay": ("Replay", "3 → 2", "f"),
    "replace": ("Charge 3", "3 → 3", "pfp"),
    "append": ("Leave 4", "3 → 2 → 4", "ppf"),
    "restore": ("Restore in finally", "3 → 2 → 3", "ppp"),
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
    for key, (name, prices, expected) in CAPTIONS.items():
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
                prices,
                selected[0][0],
                job,
                (stamps[job - 1] - stamps[0]).total_seconds(),
                expected[-2:-1],
                expected[-1],
                evidence,
            )
        )
    return scenes


def diagram(scenes: list[Scene]) -> str:
    """The evidence page shows the first set of four checks, in return order."""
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


def page(svg: str, scenes: list[Scene]) -> str:
    verdict = {"p": "pass", "f": "<b>fail</b>", "": "not run"}
    rows = "\n".join(
        f"<tr><td>{escape(s.name)}<td>{s.prices}<td>{verdict[s.sale]}"
        f"<td>{verdict[s.receipt]}<td>{s.job}<td>{s.elapsed:.2f} s"
        for s in scenes
    )
    trials = "\n".join(
        f"<details><summary>Return {s.job} · {escape(s.name)}</summary>"
        f"<pre>{escape(s.evidence)}</pre></details>"
        for s in scenes
    )
    html = Path(__file__).with_suffix(".html").read_text()
    for name, part in {"diagram": svg, "rows": rows, "trials": trials}.items():
        assert html.count(f"<!-- {name} -->") == 1
        html = html.replace(f"<!-- {name} -->", part)
    return html


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to check the recording")
    subprocess.run(
        [sys.executable, str(LOGS.parents[1] / "scripts/check.py")],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    scenes = recording()
    svg = diagram(scenes)
    if sys.argv[1:] == ["--check"]:
        page(svg, scenes)
        if not DIAGRAM.exists() or DIAGRAM.read_text() != svg:
            sys.exit("mark.svg changed. Draw again with python3 tools/receipt.py")
    elif sys.argv[1:] == ["--html"]:
        print(page(svg, scenes))
    elif len(sys.argv) == 1:
        DIAGRAM.write_text(svg)
    else:
        sys.exit("usage: python3 tools/receipt.py [--check | --html]")
