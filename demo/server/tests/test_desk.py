"""The queue and the checks on what comes out of a broken machine. No VM."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from desk import Desk, Full, Limits
from slot import checked


class Machine:
    """Counts what the desk asks of a slot."""

    def __init__(self, breaks: bool = False) -> None:
        self.id = "test"
        self.lost = False
        self.breaks = breaks
        self.prepared = self.left = 0

    async def prepare(self) -> None:
        self.prepared += 1
        self.lost = self.breaks = False

    async def leave(self) -> None:
        self.left += 1
        if self.breaks:
            raise RuntimeError("does not come back")

    async def close(self) -> None:
        pass


def test_first_come_first_served_and_rewound_between_visitors():
    async def go():
        desk = Desk([Machine()])
        await desk.open()
        a, b, c = (desk.enter(who) for who in "abc")
        assert a.slot is not None and b.slot is None
        assert (desk.position(b), desk.position(c)) == (1, 2)
        assert desk.wait_at_most(b) <= 300 < desk.wait_at_most(c) <= 600
        slot = a.slot
        before = slot.left
        await desk.exit(a)
        assert slot.left == before + 1
        assert b.slot is slot and c.slot is None
        await desk.exit(c)  # gives up while waiting
        await desk.exit(b)
        assert list(desk.free) == [slot] and not desk.queue

    asyncio.run(go())


def test_a_machine_that_does_not_come_back_is_built_again():
    async def go():
        desk = Desk([Machine()])
        await desk.open()
        visit = desk.enter("a")
        slot = visit.slot
        slot.breaks = True
        await desk.exit(visit)
        await asyncio.gather(*desk._repairs)
        assert slot.prepared == 2
        assert list(desk.free) == [slot]

    asyncio.run(go())


def test_limits():
    async def go():
        desk = Desk([], Limits(waiting=3, per_address=2, per_hour=3))
        first = desk.enter("a")
        desk.enter("a")
        with pytest.raises(Full, match="another tab"):
            desk.enter("a")
        await desk.exit(first)
        first = desk.enter("a")
        await desk.exit(first)
        with pytest.raises(Full, match="one hour"):
            desk.enter("a")
        desk.enter("b")
        desk.enter("c")
        with pytest.raises(Full, match="queue"):
            desk.enter("d")

    asyncio.run(go())


@pytest.mark.parametrize(
    "line",
    [b"", b"\xff\x00", b"[]", b"7", b"{", b"[" * 100_000, b'"text"'],
)
def test_noise_from_inside_is_no_report(line):
    assert checked(line, 10) is None


def test_only_expected_values_pass():
    said = {
        "beat": True,
        "up": 1e300,
        "processes": 4,
        "gone": [0, 9, 10, -1, "3", 2.5, True],
        "changed": list(range(11)),
        "names": ["<b>" + "x" * 500, 5] + ["n"] * 100,
        "boot": "b" * 99,
        "html": "<script>",
    }
    report = checked(json.dumps(said).encode(), 10)
    assert report == {
        "processes": 4,
        "gone": [0, 9],
        "names": [("<b>" + "x" * 500)[:120]] + ["n"] * 58,
        "boot": "b" * 36,
    }
