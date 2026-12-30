"""The client against the real runner and agent.

`--offline` puts a process fork where the machine would be, so no return of
a machine is tested here. Set MULLIGAN_BIN to the built programs.
"""

import os

import pytest

from mulligan.engine import LIMIT, Engine
from mulligan.errors import MachineLost

BIN = os.environ.get("MULLIGAN_BIN")
pytestmark = pytest.mark.skipif(not BIN, reason="MULLIGAN_BIN is not set")


def offline(script, timeout=10):
    transport = ["--offline", f"{BIN}/mulligan-agent"]
    command = ["/bin/sh", "-c", script, "job", "{test}"]
    return Engine(f"{BIN}/mulligan-host", transport, command, timeout)


def test_answers_in_order_with_exact_bytes():
    texts = ["a", "héé", "three words here", "' \" $x `"]
    with offline('printf "%s" "$1"; exit "${#1}"') as jobs:
        replies = [jobs.request(text) for text in texts]
    assert [reply.output.decode() for reply in replies] == texts
    assert replies[0].outcome == "exit-1"


def test_keeps_the_tail_of_a_long_output():
    with offline('head -c 300000 /dev/zero | tr "\\0" x; printf end') as jobs:
        reply = jobs.request("1")
    assert (reply.outcome, reply.omitted) == ("pass", 300003 - LIMIT)
    assert len(reply.output) == LIMIT and reply.output.endswith(b"xend")


def test_a_signal_and_a_timeout_are_results():
    script = "case $1 in kill) kill -9 $$;; hang) echo half; sleep 60;; esac; echo ok"
    with offline(script, timeout=1) as jobs:
        replies = [jobs.request(text) for text in ("kill", "hang", "fine")]
    assert [r.outcome for r in replies] == ["signal-9", "timeout", "pass"]
    assert replies[1].output == b"half\n"


def test_a_refused_run_says_why():
    with (
        pytest.raises(MachineLost, match=r"timeout of 1\.\.3600 seconds"),
        offline("true", timeout=9999) as jobs,
    ):
        jobs.request("1")
