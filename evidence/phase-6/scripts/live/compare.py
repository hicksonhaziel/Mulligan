"""Time independent pytest items on one or more forks, or force a scratch refusal."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Barrier, Event, Lock

from hunt import index, inspect, names, start
from loop import order
from mulligan.engine import Engine
from mulligan.why import why


def width(paths, items, first=1, size=500):
    # Include connection, first marks, cold returns and unmark. Claim a
    # single item at a time. A bad answer stops further distribution.
    waiting = iter(range(1, items + 1))
    failed = Event()
    lock = Lock()

    def work(slot, path):
        with start(path) as engine:
            while not failed.is_set():
                with lock:
                    n = next(waiting, None)
                if n is None:
                    break
                try:
                    item = (n - 1) % size + first
                    result = engine.request(order([item]))
                    assert result.outcome == "pass" and not result.omitted
                    assert not inspect(result.output, [item])
                except BaseException:
                    failed.set()
                    raise
                with lock:
                    print(slot, engine.seq, n, result.elapsed_us, flush=True)

    begin = time.monotonic_ns()
    with ThreadPoolExecutor(max_workers=len(paths)) as pool:
        list(pool.map(work, range(len(paths)), paths))
    print(
        "forks",
        len(paths),
        "items",
        items,
        "elapsed_us",
        (time.monotonic_ns() - begin) // 1000,
    )


def pages(paths):
    # The stock control's program as a job. Every round follows a return,
    # so pages are new again until the VMM learns to keep the hot ones.
    # A return also takes the guest's clock back. The host therefore
    # releases all jobs together and only durations come from the guests.
    program = ["/opt/work/pages", "{test}"]
    host = Path.cwd() / "mulligan-host"
    with ExitStack() as stack:
        engines = [
            stack.enter_context(Engine(host, ["--socket", p], program, timeout=90))
            for p in paths
        ]
        ready = Barrier(len(paths))

        def store(engine):
            ready.wait(60)
            sent = time.monotonic_ns()
            result = engine.request("0")
            return sent, time.monotonic_ns(), result

        with ThreadPoolExecutor(max_workers=len(paths)) as pool:
            for number in range(1, 7):
                rows = list(pool.map(store, engines))
                for *_, result in rows:
                    assert result.outcome == "pass", result.output
                lines = [r.output.split(b"\n")[0].split() for *_, r in rows]
                each = [round((int(r[2]) - int(r[1])) / 1e6, 1) for r in lines]
                sent, back = [r[0] for r in rows], [r[1] for r in rows]
                print(
                    "round",
                    number,
                    "forks",
                    len(paths),
                    "slowest_ms",
                    max(each),
                    "host_ms",
                    round((max(back) - min(sent)) / 1e6, 1),
                    "sent_apart_ms",
                    round((max(sent) - min(sent)) / 1e6, 1),
                    "each_ms",
                    each,
                    flush=True,
                )


def limit(path):
    calls = 0

    def trial(prefix, victim):
        nonlocal calls
        calls += 1
        result = engine.request(order([504]))
        if result.outcome != "pass" or result.omitted:
            raise ValueError("unexpected command status")
        return inspect(result.output, [504])

    try:
        with start(path) as engine:
            finding = why(names[503], names[:500], trial)
    except RuntimeError as exc:
        if str(exc) != "scratch page limit reached":
            raise
        assert calls == 1
        print("scratch page limit reached during why, no finding")
        return
    raise AssertionError(finding)


if __name__ == "__main__":
    case, *sockets = sys.argv[1:]
    assert (
        len(sockets)
        == {
            "one": 1,
            "eight": 8,
            "longone": 1,
            "longeight": 8,
            "waitone": 1,
            "waiteight": 8,
            "pageone": 1,
            "pageeight": 8,
            "space": 1,
        }[case]
    )
    if case == "space":
        limit(sockets[0])
    elif case.startswith("page"):
        pages(sockets)
    elif case.startswith("wait"):
        width(sockets, 64, index["waits.py::test_wait[0]"], 64)
    else:
        width(sockets, 2000 if case.startswith("long") else 500)
