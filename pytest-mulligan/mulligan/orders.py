"""Send long runs of adjacent tests as inclusive, one-based slices."""

import random
from typing import Any

from mulligan.value import digest

# Bound both the number of pieces and the expanded length. Most searches
# need just a prefix and the victim, even deep into a shuffled suite.
MAX_SLICES = 2048


def permutation(size: int, seed: int) -> list[int]:
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("expected an unsigned 64-bit shuffle seed")
    result = list(range(1, size + 1))
    random.Random(seed).shuffle(result)
    return result


def _slices(positions: list[int]) -> list[list[int]]:
    pieces: list[list[int]] = []
    i = 0
    while i < len(positions):
        if len(pieces) == MAX_SLICES:
            return []
        first = last = positions[i]
        i += 1
        if i < len(positions) and abs(positions[i] - last) == 1:
            step = positions[i] - last
            while i < len(positions) and positions[i] - last == step:
                last = positions[i]
                i += 1
        pieces.append([first, last])
    return pieces


def compact(indices: list[int], size: int, seed: int | None) -> dict[str, Any]:
    if not 0 < len(indices) <= size or any(not 1 <= n <= size for n in indices):
        raise ValueError("invalid large order")
    pieces = _slices(indices)
    if pieces:
        seed = None
    elif seed is not None:
        position = {n: i for i, n in enumerate(permutation(size, seed), 1)}
        pieces = _slices([position[n] for n in indices])
    if not pieces:
        raise ValueError("order exceeds the notebook command area")
    return {"size": size, "seed": seed, "slices": pieces, "sha256": digest(indices)}


def expand(frame: dict[str, Any], size: int) -> list[int]:
    if (
        frame.keys() != {"size", "seed", "slices", "sha256"}
        or type(frame["size"]) is not int
        or frame["size"] != size
        or type(frame["slices"]) is not list
        or not 1 <= len(frame["slices"]) <= MAX_SLICES
    ):
        raise ValueError("invalid order or collection size")
    seed = frame["seed"]
    reference = permutation(size, seed) if seed is not None else range(1, size + 1)
    result: list[int] = []
    for piece in frame["slices"]:
        if (
            type(piece) is not list
            or len(piece) != 2
            or not all(type(n) is int and 1 <= n <= size for n in piece)
        ):
            raise ValueError("invalid order slice")
        first, last = piece
        if len(result) + abs(last - first) + 1 > size:
            raise ValueError("order exceeds the collection")
        step = 1 if last >= first else -1
        result.extend(reference[i - 1] for i in range(first, last + step, step))
    if digest(result) != frame["sha256"]:
        raise ValueError("guest reconstructed a different test order")
    return result
