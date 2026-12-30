"""Run one proposed test body in the prepared interpreter, in a single trial."""

import ast
from collections.abc import Sequence
from pathlib import Path
from types import CodeType, FunctionType
from typing import Any

import pytest
from _pytest.assertion.rewrite import rewrite_asserts

from mulligan.edit import plan
from mulligan.probe import Probe
from mulligan.session import run
from mulligan.value import Unavailable, digest


def _code(source: bytes, function: FunctionType, config: pytest.Config) -> CodeType:
    # Compile, but never execute, the module. In particular there is no
    # second import, setup or collection, and no statement from the caller.
    name = function.__code__.co_filename
    try:
        tree = ast.parse(source, filename=name)
        if "@pytest_ar" in function.__globals__:
            rewrite_asserts(tree, source, name, config)
        module = compile(tree, name, "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise Unavailable("could not compile the test function") from exc
    matches = [
        body
        for body in module.co_consts
        if type(body) is CodeType and body.co_name == function.__name__
    ]
    if len(matches) != 1 or matches[0].co_freevars or matches[0].co_argcount:
        raise Unavailable("expected one standalone test function")
    return matches[0]


def trial(
    session: pytest.Session, indices: Sequence[int], spec: dict[str, Any]
) -> bytes:
    review = spec["review"]
    number = review["subject"]
    names = [item.nodeid for item in session.items]
    if (
        type(number) is not int
        or not 1 <= number <= len(names)
        or number not in indices
        or review["collection"] != digest(names)
        or type(review["apply"]) is not bool
        or spec["at"] != -1
        or spec["edit"]
        or spec["files"]
    ):
        raise Unavailable("invalid source trial")
    item = session.items[number - 1]
    if type(item) is not pytest.Function or type(item.obj) is not FunctionType:
        raise Unavailable("expected a plain pytest function")
    function = item.obj
    original = function.__code__
    apply = review["apply"]
    root = Path.cwd()
    edit = plan(
        root, names[number - 1], review["target"], review["mode"], review["value"]
    )
    if (
        edit.fingerprint(False) != review["original"]
        or edit.fingerprint(apply) != review["expected"]
        or Path(original.co_filename) != root / edit.path
        or original != _code(edit.original, function, session.config)
    ):
        raise Unavailable("the prepared test does not match the proposed edit")
    body = _code(edit.changed, function, session.config) if apply else original
    try:
        if apply:
            function.__code__ = body
        answer = run(session, indices, probe=Probe(spec))
        if item.obj is not function or function.__code__ is not body:
            raise Unavailable("test changed during the trial")
        return answer
    finally:
        if function.__code__ is not original:
            function.__code__ = original
