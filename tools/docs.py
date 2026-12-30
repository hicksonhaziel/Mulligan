"""Check the pages of this repository: links, anchors and headline numbers.

A relative link must lead to a tracked file, and its anchor to a heading.
Links to other sites are not fetched. The numbers on the front page are
computed again from the raw logs, so an old one cannot stay there.
"""

import re
import statistics
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(([^()\s]+(?:\([^()]*\))?)\)|(?:href|src|srcset)=\"([^\"]+)\"")
FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)


def anchors(text: str) -> set[str]:
    """The names GitHub gives to the headings of a page."""
    found: set[str] = set()
    for heading in re.findall(r"^#{1,6} +(.+?) *#*$", FENCE.sub("", text), re.M):
        plain = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading).lower()
        name = re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")
        n, unique = 0, name
        while unique in found:
            n += 1
            unique = f"{name}-{n}"
        found.add(unique)
    return found


def links(tracked: set[Path]) -> list[str]:
    folders = {parent for path in tracked for parent in path.parents}
    bad = []
    for page in sorted(p for p in tracked if p.suffix == ".md"):
        text = page.read_text()
        for match in LINK.finditer(FENCE.sub("", text)):
            link = match[1] or match[2]
            if re.match(r"[a-z]+:", link):
                continue
            path, _, anchor = unquote(link).partition("#")
            target = (page.parent / path).resolve() if path else page
            where = f"{page.relative_to(ROOT)}: {link}"
            if target not in tracked and target not in folders:
                bad.append(f"{where}: no such file in Git")
            elif anchor and target.suffix == ".md":
                if anchor not in anchors(target.read_text()):
                    bad.append(f"{where}: no such heading")
            elif re.fullmatch(r"L\d+(-L\d+)?", anchor):
                last = int(anchor.rpartition("L")[2])
                if last > len(target.read_bytes().splitlines()):
                    bad.append(f"{where}: the file is shorter")
    return bad


def microseconds(log: str, field: str) -> list[int]:
    text = (ROOT / "evidence" / log).read_text()
    return [int(n) for n in re.findall(rf"\b{field}\W+(\d+)", text)]


def numbers() -> list[str]:
    """Each row of the front page table, as the logs give it."""

    def row(values: list[int]) -> str:
        # Nearest rank, as in the evidence pages.
        middle = statistics.median_low(values)
        return f"{middle / 1000:.0f} ms | {max(values) / 1000:.0f} ms | {len(values)} |"

    jobs = microseconds("phase-6/logs/installed/commands.log", "elapsed_us")
    want = [
        row(microseconds("phase-6/logs/final/replacement.log", "checked_us")),
        row(microseconds("phase-6/logs/final/rewind.log", "checked_us")),
        row(jobs[5:]),
    ]
    page = (ROOT / "README.md").read_text()
    return [f"README.md: the logs say {text!r}" for text in want if text not in page]


def main() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    tracked = {ROOT / name for name in listed.stdout.split("\0") if name}
    bad = links(tracked) + numbers()
    print(
        "\n".join(bad)
        or f"{sum(p.suffix == '.md' for p in tracked)} pages, no bad link"
    )
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
