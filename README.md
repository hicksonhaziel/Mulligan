# Mulligan

**Take a running virtual machine back to a marked instant, in place.**
Mulligan adds `mark` and `rewind` to [virtax](https://github.com/boxd-sh/virtax),
a system that runs small virtual machines. It uses them
for tests. Prepare a database and a test process once, mark, and run
each test from that same instant.

A rewind undoes memory, processors, devices and the root disk. The
machine keeps its process on the host, so nothing boots and nothing is
restored from storage.

## What it finds

We took the 2,579 tests of [Tortoise ORM](https://github.com/tortoise/tortoise-orm)
and shuffled them.

* **Plain, 19 results change** in each of two shuffled orders. One is a
  stopwatch test. The other 18 depend on which tests ran before.
* **With a rewind before every test, both orders give the same 2,579
  results.** [All five runs](evidence/phase-6/README.md#the-whole-tortoise-orm-suite).
  One such order takes [15 minutes on six machines](evidence/phase-6/README.md#a-higher-limit-for-hot-pages)
  against 72 seconds for a plain run.
* **So run plain and rewind only for the failures.** One command ran all
  2,579 tests and tried its 29 failures again from the mark, in
  [122 seconds on one machine](evidence/phase-6/README.md#a-higher-limit-for-hot-pages).
  14 no longer fail there, one of them a test that is normally skipped.
  An earlier test broke them, or timing did.
* **`why` tells which, and names the earlier test.** For one failure with 2,099 tests
  before it, it found the [two that cause it](evidence/phase-6/README.md#one-failure-from-its-full-history)
  in 55 tries and 469 seconds.

Mulligan does not make a suite faster. It separates failures that an
earlier test caused from those that stay, and names the earlier test.

## What a rewind costs

| Measured | Median | Longest | Runs |
|---|---:|---:|---:|
| [Replace the machine from a saved point](evidence/phase-6/README.md#the-final-build-on-a-clean-install), virtax's own way, until a file reads back | 641 ms | 867 ms | 30 |
| [Rewind the same machine](evidence/phase-6/README.md#the-final-build-on-a-clean-install), until the same file reads back | 23 ms | 216 ms | 30 |
| [A small command job](evidence/phase-6/README.md#installed-trial) including its rewind, after the first five | 14 ms | 28 ms | 95 |

The first three rewinds of a mark are slow, about 200 ms here. The
monitor is still learning which pages to keep. Most of the 23 ms is not
the rewind. In [another guest](evidence/phase-5/README.md), timed inside
the monitor, a rewind alone took 3.2 ms.

All of this ran in a **nested lab**, a virtual machine inside a virtual
machine inside a virtual machine. New pages are slow to come by there,
at about [5,000 a second](evidence/phase-6/README.md#when-do-more-forks-pay).
We have no numbers from a plain server. Replacement can move to another
server and keeps networks. A rewind can do neither.

## Try it

[Install it on a disposable server](docs/install.md). The page ends
with a first rewind by hand. Then

* [run jobs and get JUnit](docs/notebook.md#installed-command-mode)
* [prepare a pytest session](docs/pytest.md#inside-a-disposable-vm)
* [use it from Python](docs/python.md)

The Python tests need no virtual machine.

```bash
python -m pip install ./pytest-mulligan
cd pytest-mulligan && python -m pytest
```

## How it works

```mermaid
flowchart LR
  subgraph host [Host]
    H[mulligan-host] -->|job, then rewind| V[virtax-vmm]
    V --> F[(Frozen memory<br/>and disk at the mark)]
  end
  subgraph guest [Guest]
    A[mulligan-agent] --> T[one test]
  end
  H <-->|notebook, survives the rewind| A
  V -->|mark and rewind| guest
```

1. **Mark** parks the processors, saves their state and the devices,
   and freezes memory as a layer. Later writes go to private pages.
   Disk writes go to a scratch map in memory.
2. **A test runs.** It can delete files, drop the database or crash the
   kernel. Its result goes to a notebook outside the machine's memory.
3. **Rewind** parks the processors, drops the private pages, copies
   marked bytes back into pages that every test writes, empties the
   scratch map and puts processors, devices and clocks back.
4. **`--prove`** compares all memory, processors and devices with the
   mark and stops the machine at the first difference.

[Design](docs/design.md) and [every piece of state that goes back](docs/state.md).
The memory module of virtax is used unchanged. The changes to its
monitor and storage server are in [our fork](https://github.com/hicksonhaziel/virtax/tree/mulligan).

## Limits

**What a machine must look like**

* x86-64, one or two processors, a fixed amount of memory and one boot
  disk, booted by virtax from a container image. The
  [installed runs](evidence/phase-6/README.md#reproduce-on-an-isolated-install)
  use one processor. Two ran only [in the lab harness](evidence/phase-5/README.md).
* No network device. Tests that need the network do not work.
* One mark at a time. There is no going back to an older one.

**What a test can notice**

* The clock goes back with the machine. A test that compares its time
  with the outside sees the difference.
* Random numbers can repeat, because the generator's state goes back too.
* `fsync` does not reach the real disk while marked. Do not time or
  test durability there.
* Open `exec` sessions and other connections from outside end.
* Timed tests can fail. [One stopwatch test](evidence/phase-6/README.md#the-whole-tortoise-orm-suite)
  took 6.5 seconds in a shuffled plain run and about 30 after a rewind.

**What it costs**

* Every test repeats the setup it does after the mark. If that is a new
  database, a rewind per test is far slower than a plain run.
* Each marked machine can take up to 128 MiB of host memory for clean
  copies of busy pages, besides what its tests change.
* Running plain and rewinding for failures misses tests that pass only
  because of an earlier one. Only a rewind before every test shows them.
* More machines help tests that wait. In our lab they gave
  [1.55 times the work on eight machines](evidence/phase-6/README.md#when-do-more-forks-pay)
  for tests that touch new memory, and nothing for tiny ones.

**What the checks cover**

* `--prove` does not look at the disk. [Separate full reads](evidence/phase-3/README.md)
  checked that the disk comes back.

**When something breaks**

* A failed or unanswered rewind means the machine is thrown away.
* A machine that was ever marked does not get its disk back when the
  storage server restarts, [not after unmark either](evidence/phase-6/README.md#a-lost-connection-after-a-mark).
  An ordinary machine reconnects.
* If the program that controls a run disappears, its machine is lost.
* The guest is trusted. The shared notebook is no security boundary
  against hostile tests. Use a disposable server.

## What is new, and what is not

Rewinding a virtual machine in place is not new. [Nyx and Nyx-Net](https://arxiv.org/abs/2111.03013)
do it for fuzzing, and [Groundhog](https://arxiv.org/abs/2205.11458)
does it for single processes between serverless requests. New here is
the operation in virtax, on its layered memory and with a writable root
disk, and its use to separate and explain failures in ordinary test
suites.

## Evidence

Every number above links to a page with the setup, the raw logs, the
failures and a command that recomputes it. [The index](evidence/README.md)
lists all of them.

## License

The code in this repository is under the [Apache License 2.0](LICENSE).
Our changes to virtax keep the licenses of the files they touch. Most
of virtax's core is [source available for noncommercial use](https://github.com/hicksonhaziel/virtax/blob/mulligan/LICENSE)
with exceptions, so read that before you use it at work.
