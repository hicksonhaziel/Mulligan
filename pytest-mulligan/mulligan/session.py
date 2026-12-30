"""The guest half of a VM trial. The listener and setup belong to the mark."""

import json
import os
import socket
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from _pytest.runner import runtestprotocol

if TYPE_CHECKING:
    from mulligan.probe import Probe


def run(
    session: pytest.Session,
    indices: Sequence[int],
    last: bool = False,
    bad: bool = False,
    probe: "Probe | None" = None,
) -> bytes:
    if not indices or any(
        type(n) is not int or not 1 <= n <= len(session.items) for n in indices
    ):
        raise pytest.UsageError("invalid trial indices")
    items = [session.items[n - 1] for n in indices]
    result: list[dict[str, Any]] = []
    output = bytearray()
    # The session as the last "next item" keeps the session fixtures set up.
    after: list[Any] = [*items[1:], session]
    for n, item, following in zip(indices, items, after, strict=True):
        if probe is not None:
            probe.boundary()
        reports = runtestprotocol(item, nextitem=following)
        if [r.when for r in reports] not in (
            ["setup", "call", "teardown"],
            ["setup", "teardown"],
        ) or any(r.nodeid != item.nodeid for r in reports):
            raise pytest.UsageError("invalid pytest report")
        if probe is not None:
            probe.report(n, item.nodeid, reports)
            if session.shouldfail or session.shouldstop:
                break
            continue
        broken = next((r for r in reports if r.failed), None)
        status = (
            ("error" if broken.when != "call" else "failed")
            if broken
            else ("skipped" if any(r.skipped for r in reports) else "passed")
        )
        printed = reports[-1].capstdout.encode()
        output.extend(printed)
        result.append(
            {
                "index": n,
                "nodeid": item.nodeid,
                "outcome": status,
                "stdout": len(printed),
                "failure": broken.longreprtext[-2048:] if broken else "",
            }
        )
        if session.shouldfail or session.shouldstop:
            break
    if probe is not None:
        return probe.finish()
    # A whole suite reports only what went wrong, and how much it ran.
    if bad:
        found = [
            {**event, "failure": event["failure"][-300:]}
            for event in result
            if event["outcome"] in ("failed", "error")
        ]
        text = json.dumps({"ran": len(result), "bad": found}, separators=(",", ":"))
        return b"\n" + text.encode()
    # A long prefix would push its own verdicts out of the notebook. The
    # caller still checks that the final event belongs to the victim.
    if last:
        result = result[-1:]
    # The notebook keeps the tail. A missing or cut verdict is a failed
    # trial, even when a test intentionally produces more than 256 KiB.
    return bytes(output) + b"\n" + json.dumps(result, separators=(",", ":")).encode()


def answer(session: pytest.Session, order: bytes) -> bytes:
    """Handle the same order in the process control and the guest."""
    request = json.loads(order)
    if isinstance(request["tests"], dict):
        from mulligan.orders import expand

        request["tests"] = expand(request["tests"], len(session.items))
    os.environ["MULLIGAN_SCHEDULE"] = str(request.get("schedule", 0))
    if "inspect" in request:
        from mulligan.probe import Probe
        from mulligan.value import Unavailable, digest

        spec = request["inspect"]
        try:
            if "review" in spec:
                from mulligan.recheck import trial

                return trial(session, request["tests"], spec)
            return run(session, request["tests"], probe=Probe(spec))
        except Unavailable as exc:
            return (
                b"\n"
                + json.dumps({"ticket": digest(spec), "refused": str(exc)}).encode()
            )
    return run(
        session,
        request["tests"],
        last=request.get("last") is True,
        bad=request.get("bad") is True,
    )


def listen(session: pytest.Session, path: Path) -> bool:
    with socket.socket(socket.AF_UNIX) as server:
        # Never open to other users, not even between bind and a chmod.
        before = os.umask(0o177)
        try:
            server.bind(str(path))
        finally:
            os.umask(before)
        server.listen(1)
        # A reader waits for this name, so it must appear with all its text.
        part = path.with_suffix(".part")
        part.write_text(json.dumps([it.nodeid for it in session.items]))
        part.rename(path.with_suffix(".ready"))
        conn, _ = server.accept()
        with conn:
            order = conn.makefile("rb").read(65536)
            if order == b"stop":
                conn.sendall(b"stopped")
                return True
            conn.sendall(answer(session, order))
            # This execution is discarded on return. Teardown only runs
            # when the host ends the batch at the original listener.
            os._exit(0)
