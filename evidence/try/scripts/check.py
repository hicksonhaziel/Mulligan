"""Match the recorded failure with the offline regression and the worker trace."""

import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOGS = HERE / "logs"


def actions(path):
    return re.findall(r"^.*Z   vx (.+)$", path.read_text(), flags=re.MULTILINE)


def steps(name):
    return (LOGS / f"{name}-hosted-steps.txt").read_text().splitlines()


def failure():
    pilot = (LOGS / "pilot-clock.log").read_text()
    assert "Current clock tsc" in pilot and "LACKING" not in pilot
    assert "test result: ok. 1 passed; 0 failed; 0 ignored;" in pilot
    for worker in ("worker1.log", "worker2.log", "worker3.log"):
        env = (LOGS / worker).read_text()
        assert "Processors 2" in env and "Current clock tsc" in env
        assert "1 passed; 0 failed; 0 ignored;" in env and "LACKING" not in env
    first = (LOGS / "hosted-failure1.log").read_text()
    assert "Running shop" in first and "the original build is back" in first
    assert "Process completed with exit code 1" in first
    second = LOGS / "hosted-failure2-excerpt.log"
    message = second.read_text()
    for line in (
        "Running control",
        "Completed CLI calls 16",
        "guest-errors 0 lines",
        "machine changed",
        "disk changed",
        "settings unchanged",
        "Error: memory inventory differs",
        "stop every machine on this server first",
    ):
        assert message.count(line) == 1
    old, new = steps("red"), steps("green")
    assert len(old) == 16 and actions(second) == old
    assert old[-5:] == [
        "machine start 0",
        "machine exec 0",
        "machine get 0",
        "disk get 0",
        "disk remove 4",
    ]
    assert new == [
        *old[:-2],
        "machine stop 0",
        "machine remove 0",
        "disk get 0",
        "disk remove 0",
    ]
    third = LOGS / "hosted-failure3.log"
    assert actions(third) == new
    message = third.read_text()
    for line in (
        "Running control",
        "Completed CLI calls 18",
        "result.jsonl 0 lines",
        "live-returns 0 lines",
        "added-warnings 0 lines",
        "command mentions end of stream",
        "VMM error mentions the local run ended",
        "VMM error mentions checking processor",
        "machine unchanged",
        "disk unchanged",
        "settings unchanged",
        "Suite command exit 2",
        "the original build is back",
        "/usr/local/bin/virtax-worker: OK",
        "/usr/local/bin/virtax-vmm: OK",
        "Process completed with exit code 1",
    ):
        assert message.count(line) == 1, line
    assert "Audited" not in message and "Running shop" not in message
    print("Clock pilot passed. The first two hosted demos failed.")
    print(
        "Stand-in reproduced all 16 actions and codes. New trace retired machine then disk."
    )
    print("Third demo stopped at processor verification. No confirmed return.")
    print(
        "All 18 CLI calls match. Inventory unchanged. Release worker and VMM restored."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep assertions")
    failure()
