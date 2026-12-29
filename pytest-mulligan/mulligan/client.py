"""Mark, rewind and run on one prepared machine, from its own worker.

This starts the two local tools and needs the same rights as they do.
docs/notebook.md describes how to select a machine for either mode.
"""

import re
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired
from threading import Thread

from mulligan.engine import Engine


class Mark:
    """A live mark. After an error the machine must be thrown away."""

    def __init__(self, proc, timeout):
        self._proc = proc
        self._timeout = timeout
        self._lines = deque(maxlen=1)
        self._broken = False

    def _reply(self):
        def read():
            self._lines.append(self._proc.stdout.readline())

        # A pipe has no read deadline. A tool that hangs is killed below.
        reader = Thread(target=read, daemon=True)
        reader.start()
        reader.join(self._timeout)
        return self._lines.popleft() if self._lines else None

    def _fail(self, reason):
        self._broken = True
        self._proc.kill()
        self._proc.wait()
        said = self._proc.stderr.read().strip()
        raise RuntimeError(f"{reason}: {said}" if said else reason)

    def _order(self, verb):
        if self._broken:
            raise RuntimeError("the mark is lost, throw the machine away")
        if verb != "ready":
            try:
                self._proc.stdin.write(verb + "\n")
                self._proc.stdin.flush()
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

    def rewind(self):
        """Return to the mark. Gives the number of pages thrown away."""
        return self._order("rewind")


class Machine:
    def __init__(
        self,
        id,
        *,
        orders="/run/virtax/vmm",
        rewind_dir="/run/virtax/rewind",
        control="rewind",
        host="mulligan-host",
    ):
        if not re.fullmatch(r"mch_[a-zA-Z0-9_-]+", id):
            raise ValueError("expected a machine ID")
        self.id = id
        self._control = [str(control), str(orders), id]
        self._host = str(host)
        self._socket = str(Path(rewind_dir) / f"{id}.run")

    @contextmanager
    def mark(self, timeout=60):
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
                    try:
                        mark._order("unmark")
                    except RuntimeError:
                        pass
                raise
            else:
                mark._order("unmark")
                proc.stdin.close()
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

    def run(self, command, timeout=30):
        """One job per request, each from the mark, for `commands`.

        Use the result in a `with` block and call `request(text)`. The
        text replaces `{test}` in the command.
        """
        return Engine(self._host, ["--socket", self._socket], command, timeout)
