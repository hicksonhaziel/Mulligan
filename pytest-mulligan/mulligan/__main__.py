"""Run a trusted pytest tree in a disposable guest on the local worker."""

import argparse
import json
import os
import signal
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from types import FrameType
from typing import Any

from mulligan.errors import MulliganError
from mulligan.suite import Suite
from mulligan.worker import Worker


def _order(path: Path | None, names: tuple[str, ...]) -> tuple[str, ...]:
    if path is None:
        return names
    tests = json.loads(path.read_text())
    if (
        not isinstance(tests, list)
        or not tests
        or not all(isinstance(t, str) for t in tests)
        or len(set(tests)) != len(tests)
        or not set(tests) <= set(names)
    ):
        raise ValueError("expected a nonempty order of distinct collected node IDs")
    return tuple(tests)


def _report(
    suite: Suite, names: tuple[str, ...], args: argparse.Namespace
) -> dict[str, Any]:
    order = _order(args.order, names)
    if args.why and args.why not in order:
        raise ValueError("the requested test is missing from the order")
    triage = suite.triage(order)
    targets = (args.why,) if args.why else triage.leaks
    return {
        **asdict(triage),
        "why": {test: asdict(suite.why(test, order)) for test in targets},
    }


def _show(report: dict[str, Any]) -> None:
    failed = len(report["steady"]) + len(report["leaks"])
    unit = "test" if report["ran"] == 1 else "tests"
    print(f"{report['ran']} {unit}, {failed} failed in order")
    for test in report["steady"]:
        print(f"  fails alone too  {test}")
    for test in report["leaks"]:
        print(f"  no failure alone  {test}")
    for test, finding in report["why"].items():
        print(f"{test}  {finding['reason']}")
        for name in finding["before"]:
            print(f"  after  {name}")


def _interrupt(_number: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mulligan")
    commands = parser.add_subparsers(required=True)
    run = commands.add_parser("run", help="create a guest, test, explain and retire it")
    run.add_argument(
        "image", help="trusted Python 3.11+ image with project dependencies"
    )
    run.add_argument("directory", type=Path, help="directory of trusted pytest tests")
    run.add_argument(
        "--agent", type=Path, default=os.environ.get("MULLIGAN_AGENT", "mulligan-agent")
    )
    run.add_argument("--timeout", type=int, default=1200, help="seconds per trial")
    run.add_argument("--order", type=Path, help="JSON list of node IDs in order")
    run.add_argument("--why", metavar="NODE", help="explain only this test")
    run.add_argument("--json", action="store_true", help="print one JSON report")
    args = parser.parse_args(argv)
    # A command started by a non-interactive shell may inherit SIG_IGN.
    interrupts = signal.signal(signal.SIGINT, _interrupt)
    termination = signal.signal(signal.SIGTERM, _interrupt)
    try:
        with Worker().session(args.image, args.directory, args.agent, args.timeout) as (
            suite,
            names,
        ):
            report = _report(suite, names, args)
    except KeyboardInterrupt:
        print("mulligan interrupted", file=sys.stderr)
        return 130
    except (OSError, ValueError, MulliganError) as exc:
        print(f"mulligan: {exc}", file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, termination)
        signal.signal(signal.SIGINT, interrupts)
    # Only publish after unmark, session teardown and resource retirement.
    if args.json:
        print(json.dumps(report))
    else:
        _show(report)
    return int(bool(report["leaks"] or report["steady"]))


if __name__ == "__main__":
    sys.exit(main())
