"""A small, closed vocabulary of values that can cross a trial boundary."""

import hashlib
import json
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

Slot = tuple[str, str, str]  # domain, owner, name
Trail = tuple[str | int, ...]  # keys and list indices within a slot
ABSENT = object()


def digest(data: object) -> str:
    text = json.dumps(data, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


class Unavailable(Exception):
    """A comparison or an intervention we cannot carry out faithfully."""


def _freeze(value: Any, budget: list[int], depth: int = 0) -> Any:
    # Even membership in a set of *types* can call a user's metaclass.
    # Use identity throughout. Never ask an unknown object for a copy,
    # its attributes, a representation, a hash or an equality test.
    budget[0] -= 1
    if budget[0] < 0 or depth > 8:
        raise Unavailable("cyclic or too many nested values")
    kind = type(value)
    if value is None or kind is bool:
        return value
    if kind is int and value.bit_length() <= 256:
        return value
    if kind is float and math.isfinite(value):
        return value
    if kind is str and len(value) <= 4096:
        return value
    if kind is bytes and len(value) <= 4096:
        return {"bytes": value.hex()}
    if kind is dict:
        if len(value) > 256 or any(type(k) is not str or len(k) > 256 for k in value):
            raise Unavailable("large mapping or non-string key")
        return {"dict": {k: _freeze(v, budget, depth + 1) for k, v in value.items()}}
    if kind is list or kind is tuple or kind is set:
        parts = [_freeze(v, budget, depth + 1) for v in value]
        if kind is set:
            parts.sort(key=json.dumps)
        return {kind.__name__: parts}
    raise Unavailable("opaque or oversized value")


def encode(value: Any) -> str:
    if value is ABSENT:
        return ""
    result = json.dumps(_freeze(value, [512]), separators=(",", ":"))
    if len(result) > 12000:
        raise Unavailable("large encoded value")
    return result


def _open(value: Any) -> Any:
    if type(value) is not dict:
        return value
    (key,) = value.keys()
    data = value[key]
    if key == "bytes":
        return bytes.fromhex(data)
    if key == "dict":
        return {k: _open(v) for k, v in data.items()}
    return {"tuple": tuple, "list": list, "set": set}[key](_open(v) for v in data)


def decode(text: str) -> Any:
    if not text:
        return ABSENT
    try:
        value = _open(json.loads(text))
        if encode(value) == text:
            return value
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    raise Unavailable("invalid encoded value")


@dataclass(frozen=True)
class Change:
    slot: Slot
    trail: Trail
    before: str
    after: str

    @property
    def target(self) -> str:
        domain, owner, name = self.slot
        if domain == "cwd":
            return "os.getcwd()"
        if domain == "row":
            return f"{owner}[{name}].value"
        if domain in ("env", "module", "file", "setting"):
            base = f"{owner}[{json.dumps(name)}]"
        else:
            base = f"{owner}.{name}"
        if domain == "context":
            base += ".get()"
        return base + "".join(f"[{json.dumps(k)}]" for k in self.trail)

    def reversed(self) -> "Change":
        return Change(self.slot, self.trail, self.after, self.before)

    def wire(self) -> list[Any]:
        return [list(self.slot), list(self.trail), self.before, self.after]

    @staticmethod
    def read(data: Any) -> "Change":
        if type(data) is list and len(data) == 4:
            slot, trail, before, after = data
            if (
                type(slot) is list
                and len(slot) == 3
                and all(type(k) is str for k in slot)
                and type(trail) is list
                and len(trail) <= 8
                and all(type(k) is str or type(k) is int for k in trail)
                and type(before) is str
                and type(after) is str
                and before != after
            ):
                decode(before)
                decode(after)
                return Change(tuple(slot), tuple(trail), before, after)
        raise Unavailable("invalid change")


def _same_prefix(old: dict[str, Any], new: dict[str, Any]) -> bool:
    common = min(len(old), len(new))
    return list(old)[:common] == list(new)[:common]


def _parts(slot: Slot, trail: Trail, old: Any, new: Any) -> Iterator[Change]:
    a, b = encode(old), encode(new)
    if a == b:
        return
    # Dictionary order is visible. Split leaf changes only if inserting
    # or removing keys at the end can restore that order in both directions.
    if type(old) is dict and type(new) is dict and _same_prefix(old, new):
        for key in (*old, *(k for k in new if k not in old)):
            yield from _parts(
                slot, (*trail, key), old.get(key, ABSENT), new.get(key, ABSENT)
            )
        return
    if type(old) is list and type(new) is list and len(old) == len(new):
        for i, (left, right) in enumerate(zip(old, new, strict=True)):
            yield from _parts(slot, (*trail, i), left, right)
        return
    yield Change(slot, trail, a, b)


def parts(slot: Slot, before: str, after: str) -> Iterator[Change]:
    """Only compare decoded copies. Scalars keep their exact built-in type."""
    if before != after:
        yield from _parts(slot, (), decode(before), decode(after))


def replace(parent: Any, key: str | int, value: Any) -> None:
    """Edit one already checked container, preserving aliases to it."""
    if type(parent) is dict and type(key) is str:
        if value is ABSENT:
            del parent[key]
        else:
            parent[key] = value
    elif type(parent) is list and type(key) is int and value is not ABSENT:
        parent[key] = value
    else:
        raise Unavailable("unsupported container edit")
