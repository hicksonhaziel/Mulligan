"""Run the whole prepared Tortoise suite, one return per test, or explain one failure.

names.json is the collection which the prepared session wrote. The same
seeds give the same orders in every arm.
"""

import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock

from loop import command
from mulligan.engine import Engine
from mulligan.why import trial_verdict, why

SIZE = 2579


def order(names, seed):
    """Shuffle modules, then classes, then tests, as pytest-randomly does.

    Mixing tests of all modules would rebuild the database at almost every
    test and split the groups in which real leftovers meet.
    """
    items = list(range(1, len(names) + 1))
    if seed == "file":
        return items
    rng = random.Random(int(seed))

    def shuffle(group, depth):
        if depth == 3:
            rng.shuffle(group)
            return group
        parts = {}
        for n in group:
            path = names[n - 1].split("[")[0].split("::")
            key = path[0] if depth == 1 else tuple(path[1:-1])
            parts.setdefault(key, []).append(n)
        keys = list(parts)
        rng.shuffle(keys)
        return [n for key in keys for n in shuffle(parts[key], depth + 1)]

    result = shuffle(items, 1)
    assert sorted(result) == items
    return result


def check(events, indices, names):
    assert len(events) == len(indices), (len(events), len(indices))
    for n, event in zip(indices, events):
        assert event["index"] == n and event["nodeid"] == names[n - 1], event
        assert event["outcome"] in ("passed", "skipped", "failed", "error"), event
    return events


def ask(engine, indices, names, **more):
    result = engine.request(
        json.dumps({"tests": indices, **more}, separators=(",", ":"))
    )
    if result.outcome != "pass":
        raise RuntimeError((result.outcome, result.omitted, result.output[-512:]))
    wanted = indices[-1:] if more.get("last") else indices
    events = check(json.loads(result.output.rsplit(b"\n", 1)[-1]), wanted, names)
    return events, result.elapsed_us


def start(path, timeout):
    return Engine(
        Path.cwd() / "mulligan-host", ["--socket", path], command, timeout=timeout
    )


def rewind(path, names, seed, count):
    items = order(names, seed)[:count]
    begin = time.monotonic_ns()
    with start(path, 90) as engine:
        for n in items:
            (event,), us = ask(engine, [n], names)
            print(
                json.dumps(
                    [engine.seq, n, event["outcome"], us, event["failure"][-300:]],
                    separators=(",", ":"),
                ),
                flush=True,
            )
        # Closing the controller waits for unmark. Count it.
    print(
        "order",
        seed,
        "items",
        len(items),
        "elapsed_us",
        (time.monotonic_ns() - begin) // 1000,
        flush=True,
    )


def spread(paths, names, seed, count, seconds):
    """Give the next test of one order to the next free fork.

    Every job still starts at a return, except the first on each fork.
    Stop handing out tests after so many seconds and keep what is done.
    """
    waiting = iter(order(names, seed)[:count])
    lock = Lock()
    failed = Event()
    begin = time.monotonic()

    def work(slot, path):
        done = 0
        with start(path, 90) as engine:
            while not failed.is_set() and time.monotonic() - begin < seconds:
                with lock:
                    n = next(waiting, None)
                if n is None:
                    break
                try:
                    (event,), us = ask(engine, [n], names)
                except BaseException:
                    failed.set()
                    raise
                done += 1
                row = [slot, engine.seq, n, event["outcome"], us]
                with lock:
                    print(
                        json.dumps(
                            [*row, event["failure"][-300:]], separators=(",", ":")
                        ),
                        flush=True,
                    )
        return done

    with ThreadPoolExecutor(max_workers=len(paths)) as pool:
        done = sum(pool.map(work, range(len(paths)), paths))
    took = int((time.monotonic() - begin) * 1e6)
    print("order", seed, "forks", len(paths), "items", done, "elapsed_us", took)


def explain(path, names, seed, victim):
    items = order(names, seed)
    before = items[: items.index(victim)]
    index = {node: i for i, node in enumerate(names, 1)}
    lock = Lock()
    count = 0

    with start(path, 1200) as engine:

        def trial(prefix, target):
            # One guest, so the two halves take turns.
            nonlocal count
            ids = [index[node] for node in (*prefix, target)]
            with lock:
                (event,), us = ask(engine, ids, names, last=True)
                count += 1
                failed = trial_verdict(target, "pass", event)
                print(
                    json.dumps(
                        [count, len(prefix), ids[:-1][:4], event["outcome"], us],
                        separators=(",", ":"),
                    ),
                    flush=True,
                )
            return failed

        finding = why(names[victim - 1], [names[i - 1] for i in before], trial)
    print(names[victim - 1], "after", len(before), "earlier tests", finding, count)


if __name__ == "__main__":
    mode, *rest = sys.argv[1:]
    names = json.loads(Path("names.json").read_text())
    assert len(names) == SIZE
    if mode == "order":
        print(json.dumps({"tests": order(names, rest[0])}, separators=(",", ":")))
    elif mode == "spread":
        seed, number, seconds, *paths = rest
        spread(paths, names, seed, int(number), int(seconds))
    else:
        path, seed, number = rest
        if mode == "rewound":
            rewind(path, names, seed, int(number))
        else:
            assert mode == "explain"
            explain(path, names, seed, int(number))
