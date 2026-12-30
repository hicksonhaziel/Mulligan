"""A small source edit for one proved dictionary write, with no free-form code."""

import ast
import difflib
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from mulligan import files
from mulligan.value import Unavailable

_NODE = re.compile(r"(test_[a-zA-Z0-9_]+)\.py::(test_[a-zA-Z0-9_]+)")
_TARGET = re.compile(r'([a-zA-Z][a-zA-Z0-9_]*)\["([a-zA-Z0-9_-]{1,64})"\]')
_WRITE = re.compile(
    r"""    ([a-zA-Z][a-zA-Z0-9_]*)\[(['"])([a-zA-Z0-9_-]+)\2\] (\+=|-=|=) (-?[0-9]{1,9})"""
)


@dataclass(frozen=True)
class Edit:
    path: str
    original: bytes
    changed: bytes

    def fingerprint(self, edited: bool) -> str:
        return hashlib.sha256(self.changed if edited else self.original).hexdigest()

    def diff(self) -> str:
        return "".join(
            difflib.unified_diff(
                self.original.decode().splitlines(keepends=True),
                self.changed.decode().splitlines(keepends=True),
                "a/" + self.path,
                "b/" + self.path,
                n=3,
            )
        )


def read(root: Path, name: str) -> bytes:
    try:
        with files._parent(str(root), name) as (parent, leaf):
            value = files._read(parent, leaf)
    except OSError as exc:
        raise Unavailable("cannot read the declared test file") from exc
    if type(value) is not bytes:
        raise Unavailable("missing test file")
    return value


def _function(lines: list[str], name: str) -> ast.FunctionDef:
    try:
        module = ast.parse("\n".join(lines))
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise Unavailable("cannot parse the test file") from exc
    matches = [
        n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == name
    ]
    if len(matches) != 1:
        raise Unavailable("expected one plain test function")
    fn = matches[0]
    if (
        fn.decorator_list
        or lines[fn.lineno - 1] != f"def {name}():"
        or any(
            node.col_offset != 4
            or node.lineno != node.end_lineno
            or type(node) not in (ast.Assert, ast.AugAssign, ast.Assign)
            for node in fn.body
        )
        or any(
            isinstance(node, ast.Name) and node.id == "previous_value"
            for node in ast.walk(fn)
        )
    ):
        raise Unavailable(
            "expected a parameterless test with simple writes and assertions"
        )
    return fn


def plan(root: Path, subject: str, target: str, mode: str, value: int | None) -> Edit:
    node = _NODE.fullmatch(subject)
    if not node or not target.startswith(node[1] + "."):
        raise Unavailable("expected a dictionary in the test module")
    location = _TARGET.fullmatch(target[len(node[1]) + 1 :])
    if not location:
        raise Unavailable("expected a single dictionary key")
    if mode == "restore":
        if value is not None:
            raise Unavailable("restore keeps the original calculation")
    elif (
        mode not in ("replace", "append")
        or type(value) is not int
        or abs(value) > 999999999
    ):
        raise Unavailable("expected replace or append with a small integer")
    path = node[1] + ".py"
    raw = read(root, path)
    if not raw.endswith(b"\n") or b"\r" in raw:
        raise Unavailable("expected LF-terminated Python source")
    try:
        lines = raw.decode("utf-8").split("\n")
    except UnicodeError as exc:
        raise Unavailable("expected UTF-8 Python source") from exc
    fn = _function(lines, node[2])
    writes = []
    for statement in fn.body:
        if isinstance(statement, ast.Assert):
            continue
        row = statement.lineno - 1
        match = _WRITE.fullmatch(lines[row])
        if match and (match[1], match[3]) == location.groups():
            writes.append(row)
    if len(writes) != 1:
        raise Unavailable("expected one single-line integer write to this key")
    row = writes[0]
    mapping, key = location.groups()
    literal = json.dumps(key)
    cell = f"{mapping}[{literal}]"
    if mode == "restore":
        start = fn.body[0].lineno - 1
        stop = fn.body[-1].lineno
        lines[start:stop] = [
            f"    previous_value = {cell}",
            "    try:",
            *["    " + line if line else "" for line in lines[start:stop]],
            "    finally:",
            f"        {cell} = previous_value",
        ]
    elif mode == "replace":
        lines[row] = f"    {cell} = {value}"
    else:
        lines.insert(fn.body[-1].lineno, f"    {cell} = {value}")
    changed = "\n".join(lines).encode()
    if changed == raw or len(changed) > 4096:
        raise Unavailable("empty or oversized edit")
    return Edit(path, raw, changed)
