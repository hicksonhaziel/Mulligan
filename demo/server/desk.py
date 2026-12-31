"""Who gets a machine, for how long, and what everybody else is told."""

import asyncio
import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from slot import Slot

from mulligan import MachineLost

log = logging.getLogger("desk")


@dataclass(frozen=True)
class Limits:
    session: float = 300  # seconds with a machine
    idle: float = 75  # seconds without a key or a click
    waiting: int = 200  # people in the queue
    per_address: int = 2  # visits at once from one address
    per_hour: int = 40  # visits in an hour from one address


class Full(Exception):
    """The queue is too long, or one address asks for too much."""


@dataclass(eq=False)
class Visit:
    address: str
    slot: Slot | None = None
    began: float = 0
    touched: float = field(default_factory=time.monotonic)
    news: asyncio.Event = field(default_factory=asyncio.Event)


class Desk:
    """A queue in front of a few machines. First come, first served."""

    def __init__(self, slots: list[Slot], limits: Limits | None = None) -> None:
        self.limits = limits or Limits()
        self.slots = slots
        self.free: deque[Slot] = deque()
        self.queue: deque[Visit] = deque()
        self.busy: set[Visit] = set()
        self._here: Counter[str] = Counter()
        self._lately: dict[str, deque[float]] = {}
        self._repairs: set[asyncio.Task[None]] = set()

    async def open(self) -> None:
        await asyncio.gather(*(self._repair(slot) for slot in self.slots))

    async def _repair(self, slot: Slot) -> None:
        """Start a machine from its disk again. Its mark is gone or doubtful."""
        for pause in (0, 5, 30, 120):
            await asyncio.sleep(pause)
            try:
                await slot.close()
                await slot.prepare()
                await slot.leave()
            except Exception:
                log.exception("%s does not come up", slot.id)
                continue
            self.free.append(slot)
            self._serve()
            return
        log.error("%s stays out of use", slot.id)

    def _serve(self) -> None:
        while self.free and self.queue:
            visit = self.queue.popleft()
            visit.slot = self.free.popleft()
            visit.began = visit.touched = time.monotonic()
            self.busy.add(visit)
            visit.news.set()
        for visit in self.queue:
            visit.news.set()

    def enter(self, address: str) -> Visit:
        now, hour = time.monotonic(), self._lately.setdefault(address, deque())
        while hour and now - hour[0] > 3600:
            hour.popleft()
        if self._here[address] >= self.limits.per_address:
            raise Full("You already have a machine open in another tab.")
        if len(hour) >= self.limits.per_hour:
            raise Full(
                "That was a lot of machines in one hour. Please come back later."
            )
        if len(self.queue) >= self.limits.waiting:
            raise Full("The queue is full right now.")
        hour.append(now)
        if len(self._lately) > 10_000:
            self._lately = {a: seen for a, seen in self._lately.items() if seen}
        self._here[address] += 1
        visit = Visit(address)
        self.queue.append(visit)
        self._serve()
        return visit

    def position(self, visit: Visit) -> int:
        return self.queue.index(visit) + 1

    def wait_at_most(self, visit: Visit) -> float:
        """Seconds until a machine is free if everybody uses all their time."""
        if not self.busy:
            return self.limits.session
        now = time.monotonic()
        ends = sorted(v.began + self.limits.session - now for v in self.busy)
        rounds, place = divmod(self.position(visit) - 1, len(ends))
        return max(0.0, ends[place]) + rounds * self.limits.session

    def left(self, visit: Visit) -> float:
        """Seconds this visit still has, the shorter of its two limits."""
        now = time.monotonic()
        return min(
            visit.began + self.limits.session - now,
            visit.touched + self.limits.idle - now,
        )

    async def exit(self, visit: Visit) -> None:
        self._here[visit.address] -= 1
        if not self._here[visit.address]:
            del self._here[visit.address]
        if visit in self.queue:
            self.queue.remove(visit)
            self._serve()
            return
        self.busy.discard(visit)
        slot, visit.slot = visit.slot, None
        if slot is None:
            return
        try:
            if slot.lost:
                raise MachineLost("lost during a visit")
            await slot.leave()
        except Exception as error:
            log.warning("%s is started again: %s", slot.id, error)
            slot.lost = True
            task = asyncio.create_task(self._repair(slot))
            self._repairs.add(task)
            task.add_done_callback(self._repairs.discard)
            return
        self.free.append(slot)
        self._serve()
