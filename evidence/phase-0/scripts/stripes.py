"""Model the ranges in worker/kernel/tests/memory/common.rs::striped. No kernel calls."""
from math import ceil


def coverage(threads, memories=4, pages=16384, balanced=False):
    visits = [bytearray(pages) for _ in range(memories)]
    for thread in range(max(threads, memories) if balanced else threads):
        stripe, memory = divmod(thread, memories)
        workers = len(range(memory, threads, memories)) if balanced else ceil(threads / memories)
        length = ceil(pages / max(1, workers))
        for page in range(stripe * length, min(pages, (stripe + 1) * length)):
            visits[memory][page] += 1
    return [(v.count(0), v.find(b"\0"), sum(v) - len(v) + v.count(0)) for v in visits]


if __name__ == "__main__":
    for threads in [7, 8]:
        print(f"{threads} threads, 4 memories (missed, first missed index, duplicates)", coverage(threads))
    assert coverage(7) == [(0, -1, 0)] * 3 + [(8192, 8192, 0)]
    assert coverage(8) == [(0, -1, 0)] * 4
    for threads in range(1, 65):
        for memories in [1, 4]:
            for pages in [1, 13, 16384]:
                assert coverage(threads, memories, pages, True) == [(0, -1, 0)] * memories
    print("Model with a worker per memory at minimum and the actual count per memory covers each page once.")
