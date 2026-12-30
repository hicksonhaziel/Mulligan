"""Ask the actual server about three repairs. Uses no model or network API."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SHOP = Path(__file__).resolve().parents[1] / "leaky-suite"


def server(args):
    options = ["local", str(SHOP)]
    env = {}
    if args.agent:
        options = [
            "run",
            "docker.io/library/python:3.12-slim",
            str(SHOP),
            "--agent",
            str(args.agent),
            "--verify-every",
            "10",
        ]
        # Only the operator's server needs the local CLI configuration.
        # The final three variables are for an instrumented lab run.
        for key in ("VIRTAX_API", "VIRTAX_API_KEY", "PYTHONPATH", "CAPTURE", "REAL_VX"):
            if key in os.environ:
                env[key] = os.environ[key]
    if args.record:
        options.extend(["--record", str(args.record)])
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "mulligan.bridge", *options, "--include-patch"],
        env=env,
    )


async def try_shop(args):
    batch = None

    async def ask(tool, **parameters):
        nonlocal batch
        result = await client.call_tool(tool, parameters)
        if result.is_error or result.structured_content is None:
            raise RuntimeError(f"{tool} did not return a complete answer")
        data = result.structured_content
        if args.json:
            print(
                json.dumps({"tool": tool, "arguments": parameters, **data}), flush=True
            )
        current = data["batch"], data["order"]
        if batch is not None and batch != current:
            raise RuntimeError("session or order changed")
        batch = current
        return data

    async with Client(server(args), read_timeout_seconds=600) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        if tools != {
            "run_suite",
            "explain_failure",
            "list_changes",
            "try_patch",
            "finish",
        }:
            raise RuntimeError("unexpected tool list")
        try:
            initial = await ask("run_suite")
            (victim,) = initial["report"]["did_not_fail_alone"]
            number = victim["test"]
            proof = await ask("explain_failure", test=number)
            facts = await ask("list_changes", test=number)
            if proof["status"] != "proved" or facts["jobs"] != proof["jobs"]:
                raise RuntimeError("no confirmed explanation")
            (cause,) = facts["report"]["proved"]
            (before,) = proof["report"]["before"]
            old, changed = int(cause["before"]), int(cause["after"])
            # Replace the calculation, overcompensate at the end, then
            # put back exactly what was there, even if an assertion fails.
            alternatives = [
                ("replace", old),
                ("append", old + (old - changed)),
                ("restore", None),
            ]
            edits = []
            for mode, value in alternatives:
                choice = {"mode": mode}
                if value is not None:
                    choice["value"] = value
                edits.append(await ask("try_patch", test=number, **choice))
            again = await ask("run_suite")
            if again["report"] != initial["report"]:
                raise RuntimeError("the original outcome changed")
        finally:
            done = await ask("finish")
        if done["status"] != "closed":
            raise RuntimeError("unconfirmed cleanup")
    if args.json:
        return
    print(
        f"{initial['backend']}   {initial['report']['ran']} tests   {done['jobs']} trials"
    )
    print(f"{victim['label']} failed after {before['label']}")
    print(f"{cause['target']}  {old} -> {changed}")
    counts = proof["report"]["checks"]
    print(
        f"Undo passed {counts['undo']} times. Replay reproduced the failure {counts['replay']} times."
    )
    for response in edits:
        row = response["report"]
        proposal = row["mode"] + (
            "" if row["value"] is None else " " + str(row["value"])
        )
        print(
            f"{proposal:10} {row['fixed']}/{row['pairs']} receipts passed   {response['status']:9}  {row['reason']}"
        )
        for change in row["regressions"]:
            print(f"           changed verdict for {change['label']}")
    print("The original failure still reproduces. Session closed.")
    for response in edits:
        if response["status"] == "passed":
            print()
            print(response["report"]["diff"], end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", action="store_true", help="trusted process control")
    mode.add_argument(
        "--agent", type=Path, help="built guest agent on the installed worker"
    )
    parser.add_argument("--record", type=Path, help="new file for all receipts")
    parser.add_argument("--json", action="store_true", help="stream structured answers")
    asyncio.run(try_shop(parser.parse_args()))
