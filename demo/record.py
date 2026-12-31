"""Record real visits for the page to show when no machine can be had.

    python record.py http://localhost:8080 ../demo/page/recorded

One file per disaster and one for the search. Each holds every message the
server sent, with the milliseconds since the one before. files.json names the
files of the machine.
"""

import asyncio
import json
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import aiohttp

DISASTERS = {
    "delete": "rm -rf /* 2>/dev/null",
    "crash": "echo c > /proc/sysrq-trigger",
    "kill": "kill -9 -1",
}
SILENT = 0.9  # seconds without a report until the page says that it is dead
SKIP = {"queue", "yours", "skipped", "silence"}


class Visit:
    def __init__(self, socket: aiohttp.ClientWebSocketResponse) -> None:
        self.socket = socket
        self.events: list[list[Any]] = []
        self.last = self.heard = time.monotonic()

    def note(self, event: dict[str, Any]) -> None:
        now = time.monotonic()
        self.events.append([round((now - self.last) * 1000), event])
        self.last = now

    async def until(self, kind: str = "", seconds: float = 20) -> None:
        """Take messages until one of this kind, or until the time is over."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            try:
                message = await self.socket.receive(timeout=min(left, 0.1))
            except TimeoutError:
                dead = any(e["kind"] == "dead" for _, e in self.events)
                if time.monotonic() - self.heard > SILENT and not kind and not dead:
                    self.note({"kind": "dead"})
                continue
            if message.type is aiohttp.WSMsgType.BINARY:
                self.note({"kind": "text", "text": message.data.decode()})
                continue
            said = json.loads(message.data)
            if said["kind"] in ("look", "back"):
                self.heard = time.monotonic()
            if said["kind"] not in SKIP:
                said.pop("boot", None)
                self.note(said)
            if said["kind"] == kind:
                return
        if kind:
            raise SystemExit(f"no {kind!r} came")


async def record(server: str, name: str, folder: Path) -> None:
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"{server}/machine", origin=server, max_msg_size=0) as line,
    ):
        visit = Visit(line)
        await line.send_json({"kind": "size", "columns": 57, "rows": 18})
        await visit.until("back")
        await visit.until(seconds=1)
        if name in DISASTERS:
            await line.send_bytes(DISASTERS[name].encode() + b"\r")
            await visit.until(seconds=6)
            visit.note({"kind": "press"})
            await line.send_json({"kind": "rewind"})
            await visit.until("back")
            await visit.until(seconds=2)
        else:
            changes = json.loads(
                (Path(__file__).parent / "shop/changes.json").read_text()
            )
            await line.send_json({"kind": "why", "steps": [c["runs"] for c in changes]})
            await visit.until("found", 60)
    day = date.today()
    text = json.dumps(
        {"date": f"{day.day} {day:%B %Y}", "events": visit.events},
        separators=(",", ":"),
    )
    (folder / f"{name}.json").write_text(text + "\n")
    print(name, len(visit.events), "messages,", len(text), "bytes")


async def main() -> None:
    server, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(exist_ok=True)
    for name in (*DISASTERS, "why"):
        await record(server, name, folder)
    async with (
        aiohttp.ClientSession() as session,
        session.get(f"{server}/files.json") as answer,
    ):
        (folder / "files.json").write_text(await answer.text() + "\n")


asyncio.run(main())
