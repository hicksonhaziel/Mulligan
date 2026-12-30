"""The client against a stand-in for the control tool, with its faults."""

import subprocess
import sys
import time
from contextlib import nullcontext

import pytest

from mulligan.client import Machine
from mulligan.errors import MachineLost

TOOL = """#!{python}
import sys, time
fault = {fault!r}
if fault == "absent":
    sys.exit("no VMM holds that machine")
print("ready cpus=1 bytes=1 nets=0 boots=1", flush=True)
marked = False
for line in sys.stdin:
    verb = line.strip()
    with open({log!r}, "a") as log:
        log.write(verb + "\\n")
    if fault == "refuse-" + verb:
        sys.exit(verb + " refused: Lost")
    if fault == "hang-" + verb:
        time.sleep(60)
    if fault == "wrong-" + verb:
        verb = "mark"
    marked = verb != "unmark"
    print(verb, "ok released=7", flush=True)
if marked:
    sys.exit("controller closed with a live mark")
if fault == "stays":
    time.sleep(8)
if fault == "late":
    sys.exit("late failure")
"""


@pytest.fixture
def machine(tmp_path):
    def make(fault=""):
        tool, log = tmp_path / "rewind", tmp_path / "log"
        log.write_text("")
        text = TOOL.format(python=sys.executable, fault=fault, log=str(log))
        tool.write_text(text)
        tool.chmod(0o755)
        return Machine("mch_a", control=tool), lambda: log.read_text().split()

    return make


def test_marks_returns_and_unmarks(machine):
    vm, sent = machine()
    with vm.mark() as mark:
        assert [mark.rewind(), mark.rewind()] == [7, 7]
    assert sent() == ["mark", "rewind", "rewind", "unmark"]
    with pytest.raises(RuntimeError, match="throw the machine away"):
        mark.rewind()


@pytest.mark.parametrize(
    "fault, reason",
    [
        ("absent", "no VMM holds that machine"),
        ("refuse-mark", "mark refused"),
        ("refuse-rewind", "rewind refused"),
        ("wrong-rewind", "rewind failed"),
        ("hang-rewind", "no answer to rewind"),
        ("refuse-unmark", "unmark refused"),
        ("late", "late failure"),
    ],
)
def test_faults_are_never_a_return(machine, fault, reason):
    vm, sent = machine(fault)
    returned = False
    with pytest.raises(RuntimeError, match=reason), vm.mark(timeout=1) as mark:
        mark.rewind()
        returned = True
    assert returned == (fault in ("refuse-unmark", "late"))
    # A lost mark gets no further orders.
    assert sent().count("unmark") == returned


def test_a_tool_that_does_not_end_is_killed(machine):
    vm, _ = machine("stays")
    begin = time.monotonic()
    with pytest.raises(RuntimeError, match="did not end"), vm.mark(timeout=1):
        pass
    assert time.monotonic() - begin < 6


def test_own_error_still_unmarks(machine):
    vm, sent = machine()
    with pytest.raises(KeyError), vm.mark():
        raise KeyError
    assert sent() == ["mark", "unmark"]


def test_run_uses_the_socket_of_this_machine(tmp_path):
    host = tmp_path / "host"
    host.write_text(
        f"#!{sys.executable}\nimport sys\n"
        "a = ' '.join(sys.argv[1:])\n"
        "for n, line in enumerate(sys.stdin, 1):\n"
        "    print(n, 'pass', 0, len(a), 5); print(a, end='', flush=True)\n"
    )
    host.chmod(0o755)
    vm = Machine("mch_b", host=host, rewind_dir="/x")
    with vm.run(["/bin/true", "{test}"]) as engine:
        said = engine.request("one").output.decode()
    assert said == "run --socket /x/mch_b.run --each - --timeout 30 -- /bin/true {test}"


@pytest.mark.parametrize(
    "said, code, lost",
    [
        ("exit-1", 1, False),
        ("crash", 1, False),
        ("pass", 0, False),
        ("pass", 1, True),
        ("crash", 0, True),
        ("crash", 2, True),
    ],
)
def test_a_job_that_did_not_pass_is_no_lost_run(tmp_path, said, code, lost):
    host = tmp_path / "host"
    host.write_text(
        f"#!{sys.executable}\nimport sys\n"
        "for n, line in enumerate(sys.stdin, 1):\n"
        f"    print(n, {said!r}, 0, 0, 5, flush=True)\n"
        f"sys.exit({code})\n"
    )
    host.chmod(0o755)
    ends = pytest.raises(RuntimeError) if lost else nullcontext()
    with ends, Machine("mch_b", host=host).run(["/bin/true"]) as engine:
        assert engine.request("one").outcome == said


def test_refuses_a_path_as_an_id():
    with pytest.raises(ValueError):
        Machine("../other")


def replies(tmp_path, *lines, code=0):
    """A stand-in for mulligan-host that answers each job with a fixed line."""
    host = tmp_path / "host"
    host.write_text(
        f"#!{sys.executable}\nimport sys\n"
        f"for line, _ in zip({lines!r}, sys.stdin):\n"
        "    sys.stdout.write(line); sys.stdout.flush()\n"
        f"sys.exit({code})\n"
    )
    host.chmod(0o755)
    return Machine("mch_b", host=host)


@pytest.mark.parametrize(
    "line, reason",
    [
        ("2 pass 0 0 5\n", "misdirected"),
        ("1 pass 0 262145 5\n", "misdirected"),
        ("1 pass 0 -1 5\n", "misdirected"),
        ("1 pass 0 9 5\nshort", "truncated"),
        ("1 pass zero 0 5\n", "malformed"),
        ("hello\n", "malformed"),
        ("", "without a result"),
    ],
)
def test_a_broken_reply_ends_the_run(tmp_path, line, reason):
    # The controller ends in the middle of a reply, or offers a second one.
    ends = not line or line.endswith("short")
    vm = replies(tmp_path, line, *([] if ends else ["2 pass 0 0 5\n"]))
    with vm.run(["/bin/true"]) as engine, pytest.raises(MachineLost) as first:
        engine.request("one")
    assert reason in str(first.value)
    with pytest.raises(MachineLost, match="throw the machine away"):
        engine.request("two")


def test_an_order_to_a_dead_controller_is_a_lost_machine(tmp_path):
    vm = replies(tmp_path, code=2)
    with pytest.raises(MachineLost), vm.run(["/bin/true"]) as engine:
        engine.proc.wait(5)
        engine.request("one")


def test_the_plugin_does_not_load_the_client_into_the_guest():
    script = (
        "import sys, mulligan.plugin, mulligan.session\n"
        "loaded = {m for m in sys.modules if m.startswith('mulligan.')}\n"
        "assert loaded == {'mulligan.plugin', 'mulligan.session'}, loaded\n"
        "import mulligan\n"
        "assert all(getattr(mulligan, name) for name in mulligan.__all__)\n"
    )
    subprocess.run([sys.executable, "-c", script], check=True)
