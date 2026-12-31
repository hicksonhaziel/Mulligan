"""Run every order, then look for a predecessor of each clean-to-fail change."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from mulligan.errors import MachineLost
from mulligan.proof import prove
from mulligan.trials import Trials
from mulligan.why import Finding, why
from mulligan.worker import _READY, Worker
from project import launcher, orders
from sources import PROJECTS

ALPINE = "docker.io/library/alpine:3.24"
PERIOD = 3


class NoCollection(Exception):
    pass


class Offline(Worker):
    def __init__(self, entry, python):
        super().__init__()
        self.entry = entry
        self.python = python

    def _prepare(self, ident, agent, folder):
        self._run("machine", "wait", ident, "running")
        self._upload(ident, self.python, "/tmp/python.tgz", "600")
        self._run(
            "machine",
            "exec",
            ident,
            "--",
            "tar",
            "xzf",
            "/tmp/python.tgz",
            "--no-same-owner",
            "-C",
            "/",
        )
        (folder / "start").write_text(launcher(self.entry))
        super()._prepare(ident, agent, folder)

    def _run(self, *args, timeout=120):
        try:
            return super()._run(*args, timeout=timeout)
        except MachineLost:
            # Only this explicit pre-mark marker can turn an exec error into
            # "did not collect". An unavailable or lost guest still aborts.
            if args[:2] == ("machine", "exec") and args[-1] == _READY:
                marker = super()._run(
                    "machine", "exec", args[2], "--", "cat", "/tmp/collection-failed"
                )
                if marker == b"failed\n":
                    raise NoCollection from None
            raise


class DifferentFailure(Exception):
    pass


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def investigate(suite, order, victim, expected, files):
    # The normal predecessor search, with the extra requirement that every
    # positive reply have the exact failure of the first run of this order.
    search = Trials(suite, ())

    def test(prefix, subject):
        last = search.run("search", (*prefix, subject)).last
        if last == "p":
            return False
        if last != expected:
            raise DifferentFailure
        return True

    try:
        finding = why(victim, order[: order.index(victim)], test)
    except DifferentFailure:
        finding = Finding("different failure or no comparable verdict")
    proof = prove(suite, victim, order, finding, files)
    return {
        "search": [asdict(t) for t in search.history],
        "finding": asdict(finding),
        "proof": asdict(proof),
    }


def sweep(suite, names, entry):
    runs = orders(entry, names)
    if "seed17" in runs and suite.shuffled(17) != runs["seed17"]:
        raise ValueError("controller and reference permutation disagree")
    emit(collection=names, verify_every=PERIOD)
    baseline = Trials(suite, ())
    candidates = []
    alone = {}
    for label, order in runs.items():
        results = baseline.run(label, order).results
        if len(order) == 1:
            alone[order[0]] = results[0]
        for n, token in enumerate(results):
            if token[0] in "ef":
                candidates.append((label, n, token))
    for label, index, _ in candidates:
        name = runs[label][index]
        if name not in alone:
            alone[name] = baseline.run(f"alone {suite._index[name]}", (name,)).last
    emit(controls=[asdict(r) for r in baseline.history], jobs=suite.jobs)
    for label, index, expected in candidates:
        order = runs[label]
        victim = order[index]
        if index and alone[victim] == "p":
            diagnosis = investigate(
                suite, order, victim, expected, entry.get("files", ())
            )
            emit(order=label, index=index, jobs=suite.jobs, **diagnosis)


def main(name, agent, python, trees):
    entry = PROJECTS[name]
    worker = Offline(entry, Path(python))
    emit(project=name, revision=entry["revision"])
    try:
        with worker.session(
            ALPINE, Path(trees) / name, Path(agent), verify_every=PERIOD
        ) as session:
            sweep(*session, entry)
    except NoCollection:
        emit(collection_failed=True)
    emit(retired=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
