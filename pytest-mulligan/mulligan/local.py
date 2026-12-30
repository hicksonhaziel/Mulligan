"""A process control for the same trial protocol. Only for trusted tests."""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from multiprocessing import Pipe
from multiprocessing.connection import Connection
from pathlib import Path

import pytest

from mulligan import postgres
from mulligan.engine import LIMIT, Reply
from mulligan.errors import MachineLost
from mulligan.pack import _IGNORE
from mulligan.plugin import _prepare
from mulligan.session import answer
from mulligan.suite import Suite


def _child(session: pytest.Session, directory: Path, order: bytes) -> bytes:
    # A file avoids deadlock on a reply longer than a pipe's buffer.
    with tempfile.TemporaryFile() as output:
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            try:
                os.chdir(directory)
                data = answer(session, order)
                output.write(len(data).to_bytes(8) + data[-LIMIT:])
                output.flush()
            except BaseException:
                os._exit(2)
            os._exit(0)
        _, status = os.waitpid(pid, 0)
        if status:
            raise pytest.UsageError("process trial failed")
        output.seek(0)
        return output.read()


class _Server:
    def __init__(self, channel: Connection):
        self.channel = channel
        self.live = Path.cwd()

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtestloop(self, session: pytest.Session) -> bool:
        if session.testsfailed or not session.items or sys.gettrace():
            raise pytest.UsageError("need a complete collection without tracing")
        _prepare(session)
        if postgres.active():
            raise pytest.UsageError("registered PostgreSQL checks need a disposable VM")
        if len(os.listdir("/proc/self/task")) != 1:
            raise pytest.UsageError("only fork a single-threaded session")
        names = [item.nodeid for item in session.items]
        live = self.live
        if live != Path.cwd():
            raise pytest.UsageError("session setup changed the working directory")
        saved = live.with_name("saved")
        # The parent keeps the original working directory by inode.
        # Each child sees the collected paths, backed by a fresh copy.
        live.rename(saved)
        try:
            self.channel.send_bytes(json.dumps(names).encode())
            while order := self.channel.recv_bytes(65536):
                shutil.copytree(saved, live, symlinks=True)
                try:
                    result = _child(session, live, order)
                finally:
                    shutil.rmtree(live)
                self.channel.send_bytes(result)
        finally:
            saved.rename(live)
        return True


class _Process:
    def __init__(self, channel: Connection, timeout: int):
        self.channel = channel
        self.timeout = timeout

    def read(self, limit: int) -> bytes:
        if not self.channel.poll(self.timeout):
            raise MachineLost("local pytest process timed out")
        try:
            return self.channel.recv_bytes(limit)
        except (EOFError, OSError) as exc:
            raise MachineLost("local pytest process gave no complete result") from exc

    def request(self, text: str) -> Reply:
        start = time.monotonic_ns()
        self.channel.send_bytes(text.encode())
        raw = self.read(LIMIT + 8)
        size = int.from_bytes(raw[:8])
        if not size or len(raw) != min(size, LIMIT) + 8:
            raise MachineLost("short process result")
        elapsed = (time.monotonic_ns() - start) // 1000
        return Reply("pass", max(0, size - LIMIT), raw[8:], elapsed)


@contextmanager
def local(
    directory: Path, timeout: int = 60
) -> Iterator[tuple[Suite, tuple[str, ...]]]:
    """Collect once in a copy. Fork for each order. External state is shared."""
    if not directory.is_dir() or not 1 <= timeout <= 3600:
        raise ValueError("expected a test directory and timeout of 1 to 3600 seconds")
    parent, child = Pipe(duplex=True)
    with parent, child, tempfile.TemporaryDirectory() as name:
        root = Path(name)
        if root.is_relative_to(directory.resolve()):
            raise ValueError("the temporary directory must be outside the test tree")
        live = root / "tests"
        shutil.copytree(
            directory, live, symlinks=True, ignore=shutil.ignore_patterns(*_IGNORE)
        )
        command = [sys.executable, "-m", "mulligan.local", str(child.fileno())]
        env = dict(
            os.environ,
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTEST_ADDOPTS="",
            PYTHONPATH=str(Path(__file__).resolve().parents[1]),
            PYTHONDONTWRITEBYTECODE="1",
        )
        # Pytest removes its current-test marker at item teardown. An
        # inherited marker would look like a change by the first test.
        env.pop("PYTEST_CURRENT_TEST", None)
        with subprocess.Popen(
            command,
            cwd=live,
            env=env,
            pass_fds=(child.fileno(),),
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as proc:
            child.close()
            try:
                engine = _Process(parent, timeout)
                names = json.loads(engine.read(8 << 20))
                yield Suite(engine, names), tuple(names)
                parent.send_bytes(b"")
                if proc.wait(timeout=timeout):
                    raise MachineLost("local pytest teardown failed")
            except subprocess.TimeoutExpired as exc:
                raise MachineLost("local pytest teardown timed out") from exc
            finally:
                if proc.poll() is None:
                    with suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGKILL)


if __name__ == "__main__":
    with Connection(int(sys.argv[1])) as channel:
        args = [
            "-q",
            "-p",
            "no:cacheprovider",
            "--basetemp",
            str(Path.cwd().parent / "pytest-temp"),
        ]
        sys.exit(pytest.main(args, plugins=[_Server(channel)]))
