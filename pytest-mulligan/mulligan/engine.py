"""One interactive command batch. The socket and mark stay on the worker."""

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from subprocess import PIPE, Popen
from types import TracebackType
from typing import IO, NoReturn, Self

from mulligan.errors import MachineLost

LIMIT = 262144  # the most output one reply keeps


@dataclass(frozen=True)
class Reply:
    """One job's result. Only the outcome `pass` is a success."""

    outcome: str  # pass, exit-N, signal-N, io-N, timeout or crash
    omitted: int  # leading bytes of output that were dropped
    output: bytes
    elapsed_us: int  # the job and the return after it


class Engine:
    """A run of jobs, each from the mark. Use it in a `with` block."""

    def __init__(
        self,
        host: str,
        transport: Sequence[str],
        command: Sequence[str],
        timeout: int = 30,
    ) -> None:
        self.proc = Popen(
            [
                host,
                "run",
                *transport,
                "--each",
                "-",
                "--timeout",
                str(timeout),
                "--",
                *command,
            ],
            stdin=PIPE,
            stdout=PIPE,
            stderr=PIPE,
        )
        assert self.proc.stdin and self.proc.stdout and self.proc.stderr
        self._in: IO[bytes] = self.proc.stdin
        self._out: IO[bytes] = self.proc.stdout
        self._err: IO[bytes] = self.proc.stderr
        self.seq = 0
        self._all_passed = True
        self._lost = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc: type[BaseException] | None,
        value: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            # A controller that has ended says why with its exit code.
            with suppress(BrokenPipeError):
                self._in.close()
            result = self.proc.wait(timeout=20)
            # The host also ends with 1 when some job did not pass. That is
            # a result, not a lost run.
            if not exc and result != (0 if self._all_passed else 1):
                self._fail()
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self._out.close()
            self._err.close()

    def _fail(self) -> NoReturn:
        self._lost = True
        self.proc.wait(timeout=20)
        reason = self._err.read().decode(errors="replace")
        raise MachineLost(reason.strip() or "controller closed without a result")

    def _broken(self, reason: str) -> NoReturn:
        # Bytes of this reply may still be in the pipe. Reading on could
        # hand one job's output to the next.
        self._lost = True
        raise MachineLost(reason)

    def request(self, text: str) -> Reply:
        """Run one job. `text` replaces `{test}` in the command."""
        if not text or any(c in text for c in "\r\n\x00"):
            raise ValueError("expected one trial per line")
        if self._lost:
            raise MachineLost("the run is lost, throw the machine away")
        try:
            self._in.write(text.encode() + b"\n")
            self._in.flush()
        except BrokenPipeError:
            self._fail()
        header = self._out.readline(128)
        if not header:
            self._fail()
        try:
            seq, outcome, lost, length, elapsed = header.decode("ascii").split()
            numbers = int(seq), int(lost), int(length), int(elapsed)
        except ValueError:
            self._broken("malformed reply")
        self.seq += 1
        if numbers[0] != self.seq or not 0 <= numbers[2] <= LIMIT:
            self._broken("misdirected reply")
        output = self._out.read(numbers[2])
        if len(output) != numbers[2]:
            self._broken("truncated reply")
        self._all_passed &= outcome == "pass"
        return Reply(outcome, numbers[1], output, numbers[3])
