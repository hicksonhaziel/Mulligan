"""A fixture can opt in a particular scalar Python slot before the mark."""

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from types import MemberDescriptorType
from typing import TYPE_CHECKING, Any

from mulligan.value import Unavailable

if TYPE_CHECKING:
    from mulligan.observe import Snapshot

# The fixture supplies the object. Never walk an arbitrary chain of attributes
# given by a host. Access only the native descriptor bound to this class.
_DICT = type.__dict__["__dict__"]
_IDENTIFIER = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]{0,47}")


class _Slot:
    def __init__(self, obj: Any, name: str, labels: Sequence[str]):
        self.obj = obj
        self.kind = type(obj)
        self.name = name
        self.labels = tuple(labels)
        self.accessor = self._lookup()
        self.read()

    def _lookup(self) -> MemberDescriptorType:
        namespace = _DICT.__get__(self.kind)
        if not all(type(key) is str for key in namespace):
            raise Unavailable("custom keys in slot namespace")
        member = namespace.get(self.name)
        if (
            "__slots__" not in namespace
            or type(member) is not MemberDescriptorType
            or member.__objclass__ is not self.kind
            or member.__name__ != self.name
        ):
            raise Unavailable("expected a directly declared Python slot")
        return member

    def validate(self, value: Any) -> None:
        if (
            value is not None
            and type(value) is not int
            and type(value) is not bool
            and not (type(value) is str and value in self.labels)
        ):
            raise Unavailable("unregistered slot value")

    def read(self) -> Any:
        if type(self.obj) is not self.kind or self._lookup() is not self.accessor:
            raise Unavailable("slot descriptor changed")
        try:
            value = self.accessor.__get__(self.obj, self.kind)
        except AttributeError as exc:
            raise Unavailable("slot is unbound") from exc
        self.validate(value)
        return value

    def write(self, name: str, value: Any) -> None:
        if name != self.name:
            raise Unavailable("unregistered slot")
        self.read()
        self.validate(value)
        self.accessor.__set__(self.obj, value)


_active: dict[str, _Slot] = {}


@contextmanager
def watch(
    obj: Any, field: str, *, owner: str, labels: Sequence[str] = ()
) -> Iterator[None]:
    """Expose a named slot and its permitted public string values in the report."""
    if (
        owner in _active
        or len(owner) > 128
        or field.startswith("__")
        or len(labels) > 16
        or len(_active) >= 16
        or not all(
            type(s) is str and _IDENTIFIER.fullmatch(s)
            for s in (*owner.split("."), field, *labels)
        )
    ):
        raise ValueError("expected a distinct public owner, field and short labels")
    _active[owner] = _Slot(obj, field, labels)
    try:
        yield
    finally:
        del _active[owner]


def capture(snap: "Snapshot") -> None:
    for owner, member in _active.items():
        snap.add(("slot", owner, member.name), member.read())
        snap.register("slot", owner, member.write)
