"""Check the pages of this repository: links, anchors and headline numbers.

Relative links and GitHub links to main must lead to tracked files.
Check headings, landing page anchors, responsive images and CSS assets.
Links to other sites are not fetched. The timing table on the front page
is checked against the raw logs, including run counts.
"""

import re
import statistics
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "demo/page/index.html"
REPO = "https://github.com/hicksonhaziel/Mulligan"
LINK = re.compile(
    r"\]\(([^()\s]+(?:\([^()]*\))?)\)|(?:href|src|data-print)=\"([^\"]+)\""
)
CANDIDATES = re.compile(r'\b(?:image)?srcset="([^"]+)"')
CSS_ASSET = re.compile(r"""url\(["']?([^\s)"']+)["']?\)""")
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


def destination(page: Path, path: str) -> Path | None:
    """Resolve links to this checkout without fetching an external site."""
    if path.rstrip("/") == "https://mulligan.boxd.sh":
        return SITE
    if path.rstrip("/") == REPO:
        return ROOT / "README.md"
    for prefix in (REPO + "/blob/main/", REPO + "/tree/main/"):
        if path.startswith(prefix):
            return (ROOT / path.removeprefix(prefix)).resolve()
    if re.match(r"[a-z]+:", path):
        return None
    if page == SITE:
        # Both endpoints are also copied into static builds by demo/static.sh.
        if path == "files.json":
            path = "recorded/files.json"
        elif path == "changes.json":
            return ROOT / "demo/shop/changes.json"
    return (page.parent / path).resolve() if path else page


def urls(page: Path) -> Iterator[str]:
    if page.suffix == ".css":
        yield from CSS_ASSET.findall(page.read_text())
        return
    text = FENCE.sub("", page.read_text())
    for match in LINK.finditer(text):
        yield match[1] or match[2]
    # All our responsive candidates are files followed by a width.
    for sources in CANDIDATES.findall(text):
        for item in sources.split(","):
            if item.strip():
                yield item.split()[0]


def links(tracked: set[Path]) -> list[str]:
    folders = {parent for path in tracked for parent in path.parents}
    bad = []
    pages = {p for p in tracked if p.suffix == ".md"}
    styles = {p for p in tracked if p.suffix == ".css" and p.parent == SITE.parent}
    for page in sorted(pages | styles | {SITE}):
        for link in urls(page):
            path, _, anchor = unquote(link).partition("#")
            target = destination(page, path)
            if target is None:
                continue
            where = f"{page.relative_to(ROOT)}: {link}"
            if target not in tracked and target not in folders:
                bad.append(f"{where}: no such file in Git")
            elif anchor and target.suffix == ".md":
                if anchor not in anchors(target.read_text()):
                    bad.append(f"{where}: no such heading")
            elif anchor and target.suffix in {".html", ".svg"}:
                if not re.search(
                    rf"""\sid=["']{re.escape(anchor)}["']""", target.read_text()
                ):
                    bad.append(f"{where}: no such id")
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
        return f"{len(values)} runs | {middle / 1000:.0f} | {max(values) / 1000:.0f} |"

    jobs = microseconds("phase-6/logs/installed/commands.log", "elapsed_us")
    want = [
        row(microseconds("phase-6/logs/final/replacement.log", "checked_us")),
        row(microseconds("phase-6/logs/final/rewind.log", "checked_us")),
        row(microseconds("phase-6/logs/final/rewind.log", "returned_us")),
        row(jobs[5:]),
    ]
    page = (ROOT / "README.md").read_text()
    # Match whole cells in order. A substring would accept 17 ms in place of 7 ms.
    heading = "| Task | Median (ms) | Max (ms) |"
    actual = re.findall(r"^\| [^|\n]+ · (\d+ runs \| \d+ \| \d+ \|)$", page, re.M)
    if heading in page and actual == want:
        return []
    return ["README.md: expected timings in ms\n" + "\n".join([heading, *want])]


def main() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    tracked = {ROOT / name for name in listed.stdout.split("\0") if name}
    bad = links(tracked) + numbers()
    count = sum(p.suffix == ".md" for p in tracked)
    print("\n".join(bad) or f"{count} Markdown pages and the demo, no bad link")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
