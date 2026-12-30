"""Own exactly one disk and machine on a local, disposable virtax worker."""

import json
import re
import secrets
import signal
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from os import fstat, path
from pathlib import Path
from typing import Any

from mulligan.client import Machine, check_period
from mulligan.errors import MachineLost
from mulligan.pack import START, pack
from mulligan.suite import COMMAND, Suite

# This command runs twice in the guest. Only the second boot has a launcher.
_BOOT = "[ -x /opt/mulligan/start ] || exec sleep 3600; exec /opt/mulligan/start"
_READY = """until test -s /tmp/session.ready; do
    test ! -f /tmp/collection-failed || exit 1
    sleep 0.1
done
cat /tmp/session.ready"""
_DONE = """until test -s /tmp/session.done; do sleep 0.1; done
test "$(cat /tmp/session.done)" = done"""


@contextmanager
def _finish_order() -> Iterator[None]:
    # Ctrl-C must not land between a successful create and recording its ID,
    # or part way through retiring the resources already recorded.
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


class Worker:
    def __init__(
        self,
        *,
        vx: str = "vx",
        host: str = "mulligan-host",
        settings: Path = Path("/run/virtax/rewind"),
    ) -> None:
        self.vx, self.host, self.settings = vx, host, settings

    def _run(self, *args: str, timeout: int = 120) -> bytes:
        try:
            result = subprocess.run(
                [self.vx, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                start_new_session=True,
                check=True,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            action = " ".join(args[1:3] if args[0] == "--json" else args[:2])
            error = (
                "timed out"
                if isinstance(exc, subprocess.TimeoutExpired)
                else f"exit {exc.returncode}"
            )
            raise MachineLost(f"vx {action} failed ({error})") from exc
        return result.stdout

    def _json(self, *args: str) -> dict[str, Any]:
        try:
            data = json.loads(self._run("--json", *args))
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
        raise MachineLost("invalid JSON answer from vx")

    @staticmethod
    def _check(kind: str, record: Any, name: str, disk: str | None) -> str:
        prefix = "mch_" if kind == "machine" else "dsk_"
        if isinstance(record, dict):
            ident = record.get("id")
            if (
                isinstance(ident, str)
                and re.fullmatch(prefix + r"[a-zA-Z0-9_-]+", ident)
                and record.get("name") == name
                and record.get("labels") == {"mulligan": name}
            ):
                if disk is None:
                    return ident
                shape = record.get("shape")
                if isinstance(shape, dict) and shape.get("devices") == [
                    {"kind": "block", "name": "boot", "disk": disk}
                ]:
                    return ident
        raise MachineLost(f"cannot confirm ownership of {kind} {name}")

    @contextmanager
    def _own(self, kind: str, *args: str, disk: str | None = None) -> Iterator[str]:
        name = "mulligan-" + secrets.token_hex(10)
        label = ("--name", name, "--label", f"mulligan={name}")
        ident = None
        try:
            with _finish_order():
                create = [*args, *label]
                if kind == "machine":
                    create.extend(["--", "sh", "-c", _BOOT])
                made = self._json(kind, *create)
                ident = self._check(kind, made, name, disk)
            yield ident
        finally:
            with _finish_order():
                # A lost create reply is ambiguous. Look up the exact label
                # and name together. Never delete by name, or guess an ID.
                try:
                    if ident is None:
                        records = self._json(kind, "list", *label).get(kind + "s")
                        if not isinstance(records, list) or len(records) > 1:
                            raise MachineLost(f"ambiguous {kind} search")
                        if records:
                            ident = self._check(kind, records[0], name, disk)
                    if ident is not None:
                        self._retire(kind, name, ident, disk)
                except (OSError, MachineLost) as exc:
                    raise MachineLost(f"{exc}. Check {kind} {name} by hand") from exc

    def _retire(self, kind: str, name: str, ident: str, disk: str | None) -> None:
        current = self._json(kind, "get", ident)
        if self._check(kind, current, name, disk) != ident:
            raise MachineLost(f"refusing to remove a different {kind}")
        if kind == "machine" and (
            current.get("phase") != "stopped" or current.get("wanted") != "stopped"
        ):
            self._run("machine", "stop", ident, "--force", "--wait")
        # Remove the disk separately. A machine ID never grants permission
        # to remove any other device attached to it.
        if self._json(kind, "remove", ident).get("removed") != ident:
            raise MachineLost(f"vx did not confirm removal of {kind} {name}")

    def _upload(self, machine: str, local: Path, path: str, mode: str) -> None:
        self._run(
            "machine",
            "fs",
            "write",
            machine,
            path,
            "--mode",
            mode,
            "--input",
            str(local),
        )

    def _prepare(self, ident: str, agent: Path, folder: Path) -> None:
        self._run("machine", "wait", ident, "running")
        self._upload(ident, agent, "/mulligan-agent", "755")
        self._upload(ident, folder / "tests.tar.gz", "/tmp/tests.tar.gz", "600")
        self._run("machine", "exec", ident, "--", "mkdir", "-p", "/opt/mulligan")
        self._run(
            "machine",
            "exec",
            ident,
            "--",
            "tar",
            "xzf",
            "/tmp/tests.tar.gz",
            "--no-same-owner",
            "-C",
            "/opt/mulligan",
        )
        self._upload(ident, folder / "start", "/opt/mulligan/start", "755")
        self._run("machine", "exec", ident, "--", "sync")
        self._run("machine", "stop", ident, "--wait")

    @contextmanager
    def session(
        self,
        image: str,
        directory: Path,
        agent: Path,
        timeout: int = 1200,
        *,
        verify_every: int | None = None,
    ) -> Iterator[tuple[Suite, tuple[str, ...]]]:
        """Yield one prepared suite. Retire the machine on every exit."""
        check_period(verify_every)
        if not image or image.startswith("-") or any(c.isspace() for c in image):
            raise ValueError("expected an image name")
        if not agent.is_file() or not self.settings.is_dir():
            raise ValueError("install the worker and specify the built mulligan-agent")
        if not 1 <= timeout <= 3600:
            raise ValueError("expected a job timeout of 1 to 3600 seconds")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pack(directory, folder / "tests.tar.gz")
            (folder / "start").write_text(START)
            with self._own("disk", "from-image", image) as disk:
                self._run("disk", "wait", disk, timeout=600)
                with self._own(
                    "machine",
                    "create",
                    disk,
                    "--cpus",
                    "1",
                    "--memory",
                    "1G",
                    disk=disk,
                ) as ident:
                    self._prepare(ident, agent, folder)
                    with self._marked(ident, timeout, verify_every) as session:
                        yield session

    @contextmanager
    def _marked(
        self, ident: str, timeout: int, verify_every: int | None
    ) -> Iterator[tuple[Suite, tuple[str, ...]]]:
        setting = self.settings / ident
        owned = None
        try:
            with _finish_order():
                # Keep the descriptor open so the inode cannot be reused.
                owned = setting.open("x")
                owned.write("commands\n")
                owned.flush()
            self._run("machine", "start", ident, "--wait")
            raw = self._run("machine", "exec", ident, "--", "sh", "-c", _READY)
            names = json.loads(raw)
            if (
                not isinstance(names, list)
                or not names
                or not all(isinstance(n, str) and n for n in names)
            ):
                raise MachineLost("expected a nonempty collection of pytest node IDs")
            machine = Machine(ident, rewind_dir=self.settings, host=self.host)
            with machine.run(
                COMMAND, timeout=timeout, verify_every=verify_every
            ) as jobs:
                yield Suite(jobs, names), tuple(names)
            self._run("machine", "exec", ident, "--", "sh", "-c", _DONE)
        finally:
            if owned is not None:
                with _finish_order(), owned:
                    # The monitor reads the file on start. Disarm future
                    # boots before _retire checks ownership and stops it.
                    if not path.samestat(fstat(owned.fileno()), setting.lstat()):
                        raise MachineLost(
                            "refusing to remove a replaced machine setting"
                        )
                    setting.unlink()
