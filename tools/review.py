"""Run the process demonstration and check the recording without a VM."""

import argparse
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from itertools import permutations
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
REPAIRS = ROOT / "evidence/repairs"
SHOP = ROOT / "examples/leaky-suite/test_shop.py"
TESTS = ("price", "sale", "receipt")
EDITS = {
    "replace": "Charge 3 during the sale",
    "append": "Leave the price at 4",
    "restore": "Put the old price back in `finally`",
}


class Pairs(NamedTuple):
    sale: int
    receipt: int
    total: int

    def columns(self) -> str:
        return f"{self.sale}/{self.total} | {self.receipt}/{self.total}"


def scores(process: Path) -> dict[str, Pairs]:
    records = [
        json.loads(line)
        for line in (process / "trials.jsonl").read_bytes().splitlines()
    ]
    rows: dict[str, list[list[str]]] = {"original": []}
    for record in records[3:6]:
        edit = record["answer"]["report"]["mode"]
        rows[edit] = []
        for trial in record["trials"]:
            key = edit if trial["stage"] == "candidate" else "original"
            rows[key].append(trial["results"])
    return {
        edit: Pairs(
            sum(r[1] == "p" for r in batch), sum(r[2] == "p" for r in batch), len(batch)
        )
        for edit, batch in rows.items()
    }


def compare(process: Path) -> list[dict[str, Any]]:
    checker = runpy.run_path(str(REPAIRS / "scripts/check.py"))
    recorded = REPAIRS / "logs/virtax"
    checker["check"](process, "process")
    checker["check"](recorded, "virtax")
    answers = [
        json.loads(line)
        for line in (process / "result.jsonl").read_bytes().splitlines()
    ]
    saved = checker["read"](recorded / "result.jsonl")
    for current, prior in zip(answers, saved, strict=True):
        for key in ("tool", "arguments", "status", "jobs", "order"):
            assert current[key] == prior[key], key
        if current["tool"] == "list_changes":
            # Interpreter inventory can differ. Compare the proved changes.
            assert current["report"]["proved"] == prior["report"]["proved"]
        else:
            assert current["report"] == prior["report"], current["tool"]
    return answers


def expected(edit: str, order: tuple[str, ...]) -> list[str]:
    if edit == "restore":
        return []
    if edit == "replace":
        return ["sale"]
    # Both the discounted price and 4 break every subsequent price check.
    return list(order[order.index("sale") + 1 :])


def fresh(directory: Path, order: tuple[str, ...]) -> list[str]:
    """Collect the actual edited file in a separate interpreter for each order."""
    report = directory / ("-".join(order) + ".xml")
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--junitxml={report}",
            *(f"test_shop.py::test_{key}" for key in order),
        ],
        cwd=directory,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""},
        stdout=subprocess.PIPE,
        text=True,
        timeout=30,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stdout)
    cases = ET.parse(report).findall(".//testcase")
    assert [c.attrib["name"] for c in cases] == [f"test_{key}" for key in order]
    failed = []
    for key, case in zip(order, cases, strict=True):
        assert [child.tag for child in case] in ([], ["failure"])
        if case.find("failure") is not None:
            failed.append(key)
    assert result.returncode == int(bool(failed)), result.stdout
    return failed


def check_orders(out: Path, answers: list[dict[str, Any]]) -> dict[str, int]:
    """Apply only the three exact diffs verified against the fixture by compare()."""
    trials = []
    totals = {}
    proposals = {
        a["report"]["mode"]: a["report"] for a in answers if a["tool"] == "try_patch"
    }
    assert list(proposals) == list(EDITS)
    for edit in ("original", *EDITS):
        passed = 0
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / SHOP.name
            source.write_bytes(SHOP.read_bytes())
            if edit != "original":
                patch = proposals[edit]["diff"]
                subprocess.run(
                    ["git", "apply", "--no-index", "-"],
                    input=patch,
                    text=True,
                    cwd=directory,
                    check=True,
                )
                assert (
                    hashlib.sha256(source.read_bytes()).hexdigest()
                    == proposals[edit]["candidate"]
                )
                (out / f"{edit}.patch").write_text(patch)
            for order in permutations(TESTS):
                failed = fresh(directory, order)
                assert failed == expected(edit, order), (edit, order, failed)
                trials.append({"edit": edit, "order": order, "failed": failed})
                passed += not failed
        totals[edit] = passed
    (out / "orders.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
    return totals


def summary(
    answers: list[dict[str, Any]],
    paired: dict[str, Pairs],
    counts: dict[str, int],
    pick: str | None,
) -> str:
    proof = answers[1]["report"]
    [change] = proof["changes"]
    lines = [
        "# Which patch keeps the sale and fixes the receipt?",
        "",
        f"The sale left `{change['target']}` at {change['after']} instead of {change['before']}. "
        f"Putting it back passed {proof['checks']['undo']}/5 times. "
        f"Setting just that price on a clean start reproduced the failure {proof['checks']['replay']}/5 times.",
        "",
        "## Live on this runner",
        "",
        f"The MCP client ran {answers[-1]['jobs']} process trials. Each edit faced five paired "
        "checks of the full order. Then plain pytest collected fresh files for all six possible orders.",
        "",
        "| Version | Sale passes | Receipt passes | Decision | Orders passing |",
        "|---|---:|---:|---|---:|",
        f"| Original | {paired['original'].columns()} | Control | {counts['original']}/6 |",
    ]
    for answer in answers[3:6]:
        report = answer["report"]
        edit = report["mode"]
        mark = " **(your pick)**" if edit == pick else ""
        assert paired[edit].receipt == report["fixed"]
        lines.append(
            f"| {EDITS[edit]}{mark} | {paired[edit].columns()} | {answer['status']} | {counts[edit]}/6 |"
        )
    lines.extend(
        [
            "",
            "The first edit fixes every receipt and breaks every sale. Only the last edit passes all six orders. "
            "The original failure returned when the client asked for the untouched suite.",
            "",
            "## Recorded on the installed virtax worker",
            "",
            "The checked recording contains 96 VM returns and nine full RAM comparisons. "
            "The cause, test order, three diffs and patch decisions match the live process run.",
            "",
            "This review starts no VM. For a live VM, run the separate `try` workflow on GitHub. "
            "[Intel and AMD runs, including the ones that stopped]"
            "(https://github.com/hicksonhaziel/Mulligan/blob/main/evidence/try/README.md).",
            "",
            "Open `shop.html` in the output directory (the `shop-review` artifact on GitHub) to step through the recording. "
            "The live answers, trials, three diffs and all 24 pytest orders are alongside it.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new output directory")
    parser.add_argument("--pick", choices=EDITS, help="highlight your prediction")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    process = out / "process"
    process.mkdir()
    subprocess.run([ROOT / "evidence/replay"], cwd=ROOT, check=True)
    receipt = [sys.executable, str(ROOT / "tools/receipt.py")]
    subprocess.run([*receipt, "--check"], check=True)
    with (out / "shop.html").open("x") as player:
        subprocess.run([*receipt, "--html"], check=True, stdout=player)
    with (process / "result.jsonl").open("x") as results:
        subprocess.run(
            [
                sys.executable,
                ROOT / "examples/agent/try_shop.py",
                "--local",
                "--json",
                "--record",
                process / "trials.jsonl",
            ],
            cwd=ROOT,
            check=True,
            stdout=results,
        )
    answers = compare(process)
    text = summary(answers, scores(process), check_orders(out, answers), args.pick)
    (out / "report.md").write_text(text)
    print(text)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to check the results")
    main()
