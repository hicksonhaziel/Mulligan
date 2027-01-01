"""The demo's web server: one page and one socket per visitor.

    python app.py --disk dsk_a --machines 6 --page ../page --port 8080

It reads VIRTAX_API and VIRTAX_API_KEY. It needs no root: `--control`
is a small wrapper that asks sudo for the two things that do.
"""

import argparse
import asyncio
import json
import logging
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

import virtax
from aiohttp import WSMsgType, web
from desk import Desk, Full, Limits, Visit
from slot import Slot

from mulligan import MachineLost
from mulligan.why import why

log = logging.getLogger("app")

TYPED = 4096  # bytes in one message from a visitor
CHECK = "python3 -I -S /shop/receipt.py"
STEPS = 14  # changes in one search
PACE = 256 * 1024  # bytes a second of terminal output, then we skip
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class Session:
    """One visitor with one machine."""

    def __init__(self, socket: web.WebSocketResponse, desk: Desk, visit: Visit) -> None:
        self.socket = socket
        self.desk = desk
        self.visit = visit
        self.size = (80, 24)
        self.out: asyncio.Queue[bytes | dict[str, Any]] = asyncio.Queue(2000)
        self._second, self._sent, self._skipped = 0, 0, 0

    def say(self, kind: str, **more: Any) -> None:
        with suppress(asyncio.QueueFull):
            self.out.put_nowait({"kind": kind, **more})

    def output(self, data: bytes, kind: str = "") -> None:
        """Terminal bytes, up to a pace. `yes` must not fill the line."""
        second = int(time.monotonic())
        if second != self._second:
            if self._skipped:
                self.say("skipped", bytes=self._skipped)
            self._second, self._sent, self._skipped = second, 0, 0
        if self._sent + len(data) > PACE or self.out.qsize() > 1000:
            self._skipped += len(data)
            return
        self._sent += len(data)
        if kind:
            return self.say(kind, text=data.decode(errors="replace"))
        with suppress(asyncio.QueueFull):
            self.out.put_nowait(data)

    async def send(self) -> None:
        while True:
            one = await self.out.get()
            # The serial line says a few letters at a time. Join them.
            if isinstance(one, dict) and one["kind"] == "console":
                await asyncio.sleep(0.02)
                while self._next_is_console():
                    one["text"] += self.out.get_nowait()["text"]  # type: ignore[call-overload]
            if isinstance(one, bytes):
                await self.socket.send_bytes(one)
            else:
                await self.socket.send_str(json.dumps(one, separators=(",", ":")))

    def _next_is_console(self) -> bool:
        waiting = self.out._queue  # type: ignore[attr-defined]
        return bool(
            waiting and isinstance(waiting[0], dict) and waiting[0]["kind"] == "console"
        )

    async def wait(self) -> Slot:
        while self.visit.slot is None:
            self.visit.news.clear()
            self.say(
                "queue",
                place=self.desk.position(self.visit),
                seconds=round(self.desk.wait_at_most(self.visit)),
            )
            with suppress(TimeoutError):
                async with asyncio.timeout(5):
                    await self.visit.news.wait()
        return self.visit.slot

    async def rewind(self, slot: Slot, why: str) -> None:
        before = slot.boot
        back = await slot.rewind(*self.size)
        self.say(
            "back",
            why=why,
            order=round(back.order_ms, 1),
            answer=round(back.answer_ms or 0, 1),
            pages=back.pages,
            boot=slot.boot,
            same=before in ("", slot.boot),
        )

    async def search(self, slot: Slot, steps: list[str]) -> None:
        """Find which steps break the check. Every trial is really run, from
        the mark, and shown to the visitor as it ends."""
        loop = asyncio.get_running_loop()
        names = tuple(str(n) for n in range(len(steps)))
        over = False

        async def once(kept: tuple[str, ...]) -> bool:
            self.visit.touched = time.monotonic()
            ran = await slot.trial([steps[int(n)] for n in kept], CHECK)
            self.say(
                "trial",
                kept=[int(n) for n in kept],
                fine=ran.fine,
                says=ran.says[:600],
                took=round(ran.took_ms, 1),
            )
            return not ran.fine

        def ask(kept: tuple[str, ...], victim: str) -> bool:
            if over:
                raise RuntimeError("the visitor is gone")
            return asyncio.run_coroutine_threadsafe(once(kept), loop).result()

        self.say("searching", steps=len(steps))
        try:
            found = await asyncio.to_thread(why, CHECK, names, ask)
            rest = tuple(n for n in names if n not in found.before)
            # The other way round: everything but the cause has to be fine.
            without = found.before and not await once(rest)
            self.say(
                "found",
                reason=found.reason,
                cause=[int(n) for n in found.before],
                without=bool(without),
            )
        finally:
            over = True
        await self.rewind(slot, "searched")

    async def clock(self) -> str:
        """End the visit when its time is over. Says why."""
        while (left := self.desk.left(self.visit)) > 0:
            await asyncio.sleep(min(left, 1) + 0.01)
        full = time.monotonic() - self.visit.began >= self.desk.limits.session
        return "time" if full else "idle"

    async def listen(self, slot: Slot) -> str:
        async for message in self.socket:
            if message.type is WSMsgType.BINARY:
                self.visit.touched = time.monotonic()
                await slot.type(message.data[:TYPED])
            elif message.type is WSMsgType.TEXT:
                await self.order(slot, message.data)
            else:
                break
        return "left"

    async def order(self, slot: Slot, text: str) -> None:
        try:
            asked = json.loads(text)
            kind = asked["kind"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return
        if kind == "rewind":
            self.visit.touched = time.monotonic()
            await self.rewind(slot, "asked")
        elif kind == "why":
            steps = asked.get("steps")
            if (
                isinstance(steps, list)
                and 0 < len(steps) <= STEPS
                and all(isinstance(s, str) and 0 < len(s) <= 300 for s in steps)
            ):
                await self.search(slot, steps)
        elif kind == "size":
            size = asked.get("columns"), asked.get("rows")
            if all(type(n) is int and 2 <= n <= 300 for n in size):
                self.size = size
                await slot.resize(*size)

    async def play(self) -> str:
        waiting = asyncio.create_task(self.wait())
        gone = asyncio.create_task(self.socket.receive())
        # Nothing is expected from a visitor in the queue but goodbye or a size.
        while not waiting.done():
            await asyncio.wait({waiting, gone}, return_when=asyncio.FIRST_COMPLETED)
            if gone.done():
                message = gone.result()
                if message.type not in (WSMsgType.TEXT, WSMsgType.BINARY):
                    waiting.cancel()
                    return "left"
                if message.type is WSMsgType.TEXT:
                    self._note_size(message.data)
                gone = asyncio.create_task(self.socket.receive())
        slot = waiting.result()
        slot.on_output = self.output
        slot.on_console = lambda data: self.output(data, "console")
        slot.on_report = lambda report: self.say("look", **report)
        slot.on_return = lambda: self.say("clear")
        slot.on_silence = lambda part: self.say("silence", part=part)
        self.say("yours", seconds=self.desk.limits.session, idle=self.desk.limits.idle)
        await self.rewind(slot, "start")
        # The pending read belongs to the queue. Hand its message on.
        clock = asyncio.create_task(self.clock())
        listen = asyncio.create_task(self._after(gone, slot))
        try:
            done, _ = await asyncio.wait(
                {clock, listen}, return_when=asyncio.FIRST_COMPLETED
            )
            return done.pop().result()
        finally:
            for task in (clock, listen, gone):
                task.cancel()

    def _note_size(self, text: str) -> None:
        with suppress(ValueError, KeyError, TypeError, RecursionError):
            asked = json.loads(text)
            size = asked["columns"], asked["rows"]
            if all(type(n) is int and 2 <= n <= 300 for n in size):
                self.size = size

    async def _after(self, gone: "asyncio.Task[Any]", slot: Slot) -> str:
        message = await gone
        if message.type is WSMsgType.TEXT:
            await self.order(slot, message.data)
        elif message.type is WSMsgType.BINARY:
            await slot.type(message.data[:TYPED])
        else:
            return "left"
        return await self.listen(slot)


def address(request: web.Request) -> str:
    """The visitor's address as the proxy in front of us says it."""
    said = request.headers.get("X-Forwarded-For", "")
    return said.split(",")[-1].strip() or request.remote or "?"


async def machine(request: web.Request) -> web.WebSocketResponse:
    desk: Desk = request.app["desk"]
    origin = request.headers.get("Origin", "")
    if origin.split("://")[-1] != request.headers.get("X-Forwarded-Host", request.host):
        raise web.HTTPForbidden(text="open the page itself")
    socket = web.WebSocketResponse(max_msg_size=TYPED * 2, heartbeat=20)
    await socket.prepare(request)
    try:
        visit = desk.enter(address(request))
    except Full as full:
        await socket.send_json({"kind": "full", "text": str(full)})
        await socket.close()
        return socket
    session = Session(socket, desk, visit)
    sender = asyncio.create_task(session.send())
    why = "left"
    try:
        why = await session.play()
    except MachineLost as lost:
        log.warning("lost: %s", lost)
        why = "lost"
    except ConnectionError:
        pass
    finally:
        sender.cancel()
        if not socket.closed:
            with suppress(ConnectionError):
                await socket.send_json({"kind": "end", "why": why})
                await socket.close()
        await asyncio.shield(desk.exit(visit))
    return socket


async def files(request: web.Request) -> web.Response:
    desk: Desk = request.app["desk"]
    return web.json_response(next((s.files for s in desk.slots if s.files), []))


async def changes(request: web.Request) -> web.FileResponse:
    return web.FileResponse(request.app["shop"] / "changes.json")


async def state(request: web.Request) -> web.Response:
    desk: Desk = request.app["desk"]
    return web.json_response(
        {"machines": len(desk.slots), "free": len(desk.free), "queue": len(desk.queue)}
    )


async def headers(request: web.Request, response: web.StreamResponse) -> None:
    # A minimal host may know neither type. Use the path before gzip negotiation.
    if isinstance(response, web.FileResponse) and response.status in (200, 206):
        suffix = Path(request.path).suffix.lower()
        if suffix == ".webp":
            response.content_type = "image/webp"
        elif suffix == ".woff2":
            response.content_type = "font/woff2"
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)


def main() -> None:
    parse = argparse.ArgumentParser()
    parse.add_argument("--disk", required=True)
    parse.add_argument("--machines", type=int, default=2)
    parse.add_argument("--page", type=Path, required=True)
    parse.add_argument("--lookout", type=Path, required=True)
    parse.add_argument("--port", type=int, default=8080)
    parse.add_argument("--control", default="virtax-rewind")
    parse.add_argument("--session", type=float, default=Limits.session)
    parse.add_argument("--idle", type=float, default=Limits.idle)
    given = parse.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    shop = given.page.parent / "shop"
    tools = {f"/shop/{one.name}": one.read_bytes() for one in shop.iterdir()}
    del tools["/shop/changes.json"]
    tools["/lookout"] = given.lookout.read_bytes()

    async def start(app: web.Application) -> Any:
        async with virtax.AsyncClient() as client:
            slots = [
                Slot(client, f"break-{n}", given.disk, given.control, tools)
                for n in range(given.machines)
            ]
            desk = Desk(slots, Limits(session=given.session, idle=given.idle))
            app["desk"] = desk
            opening = asyncio.create_task(desk.open())
            yield
            opening.cancel()
            for slot in slots:
                await slot.close()

    async def index(request: web.Request) -> web.FileResponse:
        return web.FileResponse(given.page / "index.html")

    app = web.Application(client_max_size=1024)
    app["shop"] = shop
    app.cleanup_ctx.append(start)
    app.on_response_prepare.append(headers)
    app.router.add_get("/", index)
    app.router.add_get("/machine", machine)
    app.router.add_get("/files.json", files)
    app.router.add_get("/state.json", state)
    app.router.add_get("/changes.json", changes)
    app.router.add_static("/", given.page)
    web.run_app(app, port=given.port, print=None)


if __name__ == "__main__":
    main()
