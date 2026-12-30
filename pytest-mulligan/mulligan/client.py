"""Mark, rewind and run on one prepared machine, from its own worker.

This starts the two local tools and needs the same rights as they do.
docs/notebook.md describes how to select a machine for either mode.
"""

import re
from collections import deque
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired
from threading import Thread
from typing import NoReturn

from mulligan.engine import Engine
from mulligan.errors import MachineLost


class Mark:
    """A live mark. After an error the machine must be thrown away."""

    def __init__(self, proc: Popen[str], timeout: float) -> None:
        assert proc.stdin and proc.stdout and proc.stderr
        self._proc = proc
        self._in, self._out, self._err = proc.stdin, proc.stdout, proc.stderr
        self._timeout = timeout
        self._lines: deque[str] = deque(maxlen=1)
        self._broken = False

    def _reply(self) -> str | None:
        def read() -> None:
            self._lines.append(self._out.readline())

        # A pipe has no read deadline. A tool that hangs is killed below.
        reader = Thread(target=read, daemon=True)
        reader.start()
        reader.join(self._timeout)
        return self._lines.popleft() if self._lines else None

    def _fail(self, reason: str) -> NoReturn:
        self._broken = True
        self._proc.kill()
        self._proc.wait()
        said = self._err.read().strip()
        raise MachineLost(f"{reason}: {said}" if said else reason)

    def _order(self, verb: str) -> int:
        if self._broken:
            raise MachineLost("the mark is lost, throw the machine away")
        if verb != "ready":
            try:
                self._in.write(verb + "\n")
                self._in.flush()
            except BrokenPipeError:
                self._fail(f"{verb} was not sent")
        line = self._reply()
        if line is None:
            self._fail(f"no answer to {verb} in {self._timeout} s")
        want = r"ready .+" if verb == "ready" else rf"{verb} ok released=(\d+)"
        found = re.fullmatch(want + "\n", line)
        if not found:
            self._fail(f"{verb} failed")
        return 0 if verb == "ready" else int(found[1])

    def rewind(self) -> int:
        """Return to the mark. Gives the number of pages thrown away."""
        return self._order("rewind")


def check_period(every: int | None) -> None:
    if every is not None and (type(every) is not int or not 0 < every < 2**64):
        raise ValueError("expected a positive 64-bit interval for VM checks")


class Machine:
    """One prepared machine, by its ID, from the worker that runs it."""

    def __init__(
        self,
        id: str,
        *,
        orders: str | Path = "/run/virtax/vmm",
        rewind_dir: str | Path = "/run/virtax/rewind",
        control: str | Path = "virtax-rewind",
        host: str | Path = "mulligan-host",
    ) -> None:
        if not re.fullmatch(r"mch_[a-zA-Z0-9_-]+", id):
            raise ValueError("expected a machine ID")
        self.id = id
        self._control = [str(control), str(orders), id]
        self._host = str(host)
        self._socket = str(Path(rewind_dir) / f"{id}.run")

    @contextmanager
    def mark(self, timeout: float = 60) -> Iterator[Mark]:
        """Mark now and unmark at the end, for a machine set to `manual`.

        Unmarking keeps whatever the machine did since the last rewind.
        """
        with Popen(
            self._control, stdin=PIPE, stdout=PIPE, stderr=PIPE, text=True
        ) as proc:
            mark = Mark(proc, timeout)
            try:
                mark._order("ready")
                mark._order("mark")
                yield mark
            except BaseException:
                # Give the mark back, but report the first error.
                if not mark._broken:
                    with suppress(MachineLost):
                        mark._order("unmark")
                raise
            else:
                mark._order("unmark")
                mark._in.close()
                try:
                    code = proc.wait(timeout)
                except TimeoutExpired:
                    mark._fail("the control tool did not end")
                if code != 0:
                    mark._fail("the control tool failed after unmark")
            finally:
                mark._broken = True
                if proc.poll() is None:
                    proc.kill()

    def run(
        self,
        command: Sequence[str],
        timeout: int = 30,
        *,
        verify_every: int | None = None,
    ) -> Engine:
        """One job per request, each from the mark, for `commands`.

        Use the result in a `with` block and call `request(text)`. The
        text replaces `{test}` in the command. Set verify_every to
        compare all guest RAM on each Nth return.
        """
        check_period(verify_every)
        transport = ["--socket", self._socket]
        if verify_every is not None:
            transport.extend(("--prove", str(verify_every)))
        return Engine(self._host, transport, command, timeout)
