"""Check reduced Tortoise ORM orders with one fresh Python per trial."""

import os
import subprocess
import sys
from pathlib import Path
from threading import Lock

from mulligan.why import Finding, why

REVISION = "a09273419a66e92aff1a98156e465b13536c4cb1"
CASES = (
    (
        "cli/test_cli",
        "init_creates_migrations_package",
        ("migrate_accepts_dotted_target",),
    ),
    ("backends/test_postgres", "explain_costs", ("explain_format_yaml", "schema")),
    (
        "test_query_api",
        "rows_affected_update",
        ("rows_affected_select_sqlite", "execute_pypika_empty_result"),
    ),
)


def check(root, module, target, triggers):
    name = f"tests/{module}.py::test_"
    victim = name + target
    prefix = tuple(name + trigger for trigger in triggers)
    calls = 0
    lock = Lock()

    def trial(before, last):
        nonlocal calls
        with lock:
            calls += 1
        order = (*before, last)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "no:randomly",
                "-p",
                "no:cacheprovider",
                "-vv",
                "--tb=no",
                *order,
            ],
            check=False,
            cwd=root,
            timeout=90,
            text=True,
            capture_output=True,
            env=dict(
                os.environ,
                TORTOISE_TEST_MODULES="tests.testmodels",
                PYTHONDONTWRITEBYTECODE="1",
            ),
        )
        # A skipped fixture can still change state. In the third order
        # pytest reports a setup error, not an assertion failure.
        events = []
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in order:
                events.append((parts[0], parts[1]))
        expected = [
            (
                node,
                "SKIPPED"
                if node.endswith("::test_rows_affected_select_sqlite")
                else "PASSED",
            )
            for node in before
        ]
        if result.returncode == 0 and events == [*expected, (last, "PASSED")]:
            return False
        outcome, signature = {
            "init_creates_migrations_package": (
                "FAILED",
                "AssertionError: assert False",
            ),
            "explain_costs": (
                "FAILED",
                "ConfigurationError: default_connection for the model",
            ),
            "rows_affected_update": (
                "ERROR",
                "ConfigurationError: Unable to get db settings for alias 'default'",
            ),
        }[target]
        if (
            result.returncode == 1
            and events == [*expected, (last, outcome)]
            and signature in result.stdout
        ):
            return True
        raise RuntimeError(result.stdout[-800:] + result.stderr[-400:])

    found = why(victim, prefix, trial)
    assert found == Finding("reproduced", prefix), found
    print(victim, found.reason, "trials", calls, flush=True)
    for node in prefix:
        print("requires", node, flush=True)
    if len(prefix) == 2:
        for half in prefix:
            assert not trial((half,), victim)
        print("both single omissions pass", flush=True)


if __name__ == "__main__":
    checkout = Path(os.environ["SUITE"])
    assert os.environ["TORTOISE_TEST_DB"].startswith("asyncpg://")
    assert (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=checkout, text=True
        ).strip()
        == REVISION
    )
    for case in CASES:
        check(checkout, *case)
