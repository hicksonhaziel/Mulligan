"""Run the known orders on a disposable single worker. One mark per suite."""

import hashlib
import json
import sys
import tempfile
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from mulligan.pack import START
from mulligan.worker import Worker

PYTHON = "docker.io/library/python:3.12-slim"
ALPINE = "docker.io/library/alpine:3.24"
ROOT = Path(__file__).resolve().parents[3]
LIVE = ROOT / "evidence/phase-6/scripts/live"
sys.path.insert(0, str(LIVE))
from suite import order as shuffled

ENV = """export PATH=/opt/python/bin:/opt/pg/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONPATH=/opt/mulligan/site:/opt/site
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 TZ=UTC
export PGHOST=/opt/db PGUSER=suite PGPORT=5432
export TORTOISE_TEST_MODULES=tests.testmodels
export TORTOISE_TEST_DB='asyncpg://suite@:5432/test_{}?host=/opt/db'
python3.13 /opt/work/db.py >/tmp/db-start 2>&1 || {
    echo failed >/tmp/collection-failed
    exec sleep 3600
}
"""


def launcher(example, track=False):
    # The same offline dependency bundle as the large-suite measurements.
    # Pick up the new controller's own pytest and plugin before /opt/site.
    if example:
        args = ""
        boot = ENV + "export PGDATABASE=planted\ncd /opt/mulligan/tests"
    else:
        args = "-p pytest_asyncio.plugin --ignore=tests/benchmarks tests "
        boot = ENV + "cd /opt/orm"
    if track:
        args = "-p model_slot " + args
        boot = "cp /opt/mulligan/tests/model_slot.py /opt/mulligan/site/\n" + boot
    return START.replace("cd /opt/mulligan/tests", boot).replace(
        "python3 -m pytest ", "python3.13 -m pytest " + args
    )


class Bundled(Worker):
    def __init__(self, bundle, example, track=False):
        super().__init__()
        self.bundle = bundle
        self.example = example
        self.track = track

    def _prepare(self, ident, agent, folder):
        self._run("machine", "wait", ident, "running")
        self._upload(ident, self.bundle, "/tmp/orm.tgz", "600")
        self._run(
            "machine",
            "exec",
            ident,
            "--",
            "tar",
            "xzf",
            "/tmp/orm.tgz",
            "--no-same-owner",
            "-C",
            "/",
        )
        (folder / "start").write_text(launcher(self.example, self.track))
        super()._prepare(ident, agent, folder)


def pairs(names, file):
    keys = (
        ("row", "setting", "joint")
        if file == "postgres"
        else (
            "class",
            "env",
            "cwd",
            "path",
            "module",
            "context",
            "file",
            "joint",
            "opaque",
            "wrong",
            "repair",
        )
    )
    for key in keys:
        tests = tuple(n for n in names if f"::test_{key}_" in n)
        assert len(tests) == (3 if key == "repair" else 2)
        yield key, tests, tests[-1]


def tortoise(names, case):
    def node(test, path="cli/test_cli"):
        [match] = [n for n in names if n == f"tests/{path}.py::test_{test}"]
        return match

    victim = node("init_creates_migrations_package")
    if case == "given":
        for tag, path, tests in (
            (
                "postgres",
                "backends/test_postgres",
                ("explain_option_false", "schema", "explain_format_text"),
            ),
            (
                "asyncpg",
                "test_query_api",
                (
                    "rows_affected_select_asyncpg",
                    "execute_pypika_empty_result",
                    "rows_affected_update",
                ),
            ),
        ):
            group = tuple(node(t, path) for t in tests)
            yield tag, group, group[-1]
        return
    if case == "seed":
        yield "17", tuple(names[i - 1] for i in shuffled(names, "17")), victim
        return
    for key in ("migrate_accepts_dotted_target", "makemigrations_writes_file"):
        yield key, (node(key), victim), victim
    cli = tuple(n for n in names if n.startswith("tests/cli/test_cli.py::"))
    # Every test in the file. Both competing initializers run before the victim.
    order = (
        node("makemigrations_writes_file"),
        node("migrate_accepts_dotted_target"),
        victim,
    )
    yield "file", order + tuple(n for n in cli if n not in order), victim
    for tag, keys in (
        ("postgres", ("explain_option_false", "schema", "explain_format_text")),
        (
            "query",
            (
                "rows_affected_select_sqlite",
                "execute_pypika_empty_result",
                "rows_affected_update",
            ),
        ),
    ):
        path = "backends/test_postgres" if tag == "postgres" else "test_query_api"
        tests = tuple(node(key, path) for key in keys)
        yield tag, tests, tests[-1]


def emit(**kwargs):
    print(json.dumps(kwargs, separators=(",", ":")), flush=True)


def execute(case, agent, bundle, stack):
    assert case in ("leftovers", "postgres", "tortoise", "seed", "given")
    ordinary = case == "leftovers"
    example = case == "postgres"
    track = case == "given"
    worker = Worker() if ordinary else Bundled(Path(bundle), example, track)
    image = PYTHON if ordinary else ALPINE
    directory = ROOT / "examples" / (case if ordinary or example else "leaky-suite")
    if not (ordinary or example):
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        if track:
            adapter = Path(__file__).with_name("model_slot.py")
            (directory / adapter.name).write_bytes(adapter.read_bytes())
    files = {"leftovers": ["note.txt"], "postgres": ["price.txt"]}.get(case, [])
    with worker.session(image, directory, Path(agent), verify_every=20) as (
        suite,
        names,
    ):
        if not files:
            reference = ROOT / "evidence/phase-6/logs/suite/names.json"
            assert list(names) == json.loads(reference.read_text())
        collection = json.dumps(names, separators=(",", ":")).encode()
        emit(
            case=case,
            collection=names if files else None,
            size=len(names),
            digest=hashlib.sha256(collection).hexdigest(),
            verify_every=20,
        )
        orders = pairs(names, case) if files else tortoise(names, case)
        for label, order, victim in orders:
            start = suite.jobs
            if track:
                answer = suite.explain_after(order[:1], victim, order[1:])
            else:
                answer = suite.explain(victim, order, files=files)
            emit(
                label=label,
                order=[suite._index[n] for n in order],
                victim=victim,
                start=start,
                end=suite.jobs,
                proof=asdict(answer),
            )
    emit(retired=True)


if __name__ == "__main__":
    with ExitStack() as stack:
        execute(*sys.argv[1:], stack=stack)
