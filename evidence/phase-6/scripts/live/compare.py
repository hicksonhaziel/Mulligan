"""Time the same 500 independent pytest items or force a scratch refusal."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

from hunt import inspect, names, start
from loop import order
from mulligan.why import why


def width(paths, items):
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
                    item = (n - 1) % 500 + 1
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
        == {"one": 1, "eight": 8, "longone": 1, "longeight": 8, "space": 1}[case]
    )
    if case == "space":
        limit(sockets[0])
    else:
        width(sockets, 2000 if case.startswith("long") else 500)
