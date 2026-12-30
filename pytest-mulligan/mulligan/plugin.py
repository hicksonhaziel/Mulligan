"""Prepare one pytest session for VM returns or a process-only control."""

import json
import os
import select
import shutil
import signal
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
from _pytest.compat import NOTSET
from _pytest.fixtures import SubRequest
from _pytest.runner import runtestprotocol
from _pytest.scope import Scope


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("mulligan")
    group.addoption(
        "--mulligan-fork",
        action="store_true",
        help="fork each item after session setup",
    )
    group.addoption(
        "--mulligan-listen", type=Path, help="wait for one trial in a disposable guest"
    )
    group.addoption(
        "--mulligan-tree", type=Path, help="copy this working directory for each item"
    )


def _prepare(session: pytest.Session) -> None:
    # Keep the session on the setup stack. Its finalizers belong to
    # pytest_sessionfinish in the parent, never a normal child teardown.
    session._setupstate.setup(session)  # type: ignore[arg-type]
    seen = set()
    for item in session.items:
        if not isinstance(item, pytest.Function):
            raise pytest.UsageError("fork mode requires Python test functions")
        for name in item.fixturenames:
            definitions = item._fixtureinfo.name2fixturedefs.get(name)
            if not definitions or definitions[-1].scope != "session":
                continue
            fixture = definitions[-1]
            if fixture.params is not None or name in getattr(
                getattr(item, "callspec", None), "params", {}
            ):
                raise pytest.UsageError(
                    "one mark cannot hold a parametrized session fixture"
                )
            if fixture not in seen:
                # The session is active, the test function is not. A
                # dynamic lookup on the item would be a request outside
                # its lifetime. Execute the declared session fixture in
                # its own scope so pytest owns caching and finalization.
                request = SubRequest(
                    item._request, Scope.Session, NOTSET, 0, fixture, _ispytest=True
                )
                fixture.execute(request=request)
                seen.add(fixture)


def _workspace(tree: Path | None, root: Path, index: int) -> Path | None:
    if tree is None:
        return None
    target = root / str(index)
    shutil.copytree(tree, target, symlinks=True)
    return target


def _fork(item: pytest.Item, index: int, cwd: Path | None) -> Any:
    with tempfile.TemporaryFile("w+b") as reply:
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            try:
                if cwd:
                    os.chdir(cwd)
                parent: Any = item.session
                reports = runtestprotocol(item, log=False, nextitem=parent)
                encoded = [
                    item.ihook.pytest_report_to_serializable(
                        config=item.config, report=r
                    )
                    for r in reports
                ]
                reply.write(json.dumps([index, encoded]).encode())
                reply.flush()
            except BaseException:
                os._exit(2)
            os._exit(0)
        try:
            fd = os.pidfd_open(pid)
            try:
                if not select.select([fd], [], [], 60)[0]:
                    raise pytest.UsageError(f"fork timed out for {item.nodeid}")
            finally:
                os.close(fd)
        except BaseException:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            raise
        _, status = os.waitpid(pid, 0)
        if status:
            raise pytest.UsageError(
                f"fork failed for {item.nodeid}, status {os.waitstatus_to_exitcode(status)}"
            )
        reply.seek(0)
        return json.load(reply)


def _publish(item: pytest.Item, index: int, packet: Any) -> None:
    number, encoded = packet
    hook = item.ihook
    reports = [
        hook.pytest_report_from_serializable(config=item.config, data=r)
        for r in encoded
    ]
    if (
        number != index
        or any(r.nodeid != item.nodeid for r in reports)
        or [r.when for r in reports]
        not in (["setup", "call", "teardown"], ["setup", "teardown"])
    ):
        raise pytest.UsageError(f"misdirected report for item {index} ({item.nodeid})")
    hook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    for report in reports:
        hook.pytest_runtest_logreport(report=report)
    hook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)


@pytest.hookimpl(tryfirst=True)
def pytest_runtestloop(session: pytest.Session) -> bool | None:
    options = session.config.option
    if options.collectonly or not (options.mulligan_fork or options.mulligan_listen):
        return None
    if session.testsfailed and not options.continue_on_collection_errors:
        raise session.Interrupted("collection failed before the mark")
    if options.mulligan_listen:
        from .session import listen

        if options.mulligan_fork or options.mulligan_tree:
            raise pytest.UsageError("select only one isolation method")
        if sys.gettrace() or getattr(options, "cov_source", None):
            raise pytest.UsageError("VM mode cannot combine coverage or tracing")
        _prepare(session)
        return listen(session, options.mulligan_listen)
    if sys.platform != "linux" or not hasattr(os, "pidfd_open"):
        raise pytest.UsageError("fork mode needs Linux with pidfds")
    if sys.gettrace() or getattr(options, "cov_source", None):
        raise pytest.UsageError("fork mode cannot combine coverage or tracing")
    _prepare(session)
    tree = options.mulligan_tree
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        if tree and root.is_relative_to(tree.resolve()):
            raise pytest.UsageError(
                "temporary directory must be outside the copied tree"
            )
        for index, item in enumerate(session.items, 1):
            cwd = _workspace(tree, root, index)
            _publish(item, index, _fork(item, index, cwd))
            if session.shouldfail:
                raise session.Failed(session.shouldfail)
            if session.shouldstop:
                raise session.Interrupted(session.shouldstop)
    return True
