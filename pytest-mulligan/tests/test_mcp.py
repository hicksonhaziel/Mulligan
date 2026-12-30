"""Exercise the real SDK on a pipe to a second Python process."""

import asyncio
import json
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from mulligan import bridge, review
from mulligan.__main__ import arguments
from mulligan.errors import MachineLost
from mulligan.review import Review

mcp = pytest.importorskip("mcp")
SHOP = Path(__file__).resolve().parents[2] / "examples/leaky-suite"


def server(root, *options):
    process = mcp.StdioServerParameters(
        command=sys.executable,
        args=["-m", "mulligan.bridge", "local", str(root), *map(str, options)],
    )
    return mcp.Client(process, read_timeout_seconds=120)


async def ask(client, name, error=False, **arguments):
    reply = await client.call_tool(name, arguments)
    assert reply.is_error is error, reply.content
    data = reply.structured_content
    assert json.loads(reply.content[0].text) == data
    return data


def test_official_client_rejects_a_regression_and_keeps_one_session(tmp_path):
    record = tmp_path / "receipts"
    original = (SHOP / "test_shop.py").read_bytes()

    async def compare():
        async with server(SHOP, "--record", record) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == {
                "run_suite",
                "explain_failure",
                "list_changes",
                "try_patch",
                "finish",
            }
            for tool in tools:
                schema = tool.input_schema
                assert schema["additionalProperties"] is False
                assert set(schema["properties"]) <= {"test", "mode", "value"}
                assert "report" in tool.output_schema["required"]
            await ask(client, "explain_failure", True, test=3)
            await ask(client, "run_suite", True, directory="somewhere")
            first = await ask(client, "run_suite")
            assert first["backend"] == "process"
            assert first["status"] == "failures" and first["jobs"] == 2
            assert first["report"]["failed"] == 1 and first["report"]["ran"] == 3
            (failure,) = first["report"]["did_not_fail_alone"]
            number = failure["test"]
            assert number == 3 and failure["label"].endswith("::test_receipt")
            for invalid in (1, 0, -1, 4, True, 3.0, "3", None):
                await ask(client, "explain_failure", True, test=invalid)
            await ask(client, "list_changes", True, test=number)
            await ask(client, "try_patch", True, test=number, mode="restore")
            proof = await ask(client, "explain_failure", test=number)
            assert proof["status"] == "proved"
            assert proof["report"]["before"] == [
                {"test": 2, "label": "test_shop.py::test_sale"}
            ]
            assert proof["report"]["checks"] == dict.fromkeys(
                ("alone", "after", "undo", "replay"), 5
            )
            facts = await ask(client, "list_changes", test=number)
            assert facts["jobs"] == proof["jobs"]
            assert facts["report"]["proved"] == [
                {
                    "kind": "global",
                    "target": 'test_shop.prices["tea"]',
                    "before": "3",
                    "after": "2",
                }
            ]
            for args in (
                {"mode": "restore", "value": 3},
                {"mode": "replace"},
                {"mode": "append", "value": True},
                {"mode": "append", "value": 1_000_000_000},
                {"mode": "replace", "value": "3"},
                {"mode": "another"},
                {"mode": "restore", "filename": "other.py"},
                {"mode": "restore", "source": "untrusted text"},
            ):
                await ask(client, "try_patch", True, test=number, **args)
            baseline = proof["jobs"]
            for mode, value, verdict, fixed, peers in (
                ("replace", 3, "rejected", 5, [2]),
                ("append", 4, "rejected", 0, []),
                ("restore", None, "passed", 5, []),
            ):
                data = await ask(
                    client, "try_patch", test=number, mode=mode, value=value
                )
                assert data["status"] == verdict
                edit = data["report"]
                assert edit["fixed"] == fixed and edit["pairs"] == 5
                assert [r["test"] for r in edit["regressions"]] == peers
                assert edit["other_changes"] == len(peers)
                assert "diff" not in edit
                baseline += 10
                assert data["jobs"] == baseline
            again = await ask(client, "run_suite")
            assert again["report"] == first["report"]
            assert again["jobs"] == baseline + 2
            await ask(client, "try_patch", True, test=number, mode="restore")
            done = await ask(client, "finish")
            assert done["status"] == "closed" and again["jobs"] == done["jobs"]
            await ask(client, "run_suite", True)

    asyncio.run(compare())
    assert (SHOP / "test_shop.py").read_bytes() == original
    assert stat.S_IMODE(record.stat().st_mode) == 0o600
    rows = [json.loads(line) for line in record.read_text().splitlines()]
    assert len(rows) == 8
    assert len({row["answer"]["batch"] for row in rows}) == 1
    assert len({row["answer"]["order"] for row in rows}) == 1
    assert all(len(row["trials"]) == 10 for row in rows[3:6])
    assert "diff" not in record.read_text()


def test_suite_output_does_not_share_the_protocol(tmp_path):
    (tmp_path / "test_example.py").write_text("""import sys
print("PRIVATE COLLECTION OUTPUT")

def test_broken():
    print("PRIVATE TEST OUTPUT", file=sys.stderr)
    assert False, "PRIVATE TEST MESSAGE"
""")

    async def check():
        async with server(tmp_path) as client:
            run = await ask(client, "run_suite")
            assert run["report"]["also_failed_alone"][0]["test"] == 1
            answer = await ask(client, "explain_failure", test=1)
            assert answer["status"] == "unknown"
            denied = await ask(client, "try_patch", True, test=1, mode="restore")
            assert "PRIVATE" not in json.dumps([run, answer, denied])
            # No finish. A normal end of the pipe must close this session.

    asyncio.run(check())


def test_explicit_patch_and_custom_order(tmp_path):
    order = tmp_path / "order"
    order.write_text(
        json.dumps(["test_shop.py::test_sale", "test_shop.py::test_receipt"])
    )

    async def check():
        async with server(SHOP, "--include-patch", "--order", order) as client:
            run = await ask(client, "run_suite")
            assert run["report"]["did_not_fail_alone"][0]["test"] == 2
            await ask(client, "explain_failure", test=2)
            data = await ask(client, "try_patch", test=2, mode="restore")
            assert data["status"] == "passed"
            assert "+    finally:" in data["report"]["diff"]
            await ask(client, "finish")

    asyncio.run(check())


def test_ambiguous_exit_never_reports_closed(monkeypatch):
    from mcp.types import CallToolRequestParams

    from mulligan.local import local
    from mulligan.mcp_tools import dispatch

    events = []

    @contextmanager
    def owner(_):
        with local(SHOP) as work:
            events.append("opened")
            try:
                yield work
            finally:
                events.append("closed")
        raise MachineLost("PRIVATE WORKER ERROR")

    monkeypatch.setattr(review, "prepare", owner)
    state = Review(arguments(bridge=True).parse_args(["local", str(SHOP)]), None)

    def call(name):
        return dispatch(state, CallToolRequestParams(name=name))

    assert not call("run_suite").is_error
    assert not call("run_suite").is_error
    error = call("finish")
    assert error.is_error and "PRIVATE" not in str(error)
    assert state.failed and call("run_suite").is_error
    assert events == ["opened", "closed"]


def test_record_is_exclusive_and_outside_the_suite(tmp_path):
    record = tmp_path / "private.jsonl"
    record.write_text("keep")
    assert bridge.main(["local", str(SHOP), "--record", str(record)]) == 2
    assert record.read_text() == "keep"
    assert (
        bridge.main(["local", str(tmp_path), "--record", str(tmp_path / "extra")]) == 2
    )
    assert not (tmp_path / "extra").exists()
