"""Run the installed entry point against two little control programs."""

import json
import os
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from mulligan import __main__
from mulligan.errors import MachineLost
from mulligan.pack import pack
from mulligan.worker import Worker

NAMES = ["test_x.py::test_a", "test_x.py::test_b"]

# Run in its own process, like vx. Include another owner's disk. Corrupt a
# create reply *after* committing the order, as a broken connection would.
VX = r"""
import json, os, signal, sys
from pathlib import Path
root = Path(__file__).parent
case = os.environ.get("CASE")
args = sys.argv[1:]
with (root / "calls").open("a") as f:
    print(json.dumps(args), file=f)
is_json = args[0] == "--json"
if is_json: args.pop(0)
kind, verb, *rest = args
assert kind in ("machine", "disk")
assert is_json == (verb in ("create", "from-image", "get", "list", "remove"))
is_vm = kind == "machine"
key = "mch_1" if is_vm else "dsk_1"
path = root / key
def arg(name):
    return rest[rest.index(name)+1]
def answer():
    return json.loads(path.read_text())
if verb in ("create", "from-image", "list"):
    name = arg("--name")
    assert arg("--label") == "mulligan=" + name
    if verb == "list":
        matches = [answer()] if path.exists() else []
        if case == "ambiguous": matches *= 2
        print(json.dumps({kind + "s": matches}))
    else:
        if is_vm:
            assert rest[0] == "dsk_1" and (root / "dsk_1").exists()
            assert rest[-3:-1] == ["sh","-c"] and "start" in rest[-1]
        else:
            assert rest[0] == "python:3.12-slim"
        item = dict(id=key,name=name,labels={"mulligan": name})
        if is_vm:
            item.update(shape={"devices":[{"kind":"block", "name":"boot", "disk":"dsk_1"}]},
                        phase="running",wanted="running")
        with path.open("x") as f:
            json.dump(item,f)
        if case == "interrupt" and is_vm: os.kill(os.getppid(),signal.SIGINT)
        if case == "lost" and is_vm: sys.exit(3)
        if case in ("malformed","ambiguous") and not is_vm: print("bad")
        else: print(path.read_text())
elif verb == "fs":
    assert is_vm and rest[0:2] == ["write",key]
    assert Path(arg("--input")).is_file()
    assert arg("--mode") in ("755","600")
else:
    assert rest[0] == key and path.is_file()
    item = answer()
    if verb == "get":
        if case == "foreign" and is_vm: item["labels"] = {}
        if case == "swapped" and is_vm: item["shape"]["devices"][0]["disk"] = "dsk_2"
        if case == "moved" and is_vm: item["id"] = "mch_2"
        print(json.dumps(item))
    elif verb == "remove":
        assert rest == [key]
        if not is_vm and (root / "mch_1").exists():
            sys.exit(4)  # disk still attached
        if is_vm: assert item["phase"] == "stopped"
        path.unlink()
        print(json.dumps({"removed":key}))
    elif verb == "wait":
        if case == "disk" and not is_vm: sys.exit(4)
    elif verb in ("start","stop"):
        assert "--wait" in rest
        if verb == "start":
            assert (root / "settings" / key).read_text() == "commands\n"
        item["phase"] = item["wanted"] = "running" if verb=="start" else "stopped"
        path.write_text(json.dumps(item))
    elif verb == "logs":
        print("console")
    elif verb == "exec":
        assert rest[1] == "--"
        if rest[2:] == ["uname", "-r"]:
            print("release")
        if rest[2:] == ["dmesg"]:
            if case == "unreadable": sys.exit(4)
            print("WARNING: example" if case == "warning" else "kernel")
        if case == "parked" and "uname" in rest:
            (root / "blocked").touch()
            signal.alarm(4)
            signal.pause()
        if "session.ready" in rest[-1]:
            if case == "collect": sys.exit(5)
            print('["test_x.py::test_a","test_x.py::test_b"]')
        if "session.done" in rest[-1]:
            assert (root / "unmarked").exists()
            if case == "teardown": sys.exit(6)
    else: raise ValueError(args)
"""

HOST = r"""
import json, os, signal, sys
from pathlib import Path
root = Path(__file__).parent
assert sys.argv[2:4] == ["--socket",str(root / "settings/mch_1.run")]
assert sys.argv[-1] == "{test}"
if os.environ.get("CASE") == "verify":
    assert sys.argv[4:6] == ["--prove", "7"]
else:
    assert "--prove" not in sys.argv
names = ["test_x.py::test_a","test_x.py::test_b"]
for i, line in enumerate(sys.stdin,1):
    if os.environ.get("CASE") in ("cancel", "terminate"):
        os.kill(os.getppid(), signal.SIGINT if os.environ["CASE"]=="cancel" else signal.SIGTERM)
        break
    if os.environ.get("CASE") == "parked":
        sys.exit("controller disconnected")
    order = json.loads(line)
    tests = order["tests"]
    bad = tests == [1,2]
    event = {"index":tests[-1],"nodeid":names[tests[-1]-1],
             "outcome":"failed" if bad else "passed"}
    data = {"ran":len(tests),"bad":[event] if bad else []} if order.get("bad") else [event]
    body = "\n" + json.dumps(data)
    print(i,"pass",0,len(body),23)
    print(body,end="",flush=True)
(root / "unmarked").touch()
"""


def tools(tmp_path, monkeypatch):
    settings = tmp_path / "settings"
    settings.mkdir()
    (tmp_path / "dsk_2").write_text("existing")
    (settings / "mch_2").write_text("manual")
    for program, code in (("vx", VX), ("mulligan-host", HOST)):
        path = tmp_path / program
        path.write_text(f"#!{sys.executable}\n" + code)
        path.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_x.py").write_text("raise AssertionError('imported on host')")
    agent = tmp_path / "agent"
    agent.touch()
    monkeypatch.setattr(__main__, "Worker", lambda: Worker(settings=settings))
    return ["run", "python:3.12-slim", str(tests), "--agent", str(agent)]


def check_retired(root):
    calls = [json.loads(line) for line in (root / "calls").read_text().splitlines()]
    assert not (root / "mch_1").exists() and not (root / "dsk_1").exists()
    assert not (root / "settings/mch_1").exists()
    assert (root / "dsk_2").read_text() == "existing"
    assert (root / "settings/mch_2").read_text() == "manual"
    return [line[-1] for line in calls if "remove" in line]


def audited(tmp_path, monkeypatch, case):
    """Use both demo wrappers, changing only the worker paths."""
    args = tools(tmp_path, monkeypatch)
    root = Path(__file__).resolve().parents[2]
    capture = tmp_path / "audit"
    capture.mkdir()
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs/ours.log").write_text("job rewound job=1\n")
    for name, source, old, new in (
        ("trace", "install/try/trace.sh", "/usr/local/bin/vx", "vx"),
        ("watch", "evidence/causes/scripts/watch.sh", "/run/virtax/vmm", "logs"),
    ):
        script = tmp_path / name
        script.write_text(
            (root / source).read_text().replace(old, shlex.quote(str(tmp_path / new)))
        )
        script.chmod(0o700)
    monkeypatch.setenv("CASE", case)
    monkeypatch.setenv("CAPTURE", str(capture))
    monkeypatch.setenv("REAL_VX", str(tmp_path / "trace"))
    worker = Worker(vx=str(tmp_path / "watch"), settings=tmp_path / "settings")
    monkeypatch.setattr(__main__, "Worker", lambda: worker)
    return args, capture


def test_parked_guest_cannot_block_its_own_stop(tmp_path, monkeypatch, capsys):
    args, capture = audited(tmp_path, monkeypatch, "parked")
    run = subprocess.run

    def short_stop_deadline(argv, **kwargs):
        if argv[1:3] == ["machine", "stop"] and "--force" in argv:
            kwargs["timeout"] = 1
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", short_stop_deadline)
    assert __main__.main(args) == 2
    out, err = capsys.readouterr()
    assert not out
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]
    assert "controller disconnected" in err
    assert not (tmp_path / "blocked").exists()
    assert not (capture / "kernel-checked").exists()
    assert (capture / "steps").read_text().splitlines()[-5:] == [
        "machine get 0",
        "machine stop 0",
        "machine remove 0",
        "disk get 0",
        "disk remove 0",
    ]


@pytest.mark.parametrize("case", ["normal", "teardown", "warning", "unreadable"])
def test_healthy_teardown_and_clean_kernel_required(tmp_path, monkeypatch, case):
    args, capture = audited(tmp_path, monkeypatch, case)
    assert __main__.main(args) == (2 if case == "teardown" else 1)
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]
    assert (capture / "kernel-checked").exists() == (case == "normal")
    assert (capture / "release").exists() == (case != "teardown")
    assert "job rewound job=1" in (capture / "live-returns").read_text()


def test_only_a_known_guest_warning_passes(tmp_path, monkeypatch):
    # The same line, seen before on the unchanged virtax, is no news.
    for known, clean in (
        ("WARNING: example", True),
        ("WARNING: example again", False),
    ):
        folder = tmp_path / str(clean)
        folder.mkdir()
        args, capture = audited(folder, monkeypatch, "warning")
        (folder / "known").write_text(known + "\n")
        monkeypatch.setenv("KNOWN_GUEST", str(folder / "known"))
        assert __main__.main(args) == 1
        assert (capture / "kernel-checked").exists() == clean


def test_cli_runs_explains_and_retires(tmp_path, monkeypatch, capsys):
    args = tools(tmp_path, monkeypatch)
    assert __main__.main([*args, "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["leaks"] == [NAMES[1]]
    assert result["why"][NAMES[1]]["before"] == [NAMES[0]]
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]


@pytest.mark.parametrize("ending", ["finish", "eof", "collect", "teardown"])
def test_one_machine_for_the_tool_connection(tmp_path, monkeypatch, ending):
    from mulligan.review import Review

    args = tools(tmp_path, monkeypatch)
    monkeypatch.setenv("CASE", ending)
    review = Review(__main__.arguments(bridge=True).parse_args(args), None)
    assert not (tmp_path / "calls").exists()
    try:
        if ending == "collect":
            with pytest.raises(MachineLost):
                review.call("run_suite", {})
        else:
            first = review.call("run_suite", {})
            second = review.call("run_suite", {})
            assert first["backend"] == "virtax" and first["batch"] == second["batch"]
            assert first["jobs"] == 2 and second["jobs"] == 4
            assert not (tmp_path / "unmarked").exists()
            if ending == "teardown":
                with pytest.raises(MachineLost):
                    review.call("finish", {})
            elif ending == "finish":
                assert review.call("finish", {})["status"] == "closed"
    finally:
        review.close()
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]


def test_quiet_control(tmp_path, monkeypatch, capsys):
    args = tools(tmp_path, monkeypatch)
    control = tmp_path / "order"
    control.write_text(json.dumps([NAMES[1]]))
    assert __main__.main([*args, "--order", str(control)]) == 0
    assert capsys.readouterr().out == "1 test, 0 failed in order\n"
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]


@pytest.mark.parametrize(
    "case",
    [
        "disk",
        "malformed",
        "lost",
        "collect",
        "teardown",
        "cancel",
        "interrupt",
        "terminate",
    ],
)
def test_unwind_partial_progress(tmp_path, monkeypatch, capsys, case):
    args = tools(tmp_path, monkeypatch)
    monkeypatch.setenv("CASE", case)
    expected = 130 if case in ("cancel", "interrupt", "terminate") else 2
    assert __main__.main(args) == expected
    out, err = capsys.readouterr()
    assert err and not out
    assert check_retired(tmp_path) == (
        ["dsk_1"] if case in ("disk", "malformed") else ["mch_1", "dsk_1"]
    )


@pytest.mark.parametrize("case", ["ambiguous", "moved", "foreign", "swapped"])
def test_no_removal_on_uncertain_identity(tmp_path, monkeypatch, case):
    args = tools(tmp_path, monkeypatch)
    monkeypatch.setenv("CASE", case)
    assert __main__.main(args) == 2
    assert (tmp_path / ("dsk_1" if case == "ambiguous" else "mch_1")).exists()


def test_never_replace_a_setting(tmp_path, monkeypatch):
    args = tools(tmp_path, monkeypatch)
    setting = tmp_path / "settings/mch_1"
    setting.write_text("already there")
    assert __main__.main(args) == 2
    assert setting.read_text() == "already there"
    assert not (tmp_path / "mch_1").exists()


def test_replacement_while_running(tmp_path, monkeypatch):
    args = tools(tmp_path, monkeypatch)
    settings = tmp_path / "settings"
    with (
        pytest.raises(MachineLost, match="replaced"),
        Worker(settings=settings).session(args[1], Path(args[2]), Path(args[-1])),
    ):
        setting = settings / "mch_1"
        new = tmp_path / "new"
        new.write_text("new")
        new.replace(setting)
    assert setting.read_text() == "new"


def test_bundle_is_data_only(tmp_path):
    tree = tmp_path / "case"
    tree.mkdir()
    for name in ("test.py", ".env", ".env.local", "a.pem", ".git", "target"):
        (tree / name).write_text("raise Exception")
    dest = tmp_path / "payload.tgz"
    pack(tree, dest)
    with tarfile.open(dest) as f:
        assert [n for n in f.getnames() if n.startswith("tests/")] == ["tests/test.py"]
        assert "site/mulligan/plugin.py" in f.getnames()
        assert "site/_pytest/runner.py" in f.getnames()
    (tree / "link").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="regular"):
        pack(tree, tmp_path / "other.tgz")
    with pytest.raises(ValueError, match="outside"):
        pack(tree, tree / "tmp.tgz")


def test_periodic_full_return_checks(tmp_path, monkeypatch, capsys):
    args = tools(tmp_path, monkeypatch)
    for bad in ("-1", "0", str(1 << 64)):
        assert __main__.main([*args, "--verify-every", bad]) == 2
        assert not (tmp_path / "calls").exists()
    monkeypatch.setenv("CASE", "verify")
    assert __main__.main([*args, "--verify-every", "7", "--json"]) == 1
    # One order, one failed test alone, then the 31 trials in why.
    assert json.loads(capsys.readouterr().out)["jobs"] == 33
    assert check_retired(tmp_path) == ["mch_1", "dsk_1"]
