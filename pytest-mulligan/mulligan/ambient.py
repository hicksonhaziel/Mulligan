"""Process state outside the project's own module namespaces."""

import os
import sys
import tempfile
from importlib.machinery import ModuleSpec
from types import ModuleType
from typing import TYPE_CHECKING, Any

from mulligan.value import ABSENT, Unavailable, replace

if TYPE_CHECKING:
    from mulligan.observe import Snapshot


def _directory() -> str | None:
    try:
        return os.getcwd()
    except FileNotFoundError:
        # A failed lookup alone is ambiguous. On Linux a directory
        # removed while it is still open has no remaining links.
        if os.stat(".").st_nlink != 0:
            raise
        return None


def process(snap: "Snapshot", root: str) -> None:
    if type(sys.path) is list:
        snap.add(("sys", "sys", "path"), sys.path)
        # Only in-place changes to the existing list are supported.
        snap.register("sys", "sys", _refuse)
    else:
        snap.unavailable["sys", "sys", "path"] = "custom import path"

    def move(name: str, value: Any) -> None:
        if name == "cwd" and value is None:
            # Recreate the condition with a new empty directory of our
            # own. Never try to reconstruct or remove a project directory.
            with tempfile.TemporaryDirectory(dir=root) as path:
                os.chdir(path)
            return
        if (
            name != "cwd"
            or type(value) is not str
            or os.path.commonpath((root, value)) != root
            or os.path.realpath(value) != value
        ):
            raise Unavailable("working directory outside the project")
        os.chdir(value)

    try:
        snap.add(("cwd", "os", "cwd"), _directory())
        snap.register("cwd", "os", move)
    except OSError:
        snap.unavailable["cwd", "os", "cwd"] = "working directory missing"

    # Read bytes out of the interpreter's real environment mapping. Do
    # not iterate a substitute supplied by a test.
    env = os.environ
    if type(env) is not os._Environ:
        raise Unavailable("custom environment")
    entries = object.__getattribute__(env, "_data")
    if type(entries) is not dict or any(
        type(k) is not bytes or type(v) is not bytes for k, v in entries.items()
    ):
        raise Unavailable("custom environment data")
    for k, v in entries.items():
        snap.add(("env", "os.environ", os.fsdecode(k)), os.fsdecode(v))

    def setenv(name: str, value: Any) -> None:
        if value is ABSENT:
            del env[name]
        elif type(value) is str:
            env[name] = value
        else:
            raise Unavailable("expected environment text")

    snap.register("env", "os.environ", setenv)


def _refuse(name: str, value: Any) -> None:
    raise Unavailable("cannot replace this container")


def _binding(name: str, value: Any) -> None:
    if value is None or value is ABSENT:
        replace(sys.modules, name, value)
        return
    if (
        type(value) is not tuple
        or len(value) != 2
        or value[0] != "package"
        or type(value[1]) is not tuple
        or any(type(p) is not str for p in value[1])
    ):
        raise Unavailable("cannot copy executable module state")
    # Recreate the binding and search path only. No import, project loader,
    # or execution of __init__.py. Report this as a package path experiment.
    package = ModuleType(name)
    paths = list(value[1])
    spec = ModuleSpec(name, loader=None, is_package=True)
    spec.submodule_search_locations = paths
    package.__spec__ = spec
    package.__package__ = name
    package.__path__ = paths
    sys.modules[name] = package


def binding(snap: "Snapshot", name: str, module: Any, attrs: Any) -> None:
    slot = ("module", "sys.modules", name)
    if module is None:
        snap.add(slot, None)
    elif (
        attrs is not None
        and type(attrs.get("__path__")) is list
        and all(type(p) is str for p in attrs["__path__"])
    ):
        snap.add(slot, ("package", tuple(attrs["__path__"])))
    else:
        snap.excluded.add(slot)


def registry(snap: "Snapshot") -> None:
    snap.register("module", "sys.modules", _binding)
