"""The guest half of a VM trial. The listener and setup belong to the mark."""

import json
import os
import socket

import pytest
from _pytest.runner import runtestprotocol


def run(session, indices, last=False):
    if not indices or any(
        type(n) is not int or not 1 <= n <= len(session.items) for n in indices
    ):
        raise pytest.UsageError("invalid trial indices")
    items = [session.items[n - 1] for n in indices]
    result = []
    output = bytearray()
    for n, item, following in zip(indices, items, items[1:] + [session]):
        reports = runtestprotocol(item, nextitem=following)
        if [r.when for r in reports] not in (
            ["setup", "call", "teardown"],
            ["setup", "teardown"],
        ) or any(r.nodeid != item.nodeid for r in reports):
            raise pytest.UsageError("invalid pytest report")
        bad = next((r for r in reports if r.failed), None)
        status = (
            ("error" if bad.when != "call" else "failed")
            if bad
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
                "failure": bad.longreprtext[-2048:] if bad else "",
            }
        )
        if session.shouldfail or session.shouldstop:
            break
    # A long prefix would push its own verdicts out of the notebook. The
    # caller still checks that the final event belongs to the victim.
    if last:
        result = result[-1:]
    # The notebook keeps the tail. A missing or cut verdict is a failed
    # trial, even when a test intentionally produces more than 256 KiB.
    return output + b"\n" + json.dumps(result, separators=(",", ":")).encode()


def listen(session, path):
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        path.chmod(0o600)
        server.listen(1)
        path.with_suffix(".ready").write_text(
            json.dumps([it.nodeid for it in session.items])
        )
        conn, _ = server.accept()
        with conn:
            order = conn.makefile("rb").read(65536)
            if order == b"stop":
                conn.sendall(b"stopped")
                return True
            request = json.loads(order)
            os.environ["MULLIGAN_SCHEDULE"] = str(request.get("schedule", 0))
            conn.sendall(run(session, request["tests"], request.get("last") is True))
            # This execution is discarded on return. Teardown only runs
            # when the host ends the batch at the original listener.
            os._exit(0)
