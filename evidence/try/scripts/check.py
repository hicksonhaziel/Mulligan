"""Check every hosted run against its log, and the receipts of those that passed."""

import re
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOGS = HERE / "logs"
RUNS = HERE / "runs"
SHOP = HERE.parents[0] / "causes/scripts/check.py"

# In the order they started. What ended each run, by a line of its own log.
ENDS = {
    "clock": "the processor reads back as marked: XSAVE byte 0x200: expected 0x2, read 0x0",
    "host log": "added-warnings 3 lines",
    "one register": "added-warnings 1 lines",
    "our receipt check": "AssertionError",
    "guest log": "added-warnings 0 lines",
    "a count": "host kernel warned: kvm_pr_unimpl_wrmsr: N callbacks suppressed",
    "passed": "Audited shop",
}
LATER = (
    (53035745015, "AMD EPYC 9V45", "clock"),
    (53036743761, "INTEL(R) XEON(R) PLATINUM 8573C", "passed"),
    (53036754793, "AMD EPYC 9V45", "host log"),
    (53036766789, "INTEL(R) XEON(R) PLATINUM 8573C", "passed"),
    (53040327075, "AMD EPYC 7763", "host log"),
    (53040336687, "Intel(R) Xeon(R) 6973P-C", "passed"),
    (53043418979, "Intel(R) Xeon(R) 6973P-C", "our receipt check"),
    (53043424347, "AMD EPYC 9V74", "one register"),
    (53043430534, "AMD EPYC 7763", "one register"),
    (53043435809, "AMD EPYC 9V74", "one register"),
    (53045293204, "AMD EPYC 9V74", "guest log"),
    (53045300465, "AMD EPYC 9V74", "guest log"),
    (53045306523, "AMD EPYC 7763", "guest log"),
    (53045312281, "AMD EPYC 9V74", "guest log"),
    (53046787411, "AMD EPYC 7763", "a count"),
    (53046793044, "AMD EPYC 9V45", "a count"),
    (53046799174, "AMD EPYC 9V45", "a count"),
    (53046806399, "AMD EPYC 9V74", "a count"),
    (53047945346, "INTEL(R) XEON(R) PLATINUM 8573C", "passed"),
    (53047951054, "AMD EPYC 9V74", "passed"),
    (53047956416, "AMD EPYC 7763", "passed"),
    (53047962416, "AMD EPYC 9V45", "passed"),
    (53048998841, "AMD EPYC 7763", "passed"),
    (53049004221, "AMD EPYC 9V74", "passed"),
)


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


def later():
    shop = runpy.run_path(str(SHOP))["shop"]
    count = 0
    for number, processor, end in LATER:
        log = (RUNS / f"{number}.log").read_text()
        assert f"model name\t: {processor}" in log and "Current clock tsc" in log
        assert ENDS[end] in log, (number, end)
        passed = end == "passed"
        assert passed == ("Process completed with exit code" not in log), number
        assert passed == (RUNS / str(number)).is_dir() == (ENDS["passed"] in log)
        if end != "clock":
            # The two original programs came back, whatever the verdict.
            assert log.count("the original build is back") == 1
            for name in ("worker", "vmm"):
                assert log.count(f"/usr/local/bin/virtax-{name}: OK") == 1
        if end in ("host log", "one register", "guest log"):
            # The suite had answered. Only the audit stopped the run.
            assert "The control audit stopped with status 1" in log
            assert "live-returns 1 lines" in log and "error 0 lines" in log
        if end == "a count":
            assert "Audited control" in log and "error 0 lines" in log
        print(f"{number}  {processor}  {end}")
        if passed:
            count += 1
            shop(RUNS / str(number) / "control")
            shop(RUNS / str(number) / "shop")
    print(f"{count} full runs, {65 * count} returns, one answer")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep assertions")
    failure()
    later()
