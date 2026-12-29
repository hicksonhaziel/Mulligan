"""Drive the same 100 pytest items in three permutations and a negative control."""

import json
import random
import sys
from pathlib import Path

from mulligan.engine import Engine

command = ["/mulligan-agent", "request", "/tmp/session.sock", "{test}"]


def order(indices):
    return json.dumps({"tests": indices}, separators=(",", ":"))


def check(indices, data, lost):
    body, sep, tail = data.rpartition(b"\n")
    assert sep, data[-1000:]
    events = json.loads(tail)
    assert len(indices) == len(events)
    stdout = b""
    verdicts = []
    for n, event in zip(indices, events):
        assert event["index"] == n and event["nodeid"] == f"cases.py::test_item[{n}]", (
            event
        )
        failure = {7: "planted exit 1", 99: "planted assertion"}.get(n)
        if indices == [12, 13] and n == 13:
            failure = "left=True rows=[(12,)]"
        assert event["outcome"] == ("failed" if failure else "passed"), event
        if failure:
            assert failure in event["failure"], event
        else:
            assert not event["failure"]
        expected = b"" if failure or n % 2 == 0 else f"item {n}\n".encode()
        if n == 42:
            expected = b"x" * 270000
        assert event["stdout"] == len(expected), event
        stdout += expected
        verdicts.append(event["outcome"])
    assert body == stdout[lost:] and lost == max(
        0, len(stdout) + 1 + len(tail) - 262144
    )
    return verdicts


def run(engine):
    for seed in [17, 29, 83, None]:
        items = list(range(1, 101))
        if seed is not None:
            random.Random(seed).shuffle(items)
        orders = [[n] for n in items]
        if seed is None:
            orders[11:13] = [[12, 13]]
        count = 0
        for indices in orders:
            reply = engine.request(order(indices))
            assert reply.outcome == "pass", (reply.outcome, reply.output[-512:])
            results = check(indices, reply.output, reply.omitted)
            count += results.count("failed")
            print(
                engine.seq,
                ",".join(map(str, indices)),
                ",".join(results),
                reply.omitted,
                reply.elapsed_us,
                flush=True,
            )
            if len(indices) == 2:
                print("without return: item 13 sees left=True rows=[(12,)]")
        assert count == (2 if seed else 3)
        print(f"seed={seed} matched=100 expected_failures={count}", flush=True)


if __name__ == "__main__":
    with Engine(
        Path.cwd() / "mulligan-host", ["--socket", sys.argv[1]], command
    ) as engine:
        run(engine)
    print("unmark acknowledged")
