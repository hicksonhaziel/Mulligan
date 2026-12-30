"""Run a trusted pytest tree in a disposable guest on the local worker."""

import argparse
import json
import os
import signal
import sys
from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import asdict
from pathlib import Path
from types import FrameType
from typing import Any

from mulligan.errors import MulliganError
from mulligan.local import local
from mulligan.proof import REPETITIONS, prove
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


def selected(
    suite: Suite, names: tuple[str, ...], args: argparse.Namespace
) -> tuple[str, ...]:
    return (
        suite.shuffled(args.seed)
        if args.seed is not None
        else _order(args.order, names)
    )


def _report(
    suite: Suite, names: tuple[str, ...], args: argparse.Namespace
) -> dict[str, Any]:
    order = selected(suite, names, args)
    if args.why and args.why not in order:
        raise ValueError("the requested test is missing from the order")
    triage = suite.triage(order)
    targets = (args.why,) if args.why else triage.leaks
    findings = {name: suite.why(name, order) for name in targets}
    proofs = {}
    if args.prove or args.file:
        for name, finding in findings.items():
            proofs[name] = asdict(prove(suite, name, order, finding, args.file))
    return {
        **asdict(triage),
        **({"seed": args.seed} if args.seed is not None else {}),
        "jobs": suite.jobs,
        "why": {name: asdict(finding) for name, finding in findings.items()},
        "proof": proofs,
    }


def _show(report: dict[str, Any]) -> None:
    failed = len(report["steady"]) + len(report["leaks"])
    if "seed" in report:
        print(f"Shuffle seed {report['seed']}")
    unit = "test" if report["ran"] == 1 else "tests"
    if report["backend"] == "process":
        print("Process control. External state is shared.")
    print(f"{report['ran']} {unit}, {failed} failed in order")
    for test in report["steady"]:
        print(f"  fails alone too  {test}")
    for test in report["leaks"]:
        print(f"  no failure alone  {test}")
    for test, finding in report["why"].items():
        print(f"{test}  {finding['reason']}")
        for name in finding["before"]:
            print(f"  after  {name}")

        if test in report["proof"]:
            _explain(report["proof"][test])


def _explain(proof: dict[str, Any]) -> None:
    if proof["verdict"] == "unknown":
        print(f"  cause unknown  {proof['reason']}")
        for reason in proof["limits"]:
            print(f"    {reason}")
        return
    for c in proof["changes"]:
        effect = (
            f"{c['before']} -> {c['after']}" if c["before"] != c["after"] else "changed"
        )
        print(f"  {c['target']}  {effect}")
    for group in proof["aliases"]:
        print("  shared write observed through " + ", ".join(group))
    counts = proof["checks"]
    for label, stage in (
        ("alone passes", "alone"),
        ("after fails", "after"),
        ("undo passes", "undo"),
        ("replay fails the same way", "replay"),
    ):
        print(f"  {label}  {counts[stage]}/{REPETITIONS}")
    repair = proof["repair"]
    print(f"  restore after {repair['after']}  {repair['verdict']} in full order")
    for name in repair["earlier"]:
        print(f"    changed before cleanup  {name}")
    for name in repair["regressions"]:
        print(f"    changed verdict  {name}")
    if repair["reason"]:
        print(f"    {repair['reason']}")


def _interrupt(_number: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def arguments(*, bridge: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mulligan-mcp" if bridge else "mulligan")
    commands = parser.add_subparsers(required=True, dest="command")
    run = commands.add_parser("run", help="create a guest, test, explain and retire it")
    run.add_argument(
        "image", help="trusted Python 3.11+ image with project dependencies"
    )
    run.add_argument(
        "--agent", type=Path, default=os.environ.get("MULLIGAN_AGENT", "mulligan-agent")
    )
    run.add_argument(
        "--verify-every",
        type=int,
        metavar="N",
        help="compare all guest RAM on every Nth return",
    )
    process = commands.add_parser("local", help="process control for trusted tests")
    for cmd in (run, process):
        cmd.add_argument(
            "directory", type=Path, help="directory of trusted pytest tests"
        )
        cmd.add_argument(
            "--timeout",
            type=int,
            default=60 if cmd is process else 1200,
            help="seconds per trial",
        )
        selection = cmd.add_mutually_exclusive_group()
        selection.add_argument(
            "--order", type=Path, help="JSON list of node IDs in order"
        )
        selection.add_argument(
            "--seed", type=int, help="shuffle all tests with this seed"
        )
        cmd.add_argument(
            "--file",
            type=str,
            action="append",
            default=[],
            help="watch a relative file (repeatable)",
        )
        if bridge:
            cmd.add_argument(
                "--include-patch", action="store_true", help="return source context"
            )
            cmd.add_argument(
                "--record", type=Path, help="new private JSONL file for full receipts"
            )
            continue
        cmd.add_argument("--why", metavar="NODE", help="explain only this test")
        cmd.add_argument(
            "--prove",
            action="store_true",
            help="test undo, clean replay and a full-order repair",
        )
        cmd.add_argument("--json", action="store_true", help="print one JSON report")
    return parser


def prepare(
    args: argparse.Namespace,
) -> AbstractContextManager[tuple[Suite, tuple[str, ...]]]:
    if args.command == "local":
        return local(args.directory, args.timeout)
    return Worker().session(
        args.image,
        args.directory,
        args.agent,
        args.timeout,
        verify_every=args.verify_every,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments().parse_args(argv)
    # A command started by a non-interactive shell may inherit SIG_IGN.
    interrupts = signal.signal(signal.SIGINT, _interrupt)
    termination = signal.signal(signal.SIGTERM, _interrupt)
    try:
        is_local = args.command == "local"
        with prepare(args) as (suite, names):
            report = _report(suite, names, args)
            report["backend"] = "process" if is_local else "virtax"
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
