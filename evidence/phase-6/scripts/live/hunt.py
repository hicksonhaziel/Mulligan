"""Adaptive trials on two restored guests, with no pytest on the worker."""

import json
import sys
import threading
from contextlib import ExitStack
from pathlib import Path
from queue import Queue

from loop import command
from mulligan.engine import Engine
from mulligan.why import Finding, trial_verdict, why

names = [f"planted.py::test_prefix[{n}]" for n in range(500)]
names += [
    "planted.py::test_" + s for s in ["database", "pair", "race", "space", "wait"]
]
for file, cases in [
    (
        "cli/test_cli",
        ["migrate_accepts_dotted_target", "init_creates_migrations_package"],
    ),
    ("backends/test_postgres", ["explain_format_yaml", "schema", "explain_costs"]),
    (
        "test_query_api",
        [
            "rows_affected_select_sqlite",
            "execute_pypika_empty_result",
            "rows_affected_update",
        ],
    ),
]:
    names.extend(f"tests/{file}.py::test_{case}" for case in cases)
names.extend(f"waits.py::test_wait[{n}]" for n in range(64))
index = {node: i for i, node in enumerate(names, 1)}
signatures = {
    501: "planted database missing",
    502: "both polluters present",
    503: "read before write",
    507: "AssertionError: assert False",
    510: "ConfigurationError: default_connection for the model",
    513: "ConfigurationError: Unable to get db settings for alias 'default'",
}


def inspect(data, indices):
    reports = json.loads(data.rsplit(b"\n", 1)[-1])
    if len(reports) != len(indices):
        raise RuntimeError("incomplete order")
    for i, event in zip(indices, reports):
        if event["nodeid"] != names[i - 1] or event["index"] != i:
            raise ValueError("unexpected item")
        if i != indices[-1]:
            assert event["outcome"] == ("skipped" if i == 511 else "passed"), event
    last = indices[-1]
    verdict = trial_verdict(names[last - 1], "pass", reports[-1])
    if verdict:
        assert reports[-1]["outcome"] == ("error" if last == 513 else "failed"), (
            reports[-1]
        )
        assert signatures[last] in reports[-1]["failure"], reports[-1]
    return verdict


class Pair:
    def __init__(self, engines):
        self.free = Queue()
        self.count = 0
        self.lock = threading.Lock()
        for number, engine in enumerate(engines):
            self.free.put((number, engine))

    def trial(self, prefix, victim):
        ids = [index[name] for name in (*prefix, victim)]
        with self.lock:
            self.count += 1
            number = self.count
        schedule = number % 2 if index[victim] == 503 else 0
        request = json.dumps(
            {"tests": ids, "schedule": schedule}, separators=(",", ":")
        )
        slot, engine = self.free.get()
        try:
            result = engine.request(request)
            if result.outcome != "pass" or result.omitted:
                raise RuntimeError(
                    (result.outcome, result.omitted, result.output[-256:])
                )
            failed = inspect(result.output, ids)
            # Check every trial, even those which minimization discards.
            # Only the measured verdict goes back to the search.
            expected = {
                501: 404 in ids,
                502: 14 in ids and 404 in ids,
                503: schedule == 1,
                507: 506 in ids,
                510: 508 in ids and 509 in ids,
                513: 511 in ids and 512 in ids,
            }[ids[-1]]
            if failed != expected:
                raise RuntimeError(
                    ("unexpected victim verdict", slot, engine.seq, ids, failed)
                )
            with self.lock:
                print(
                    json.dumps(
                        [
                            number,
                            slot,
                            engine.seq,
                            ids,
                            schedule,
                            failed,
                            result.elapsed_us,
                        ],
                        separators=(",", ":"),
                    ),
                    flush=True,
                )
            return failed
        finally:
            self.free.put((slot, engine))


def check(pair, number, prefix, expected, reason="reproduced"):
    pair.count = 0
    victim = names[number - 1]
    before = [names[i - 1] for i in prefix]
    want = Finding(reason, tuple(names[i - 1] for i in expected))
    found = why(victim, before, pair.trial)
    print(victim, found, pair.count, flush=True)
    assert found == want


def search(pair):
    check(pair, 501, range(1, 501), [404])
    check(pair, 502, range(1, 501), [14, 404])
    check(pair, 503, [], [], "race or timing")
    check(pair, 507, [506], [506])
    check(pair, 510, [508, 509], [508, 509])
    check(pair, 513, [511, 512], [511, 512])
    check(pair, 502, [14], [], "not reproduced")


def start(path):
    return Engine(Path.cwd() / "mulligan-host", ["--socket", path], command, timeout=90)


if __name__ == "__main__":
    assert len(sys.argv) == 3
    with ExitStack() as stack:
        engines = [stack.enter_context(start(path)) for path in sys.argv[1:]]
        search(Pair(engines))
    print("both unmarked")
