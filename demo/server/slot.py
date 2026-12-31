"""One real machine that strangers may break, and the mark that undoes it."""

import asyncio
import json
import logging
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import virtax

from mulligan import Machine, MachineLost, Mark

log = logging.getLogger("slot")

LINE = 256 * 1024  # the longest report of the lookout we read
SHELL = ["/bin/sh", "-i"]
WARM = """
cat /proc/sys/kernel/random/boot_id /lookout >/dev/null
timeout 1 /lookout watch >/dev/null
python3 -I -S /shop/receipt.py >/dev/null
ls -R /usr /etc >/dev/null
sync
"""
MEMORY = 512 << 20
LEARN = 5  # returns before the first visitor
TRIAL = 4  # seconds until a trial counts as failed
ENVIRONMENT = {"TERM": "xterm-256color", "PS1": "# ", "HOME": "/root", "ENV": ""}


def checked(line: bytes, files: int) -> dict[str, Any] | None:
    """A report from inside, or None. Whoever broke the machine may have
    written it, so nothing passes that the page does not expect."""
    try:
        said = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(said, dict):
        return None
    report: dict[str, Any] = {}
    for name in ("beat", "up", "processes", "new", "files"):
        value = said.get(name)
        if (
            isinstance(value, int | float)
            and not isinstance(value, bool)
            and 0 <= value < 1e12
        ):
            report[name] = value
    for name in ("gone", "changed", "same"):
        value = said.get(name)
        if isinstance(value, list) and len(value) <= files:
            report[name] = [n for n in value if type(n) is int and 0 <= n < files]
    names = said.get("names")
    if isinstance(names, list):
        report["names"] = [n[:120] for n in names[:60] if isinstance(n, str)]
    boot = said.get("boot")
    if isinstance(boot, str):
        report["boot"] = boot[:36]
    return report


@dataclass
class Back:
    """What one rewind did. Times are measured here, outside the machine."""

    order_ms: float  # until the monitor said that everything is back
    answer_ms: float | None  # until a program inside answered again
    pages: int  # 4 KiB pages thrown away


@dataclass
class Trial:
    fine: bool
    code: int | None  # None if the machine gave no answer
    says: str
    took_ms: float


class Slot:
    """Rewound before every visitor, so nobody finds what the last one left."""

    def __init__(
        self,
        client: virtax.AsyncClient,
        name: str,
        disk: str,
        control: str,
        tools: dict[str, bytes],
    ) -> None:
        self.client = client
        self.name = name
        self.disk = disk  # every machine gets a copy of this one
        self.control = control
        self.tools = tools  # files to put in, by their path in the machine
        self.id = ""
        self.files: list[str] = []
        self.boot = ""
        self.lost = False
        self._mark: Mark | None = None
        self._held: Any = None
        self._watch: virtax.AsyncCommand | None = None
        self._shell: virtax.AsyncCommand | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._order = asyncio.Lock()
        self.on_output: Callable[[bytes], None] = lambda data: None
        self.on_console: Callable[[bytes], None] = lambda data: None
        self.on_report: Callable[[dict[str, Any]], None] = lambda report: None
        self.on_return: Callable[[], None] = lambda: None
        self.on_silence: Callable[[str], None] = lambda part: None

    async def prepare(self) -> None:
        """Build a new machine, let it settle, and mark it.

        What a stranger broke is thrown away with its disk, never mended."""
        await self._discard()
        disk = await self.client.disk.copy(self.disk, name=self.name, wait=True)
        made = await self.client.machine.create(
            virtax.FromOci(disk=disk.id, says=disk.says),
            cpus=1,
            memory=MEMORY,
            command=["sleep"],
            args=["2147483647"],
            name=self.name,
            wait=True,
        )
        self.id = made.machine.id
        # The monitor reads its setting when the machine starts.
        await self.client.machine.stop(self.id, wait=True)
        await self._allow()
        await self.client.machine.start(self.id, wait=True)
        for path, content in self.tools.items():
            await self.client.fs.write(self.id, path, content, mode=0o755)
        listed = await self._run(["/lookout", "list"])
        self.files = listed.decode().splitlines()
        # Read what the first command would read, so that it is in memory. The
        # kernel makes up its boot ID at the first read, so read that too.
        await self._run(["/bin/sh", "-c", WARM])
        machine = Machine(self.id, control=self.control)
        self._held = machine.mark(timeout=20)
        self._mark = await asyncio.to_thread(self._held.__enter__)
        self.lost = False
        # The monitor learns in the first returns which pages to keep.
        for _ in range(LEARN):
            await self.rewind()

    async def _discard(self) -> None:
        for old in await self.client.machine.list(name=self.name):
            with suppress(virtax.VirtaxError):
                await self.client.machine.stop(old.id, force=True, wait=True)
            await self.client.machine.remove(old.id, disks="all")

    async def _allow(self) -> None:
        """Ask the root helper to let this one machine be marked."""
        asked = await asyncio.create_subprocess_exec(self.control, "allow", self.id)
        if await asked.wait():
            raise RuntimeError("the control tool refused the machine")

    async def _run(self, command: list[str]) -> bytes:
        out = b""
        async with await self.client.inside.exec(self.id, command) as ran:
            await ran.end()
            async for said in ran:
                if isinstance(said, virtax.Output):
                    out += said.bytes
                elif isinstance(said, virtax.Exited) and said.code:
                    raise RuntimeError(f"{command[0]} ended with {said.code}")
        return out

    async def rewind(self, columns: int = 80, rows: int = 24) -> Back:
        """Take the machine back, then open a new shell and lookout in it."""
        async with self._order:
            if self._mark is None or self.lost:
                raise MachineLost("no mark")
            start = time.perf_counter()
            await self._hang_up()
            began = time.perf_counter()
            pages = await self._take_back()
            ordered = time.perf_counter()
            self.on_return()
            answered = asyncio.get_running_loop().create_future()
            self._start(self._look(answered))
            self._start(self._hear())
            self._start(self._type(columns, rows))
            try:
                async with asyncio.timeout(10):
                    await answered
            except TimeoutError:
                self.lost = True
                raise MachineLost("nothing inside answers after a rewind") from None
            log.info(
                "%s hung up %.0f ms, order %.0f ms, answer %.0f ms, %d pages",
                self.name,
                (began - start) * 1000,
                (ordered - began) * 1000,
                (time.perf_counter() - began) * 1000,
                pages,
            )
            return Back(
                (ordered - began) * 1000, (time.perf_counter() - began) * 1000, pages
            )

    async def _take_back(self) -> int:
        if self._mark is None or self.lost:
            raise MachineLost("no mark")
        try:
            return await asyncio.to_thread(self._mark.rewind)
        except MachineLost:
            self.lost = True
            raise

    async def trial(self, commands: list[str], check: str) -> Trial:
        """From the mark, run these in order, then the check. Nothing else of
        this visitor is in the machine while it runs."""
        async with self._order:
            await self._hang_up()
            began = time.perf_counter()
            await self._take_back()
            text = "\n".join([*commands, check])
            out, code = b"", None
            with suppress(virtax.VirtaxError, OSError, TimeoutError):
                async with (
                    asyncio.timeout(TRIAL),
                    await self.client.inside.exec(
                        self.id, ["/bin/sh", "-c", text]
                    ) as ran,
                ):
                    await ran.end()
                    async for said in ran:
                        if isinstance(said, virtax.Output) and len(out) < 4096:
                            out += said.bytes
                        elif isinstance(said, virtax.Exited):
                            code = said.code
            took = (time.perf_counter() - began) * 1000
            return Trial(code == 0, code, out[:4096].decode(errors="replace"), took)

    def _start(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _look(self, answered: asyncio.Future[None]) -> None:
        """Read the lookout until it falls silent."""
        rest = b""
        try:
            async with await self.client.inside.exec(
                self.id, ["/lookout", "watch"]
            ) as self._watch:
                async for said in self._watch:
                    if not isinstance(said, virtax.Output):
                        continue
                    rest += said.bytes
                    *lines, rest = rest.split(b"\n")
                    if len(rest) > LINE:
                        break
                    for line in lines:
                        report = checked(line, len(self.files))
                        if report is None:
                            continue
                        if not answered.done():
                            self.boot = report.get("boot", "")
                            answered.set_result(None)
                        self.on_report(report)
        except (virtax.VirtaxError, OSError) as error:
            log.debug("lookout of %s: %s", self.id, error)
        self.on_silence("lookout")

    async def _hear(self) -> None:
        """The serial line. The kernel writes its last words there."""
        try:
            async with await self.client.machine.console(self.id) as line:
                async for chunk in line:
                    self.on_console(chunk.bytes)
        except (virtax.VirtaxError, OSError) as error:
            log.debug("console of %s: %s", self.id, error)

    async def _type(self, columns: int, rows: int) -> None:
        """Pass on what the shell writes until it ends."""
        try:
            async with await self.client.inside.exec(
                self.id,
                SHELL,
                env=ENVIRONMENT,
                cwd="/",
                terminal=virtax.Terminal(columns=columns, rows=rows),
            ) as self._shell:
                async for said in self._shell:
                    if isinstance(said, virtax.Output):
                        self.on_output(said.bytes)
        except (virtax.VirtaxError, OSError) as error:
            log.debug("shell of %s: %s", self.id, error)
        self.on_silence("shell")

    async def type(self, data: bytes) -> None:
        if self._shell is not None:
            with suppress(virtax.VirtaxError, OSError):
                await self._shell.send(virtax.Chunk(bytes=data))

    async def resize(self, columns: int, rows: int) -> None:
        if self._shell is not None:
            with suppress(virtax.VirtaxError, OSError):
                await self._shell.send(virtax.Resize(columns=columns, rows=rows))

    async def _hang_up(self) -> None:
        self._watch = self._shell = None
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def leave(self) -> None:
        """The visitor is gone. Take back what they did right away."""
        self.on_output = self.on_console = lambda data: None
        self.on_report = lambda report: None
        self.on_return = lambda: None
        self.on_silence = lambda part: None
        await self.rewind()
        async with self._order:
            await self._hang_up()

    async def close(self) -> None:
        await self._hang_up()
        if self._mark is not None:
            self._mark._proc.kill()
            self._mark = None
