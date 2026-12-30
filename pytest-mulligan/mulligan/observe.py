"""Observe project data without invoking project-defined inspection hooks."""

import contextvars
import os
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from types import BuiltinFunctionType, FunctionType, ModuleType
from typing import Any

from mulligan import ambient, files, postgres, slots
from mulligan.value import (
    ABSENT,
    Change,
    Slot,
    Unavailable,
    decode,
    encode,
    parts,
    replace,
)

Writer = Callable[[str, Any], None]
_PRIVATE = re.compile(
    r"password|passwd|auth|secret|token|credential|cookie|(?:^|_)key(?:$|_)", re.I
)


@dataclass
class Snapshot:
    values: dict[Slot, str] = field(default_factory=dict)
    unavailable: dict[Slot, str] = field(default_factory=dict)
    excluded: set[Slot] = field(default_factory=set)
    _live: dict[Slot, Any] = field(default_factory=dict)
    _writers: dict[tuple[str, str], Writer] = field(default_factory=dict)

    def register(self, domain: str, owner: str, writer: Writer) -> None:
        self._writers[domain, owner] = writer

    def add(self, slot: Slot, value: Any) -> None:
        if _PRIVATE.search(slot[2]):
            self.unavailable[slot] = "private name"
            return
        try:
            self.values[slot] = encode(value)
            self._live[slot] = value
        except Unavailable as exc:
            self.unavailable[slot] = str(exc)

    def detach(self) -> "Snapshot":
        # Do not keep a project's values alive across a test.
        self._live.clear()
        self._writers.clear()
        return self

    def changes(self, later: "Snapshot") -> Iterator[Change]:
        for slot in sorted(self.values.keys() | later.values.keys()):
            if (
                slot in self.unavailable
                or slot in later.unavailable
                or slot in self.excluded
                or slot in later.excluded
            ):
                continue
            yield from parts(
                slot, self.values.get(slot, ""), later.values.get(slot, "")
            )

    def _locate(self, change: Change) -> tuple[Any, Any]:
        current = self._live.get(change.slot, ABSENT)
        parent: Any = None
        for key in change.trail:
            parent = current
            if type(parent) is dict and type(key) is str:
                current = parent.get(key, ABSENT)
            elif type(parent) is list and type(key) is int and 0 <= key < len(parent):
                current = parent[key]
            else:
                raise Unavailable("container shape changed")
        return parent, current

    def aliases(self, changes: list[Change]) -> list[list[int]]:
        # Group by the storage a write actually reaches. Keep identities
        # inside this single snapshot. Only positions leave the process.
        groups: dict[tuple[int, str | int | None, str, str], list[int]] = {}
        for i, change in enumerate(changes):
            if change.slot[0] not in ("global", "class", "context", "sys"):
                continue
            parent, current = self._locate(change)
            kind = type(current)
            key: str | int | None
            if (kind is list or kind is dict or kind is set) and (
                type(decode(change.before)) is kind
                and type(decode(change.after)) is kind
            ):
                # A whole mutable value is written in place.
                container, key = current, None
            elif change.trail:
                container, key = parent, change.trail[-1]
            else:
                continue
            place = id(container), key, change.before, change.after
            groups.setdefault(place, []).append(i)
        return [positions for positions in groups.values() if len(positions) > 1]

    def apply(self, change: Change) -> None:
        domain, owner, name = slot = change.slot
        if slot in self.excluded or _PRIVATE.search(name):
            raise Unavailable("unobserved value")
        if slot in self.unavailable:
            raise Unavailable(self.unavailable[slot])
        writer = self._writers.get((domain, owner))
        if writer is None:
            raise Unavailable("no writer for this value")
        try:
            parent, current = self._locate(change)
            if encode(current) != change.before:
                raise Unavailable("value changed before intervention")
            new = decode(change.after)
            if type(current) is list and type(new) is list:
                current[:] = new
            elif (type(current) is dict and type(new) is dict) or (
                type(current) is set and type(new) is set
            ):
                current.clear()
                current.update(new)
            elif change.trail:
                replace(parent, change.trail[-1], new)
            else:
                writer(name, new)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Unavailable("could not apply the change") from exc


def _plain(mapping: Any) -> bool:
    # Check keys before the first lookup. A dict can contain a key with a
    # user-defined hash or equality function, even in a module namespace.
    return type(mapping) is dict and all(type(key) is str for key in mapping)


def _context(
    snap: Snapshot, owner: str, name: str, var: contextvars.ContextVar[Any]
) -> None:
    key = ("context", owner, name)
    value = var.get(ABSENT)
    if value is ABSENT:
        try:
            value = var.get()  # an explicit default
        except LookupError:
            snap.unavailable[key] = "cannot restore an unbound context variable"
            return
    snap.add(key, value)


def _namespace(
    snap: Snapshot, owner: str, namespace: Any, cls: type[Any] | None = None
) -> None:
    domain = "global" if cls is None else "class"
    variables: dict[str, contextvars.ContextVar[Any]] = {}

    def bind(name: str, value: Any) -> None:
        if name.startswith("__"):
            raise Unavailable("reserved attribute")
        if cls is None:
            replace(namespace, name, value)
        elif value is ABSENT:
            type.__delattr__(cls, name)
        else:
            type.__setattr__(cls, name, value)

    def context(name: str, value: Any) -> None:
        if value is ABSENT or name not in variables:
            raise Unavailable("cannot rebind this context variable")
        variables[name].set(value)

    snap.register(domain, owner, bind)
    snap.register("context", owner, context)
    for name, value in namespace.items():
        if name.startswith("__"):
            continue
        kind = type(value)
        if (
            kind is contextvars.ContextVar
            or kind is type
            or kind is ModuleType
            or kind is FunctionType
            or kind is BuiltinFunctionType
        ):
            snap.excluded.add((domain, owner, name))
        if kind is contextvars.ContextVar:
            variables[name] = value
            _context(snap, owner, name, value)
        elif kind is type and cls is None:
            attrs = type.__getattribute__(value, "__dict__")
            if all(type(k) is str for k in attrs):
                module = attrs.get("__module__")
                if type(module) is str and module == owner:
                    _namespace(snap, f"{owner}.{name}", attrs, value)
        elif (domain, owner, name) not in snap.excluded:
            snap.add((domain, owner, name), value)


def namespaces(snap: Snapshot, root: str) -> None:
    if not _plain(sys.modules):
        raise Unavailable("custom module registry or key")
    ambient.registry(snap)
    for name, module in tuple(sys.modules.items()):
        if type(module) is not ModuleType:
            ambient.binding(snap, name, module, None)
            continue
        namespace = ModuleType.__getattribute__(module, "__dict__")
        if not _plain(namespace):
            ambient.binding(snap, name, module, None)
            snap.unavailable["global", name, "*"] = "custom namespace key"
            continue
        ambient.binding(snap, name, module, namespace)
        file = namespace.get("__file__")
        if type(file) is str and os.path.abspath(file).startswith(root + os.sep):
            _namespace(snap, name, namespace)


@dataclass(frozen=True)
class Watch:
    root: str
    paths: tuple[str, ...] = ()

    def capture(self) -> Snapshot:
        snap = Snapshot()
        namespaces(snap, self.root)
        ambient.process(snap, self.root)
        files.watch(snap, self.root, self.paths)
        slots.capture(snap)
        postgres.capture(snap)
        return snap

    def intervene(self, here: Snapshot, changes: list[Change]) -> None:
        """Read back the entire observed difference, including any aliases."""
        shared = here.aliases(changes)
        duplicate = {i for group in shared for i in group[1:]}
        for i, change in enumerate(changes):
            if i not in duplicate:
                here.apply(change)
        after = self.capture()
        actual = list(here.changes(after))
        if len(actual) != len(changes) or set(actual) != set(changes):
            raise Unavailable("intervention changed more or less than requested")
        if shared != after.aliases(changes):
            raise Unavailable("shared storage changed during intervention")
