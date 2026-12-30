"""Assemble a trusted test tree and the pure Python parts of this installation."""

import tarfile
from importlib.metadata import distribution
from pathlib import Path

# On boot the pytest process holds the session. The agent stops at the mark
# until the host has read the collection. After unmark, tear down once.
START = """#!/bin/sh
set -eu
export PYTHONPATH=/opt/mulligan/site PYTHONDONTWRITEBYTECODE=1
export MULLIGAN_SESSION=/tmp/session.sock
cd /opt/mulligan/tests
python3 -m pytest -q -p no:cacheprovider -p mulligan.plugin \\
    --mulligan-listen "$MULLIGAN_SESSION" >/tmp/pytest.log 2>&1 &
pid=$!
until test -s /tmp/session.ready; do
    if ! kill -0 "$pid" 2>/dev/null; then
        echo failed >/tmp/collection-failed
        exec sleep 3600
    fi
    sleep 0.1
done
sync
/mulligan-agent serve
/mulligan-agent request "$MULLIGAN_SESSION" stop
if wait "$pid"; then
    echo done >/tmp/session.done
else
    echo failed >/tmp/session.done
fi
exec sleep 3600
"""

# An image already supplies the interpreter and any project dependencies.
# Ship the exact copy of pytest the caller is using. No pip or registry
# access inside the guest, and no installation of the project on the worker.
_PACKAGES = {
    "pytest": ("_pytest", "pytest", "py.py"),
    "pygments": ("pygments",),
    "iniconfig": ("iniconfig",),
    "packaging": ("packaging",),
    "pluggy": ("pluggy",),
}

_IGNORE = frozenset(
    {
        ".git",
        ".ssh",
        ".aws",
        ".netrc",
        ".gnupg",
        ".kube",
        ".config",
        ".hg",
        ".svn",
        ".local",
        ".virtax-state",
        ".env",
        ".venv",
        ".tox",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "__pycache__",
        "node_modules",
        "target",
    }
)


def _include(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    name = Path(info.name).name
    if (
        name in _IGNORE
        or name.startswith(".env.")
        or name.endswith((".pyc", ".key", ".pem"))
    ):
        return None
    if not info.isdir() and not info.isfile():
        raise ValueError(f"copy only regular files and directories: {info.name!r}")
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode &= 0o755
    return info


def pack(directory: Path, destination: Path) -> None:
    """Pack files without importing any project code or following links."""
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("expected a directory of trusted tests")
    if destination.resolve().is_relative_to(directory.resolve()):
        raise ValueError("the temporary archive must be outside the test directory")
    with tarfile.open(destination, "x:gz", dereference=False) as archive:
        archive.add(directory, "tests", filter=_include)
        archive.add(Path(__file__).parent, "site/mulligan", filter=_include)
        for package, names in _PACKAGES.items():
            dist = distribution(package)
            for name in names:
                archive.add(
                    str(dist.locate_file(name)), f"site/{name}", filter=_include
                )
