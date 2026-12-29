"""One interactive command batch. The socket and mark stay on the worker."""

from dataclasses import dataclass
from subprocess import PIPE, Popen


@dataclass(frozen=True)
class Reply:
    outcome: str
    omitted: int
    output: bytes
    elapsed_us: int


class Engine:
    def __init__(self, host, transport, command, timeout=30):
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
        self.seq = 0

    def __enter__(self):
        return self

    def __exit__(self, exc, value, tb):
        self.proc.stdin.close()
        try:
            result = self.proc.wait(timeout=20)
            if not exc and result != 0:
                self._fail()
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc.stderr.close()

    def _fail(self):
        self.proc.wait(timeout=20)
        reason = self.proc.stderr.read().decode(errors="replace")
        raise RuntimeError(reason.strip() or "controller closed without a result")

    def request(self, text):
        if not text or any(c in text for c in "\r\n\x00"):
            raise ValueError("expected one trial per line")
        self.proc.stdin.write(text.encode() + b"\n")
        self.proc.stdin.flush()
        header = self.proc.stdout.readline(128)
        if not header:
            self._fail()
        seq, outcome, lost, length, elapsed = header.decode("ascii").split()
        self.seq += 1
        if int(seq) != self.seq or not 0 <= int(length) <= 262144:
            raise RuntimeError("misdirected reply")
        output = self.proc.stdout.read(int(length))
        if len(output) != int(length):
            raise RuntimeError("truncated reply")
        return Reply(outcome, int(lost), output, int(elapsed))
