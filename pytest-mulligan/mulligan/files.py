"""An explicit watch list of small regular files below the prepared tree."""

import os
import stat
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from mulligan.value import ABSENT, Unavailable

if TYPE_CHECKING:
    from mulligan.observe import Snapshot

_LIMIT = 4096
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_PATH


@contextmanager
def _parent(root: str, name: str) -> Iterator[tuple[int, str]]:
    *parents, leaf = name.split("/")
    if any(part in ("", ".", "..") or "\0" in part for part in (*parents, leaf)):
        raise Unavailable("expected a project-relative path")
    fd = os.open(root, _DIRECTORY)
    try:
        for part in parents:
            next_fd = os.open(part, _DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd, leaf
    finally:
        os.close(fd)


def _read(parent: int, leaf: str) -> bytes | object:
    try:
        before = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return ABSENT
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise Unavailable("link or special file")
    if before.st_size > _LIMIT:
        raise Unavailable("file exceeds 4096 bytes")
    flags = os.O_NOFOLLOW | os.O_NOATIME | os.O_NONBLOCK | os.O_RDONLY
    with os.fdopen(os.open(leaf, flags, dir_fd=parent), "rb") as f:
        data = f.read(_LIMIT + 1)
        after = os.fstat(f.fileno())
    if (
        not os.path.samestat(before, after)
        or before.st_ctime_ns != after.st_ctime_ns
        or len(data) != before.st_size
    ):
        raise Unavailable("file changed while reading")
    return data


def watch(snap: "Snapshot", root: str, names: Sequence[str]) -> None:
    # No globbing and no directory walk. Never open a FIFO or follow a
    # symlink, including in an intermediate path component.
    if len(names) > 32 or len(set(names)) != len(names):
        raise Unavailable("watch at most 32 distinct files")
    seen: dict[str, Any] = {}
    for name in names:
        slot = ("file", "files", name)
        try:
            with _parent(root, name) as (parent, leaf):
                data = _read(parent, leaf)
            seen[name] = data
            if data is not ABSENT:
                snap.add(slot, data)
        except Unavailable as exc:
            snap.unavailable[slot] = str(exc)
        except OSError:
            snap.unavailable[slot] = (
                "cannot open this project path without following links"
            )

    def write(name: str, value: Any) -> None:
        if name not in seen:
            raise Unavailable("file was not selected")
        with _parent(root, name) as (parent, leaf):
            if _read(parent, leaf) != seen[name]:
                raise Unavailable("file changed before intervention")
            if value is ABSENT:
                os.unlink(leaf, dir_fd=parent)
                return
            if type(value) is not bytes or len(value) > _LIMIT:
                raise Unavailable("expected small file contents")
            flags = os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            if seen[name] is ABSENT:
                flags |= os.O_CREAT | os.O_EXCL
            with os.fdopen(os.open(leaf, flags, 0o600, dir_fd=parent), "wb") as f:
                f.write(value)
                f.truncate()

    snap.register("file", "files", write)
