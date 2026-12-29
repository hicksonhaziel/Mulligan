"""Build the guest payload from a local CPython 3.13 venv and system libraries."""

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
ignore = shutil.ignore_patterns(
    "__pycache__", "pip", "_tkinter*.so", "*.pyc", "*.pth", "direct_url.json", "RECORD"
)


def copy(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, dest, ignore=ignore, dirs_exist_ok=True)
    else:
        shutil.copyfile(source, dest)
        shutil.copymode(source, dest)


def libraries(tree, programs):
    for program in programs:
        for line in subprocess.check_output(["ldd", program], text=True).splitlines():
            if "not found" in line:
                raise ValueError(line)
            for token in line.split():
                if token.startswith("/") and token.startswith(("/lib", "/usr/lib")):
                    dest = tree / "lib64" / Path(token).name
                    if not dest.exists():
                        copy(Path(token), dest)


def bundle(tree):
    assert sys.version_info[:2] == (3, 13)
    base = Path(sys.base_prefix)
    opt = tree / "opt"
    for rel in ["bin/python3.13", "lib/python3.13"]:
        copy(base / rel, opt / "python" / rel)
    site = Path(sys.prefix) / "lib/python3.13/site-packages"
    for name in [
        "_pytest",
        "pytest",
        "pluggy",
        "pygments",
        "iniconfig",
        "packaging",
        "py.py",
    ]:
        copy(site / name, opt / "site" / name)
    copy(Path("pytest-mulligan/mulligan"), opt / "mulligan/mulligan")
    for name in ["cases.py", "boot.sh"]:
        copy(here / name, opt / "work" / name)
    copy(
        Path("target/x86_64-unknown-linux-musl/release/mulligan-agent"),
        tree / "mulligan-agent",
    )
    libraries(tree, [opt / "python/bin/python3.13", *opt.rglob("*.so")])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        bundle(tree)
        dest = Path(sys.argv[1]).resolve()
        subprocess.run(
            [
                "tar",
                "--sort=name",
                "--mtime=@0",
                "--owner=0",
                "--group=0",
                "-czf",
                dest,
                "-C",
                tree,
                "opt",
                "lib64",
                "mulligan-agent",
            ],
            check=True,
        )
        print(
            dest.name,
            dest.stat().st_size,
            hashlib.sha256(dest.read_bytes()).hexdigest(),
        )
