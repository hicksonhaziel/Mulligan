<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/logo-dark.svg">
    <img src=".github/assets/logo-light.svg" alt="Mulligan" width="270">
  </picture>
</p>

<p align="center">
  <b>Why does a test pass alone and fail in the suite?</b><br>
  Mulligan rewinds a whole virtax machine to test what an earlier test left behind.
</p>

In the [shop](examples/leaky-suite/test_shop.py), `test_sale` leaves
`prices["tea"]` at **2** instead of **3**. Restore just that price
and the receipt passes **5/5**. Start clean, set just that price to 2,
and the [same failure comes back 5/5](evidence/repairs/README.md).

[![Seven recorded trials from one mark. The sale changes the price. Undo and replay explain the failure. One proposed edit passes the receipt by breaking the sale. Restoring the price in finally passes both.](.github/assets/receipt.svg)](evidence/repairs/README.md#replay-the-recording)

<sub>[Step through the recording](evidence/repairs/README.md#replay-the-recording) ·
[Check all 96 returns](evidence/repairs/logs/virtax/returns.raw) ·
[Try the three patches](docs/mcp.md)</sub>

<p align="center">
  <a href="#try-it"><b>Try it</b></a> ·
  <a href="#what-it-finds">What it finds</a> ·
  <a href="#what-a-rewind-costs">Cost</a> ·
  <a href="#does-it-stay-right">Correctness</a> ·
  <a href="#use-it-from-code">SDK</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/security.md">Security</a> ·
  <a href="evidence/README.md">Evidence</a> ·
  <a href="#limits">Limits</a>
</p>

<br>

Mulligan adds two operations, `mark` and `rewind`, to
[virtax](https://github.com/boxd-sh/virtax), a platform for fast microVMs.
Delete `/usr` in a marked machine, type `rewind`, and it is back:

```text
$ vx machine exec MACHINE -- sh -c 'cat /root/note; ls /etc | wc -l'
after
ls: /etc: No such file or directory

tool> rewind ok released=1358

$ vx machine exec MACHINE -- sh -c 'cat /root/note; ls /etc | wc -l'
before
35
```

<sup>Shortened from [the recorded run](evidence/phase-6/logs/final/first.log).</sup>

Memory, processors, devices, clocks and disk go back together. No reboot, no
new machine.

**In a hurry?** [What it finds](#what-it-finds) ·
[What our checks miss](#does-it-stay-right) ·
[Recount every result](#check-it-yourself) with `./check`, no virtual machine
needed.

## Why

A test can pass alone and fail in the suite, because an earlier test left
something behind: a row, a file, a changed setting. The usual cure is a clean
machine for every test. That is right and slow, so most suites share one
machine and live with failures that nobody can repeat.

Mulligan prepares the machine once, with the database started, the session
fixtures open and the tests collected, and marks it. Every test can then start
from that same instant, whatever the test before it did.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/loop-dark.svg">
  <img src=".github/assets/loop-light.svg" alt="One prepared machine is marked. Each test starts at the mark and sends its result to a notebook outside the machine. A rewind undoes the test.">
</picture>

## What it finds

We shuffled the 2,579 tests of [Tortoise ORM](https://github.com/tortoise/tortoise-orm),
a Python project with a PostgreSQL suite, in two ways.

| | Result | Time |
|---|---|---:|
| Plain run, one process | [19 results change](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) in each order. One is a stopwatch test, 18 depend on earlier tests | 72 s |
| Rewind before every test | [Both orders agree](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) on all 2,579 results | [15 min](evidence/phase-6/README.md#a-higher-limit-for-hot-pages) on six machines, for one order. An earlier build took 48 and 55 min for the two |
| **Plain run, then rewind for its 29 failures** | [14 no longer fail](evidence/phase-6/README.md#a-higher-limit-for-hot-pages), one of them a test that is normally skipped | 122 s on one machine |
| `why` for one failure with 2,099 tests before it | [The two tests that cause it](evidence/phase-6/README.md#one-failure-from-its-full-history), after 55 tries | 469 s |

The third row is how to use it. **Mulligan does not make a suite faster.** It
separates the failures that an earlier test or timing caused from those that
stay, and names the earlier test.

## What a rewind costs

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/runs-dark.svg">
  <img src=".github/assets/runs-light.svg" alt="Every one of 30 rewinds and 30 replacements until a file reads back. Rewind: median 23 ms, the first three about 200 ms. Replacement: median 641 ms.">
</picture>

<sup>All 60 runs, from the order until a file in the guest reads back. One
processor, 1 GiB, Alpine, in a nested lab. What this does not say is below.</sup>

| Measured | Median | Longest | Runs |
|---|---:|---:|---:|
| [Replace the machine from a saved point](evidence/phase-6/README.md#the-final-build-on-a-clean-install), virtax's own way, until a file reads back | 641 ms | 867 ms | 30 |
| [Rewind the same machine](evidence/phase-6/README.md#the-final-build-on-a-clean-install), until the same file reads back | 23 ms | 216 ms | 30 |
| The rewind order alone, in the same runs | 7 ms | 11 ms | 30 |
| [A small command job](evidence/phase-6/README.md#installed-trial) including its rewind, after the first five | 14 ms | 28 ms | 95 |

What that does not say:

- **It is a nested lab**, a virtual machine inside a virtual machine inside a
  virtual machine. New pages come slowly there, at about
  [5,000 a second](evidence/phase-6/README.md#when-do-more-forks-pay). We have
  no numbers from a plain server.
- **The two do different jobs.** A replacement can start on another server and
  keeps networks. A rewind can do neither.
- **The first three rewinds took about 200 ms**, while the monitor learned
  which pages to keep.
- The file is small and in memory. A test that writes a lot
  [costs more to undo](evidence/phase-5/README.md).

## Does it stay right?

| [Test](evidence/phase-7/README.md) | Result |
|---|---|
| 21,016 rewinds, on three marks | 0 wrong answers. 754 full comparisons of memory, processors and devices found no difference |
| `rm -rf /*`, `DROP DATABASE`, `kill -9` of PostgreSQL, a kernel panic and `reboot -f`, 20 times each | 100 of 100 back, with the right rows, and a file read again from disk |
| Nine mistakes planted in our own code | Seven stopped before another job ran. One was seen by the next job. The ninth cannot show in our lab. **[A test of its own on GitHub's machines](evidence/translations/README.md) catches it** |

The last one is a skipped flush of the processor's address translations. No
check during a run would see it, so it has a test of its own. That test calls
the function that restores a processor, in a small guest. It is not a whole
rewind. On four of GitHub's machines, Intel and AMD, the guest read wrong memory
in 1,000 of 1,000 rounds without our flush, and in none of 2,000 with it. Our
lab hides the mistake, most likely because
[the system underneath flushes](evidence/clean-install/README.md#the-flush-underneath)
whenever a nested guest is entered or left.

The one noticed late is a disk block, because `--prove` does not read the disk.

## Try it

**In a minute, without a virtual machine.** Needs Linux and Python 3.11 or
later. On Ubuntu and Debian, `sudo apt install python3-venv` first. A small
suite with a leak, run twice. The second time every test runs in a fork of the
prepared process.

```console
$ git clone https://github.com/hicksonhaziel/Mulligan && cd Mulligan
$ python3 -m venv .venv && . .venv/bin/activate
$ python -m pip install ./pytest-mulligan
$ examples/leaky-suite/run
$ pytest
..F                                                                      [100%]
FAILED test_shop.py::test_receipt - AssertionError: assert 2 == 3
1 failed, 2 passed in 0.01s

$ pytest -p mulligan.plugin --mulligan-fork
...                                                                      [100%]
3 passed in 0.02s
```

A fork undoes process memory only. The machine's memory, database and files
need the real thing.

**With a virtual machine.** [Install it on a disposable server](docs/install.md)
with virtax 0.1.25. The page ends with a first rewind by hand. Then
[run jobs](docs/notebook.md#prepare-a-machine-for-jobs) or
[find the leak in a pytest suite](docs/pytest.md#a-first-session-in-a-guest).

## Use it from code

The same three calls in both languages, on the server that runs the machine,
[as root](docs/install.md#4-the-same-from-code). Marks and jobs need
[two different settings](docs/notebook.md#installed-command-mode), and a
machine takes one mark or one run each time it starts.

**Python**

```python
from mulligan import Machine

machine = Machine("mch_...")

with machine.mark() as mark:
    ...            # break the guest
    mark.rewind()  # and take it back

with machine.run(["/bin/sh", "/job", "{test}"]) as jobs:
    reply = jobs.request("7")  # one job, from the mark
```

**TypeScript**

```ts
import { Machine } from "mulligan";

const machine = new Machine("mch_...");

await machine.marked(async (mark) => {
  // break the guest
  await mark.rewind(); // and take it back
});

const reply = await machine.jobs(["/bin/sh", "/job", "{test}"], (jobs) => jobs.request("7"));
```

[Python](docs/python.md) also sorts a pytest suite's failures and explains
them. [TypeScript](docs/typescript.md) has the calls above. Both have small
[examples](examples). Any other language can speak
[the line protocol](docs/notebook.md#adaptive-orders) of `mulligan-host`.

## How it works

1. **Mark.** The monitor parks the processors, saves them and the devices, and
   freezes memory as a layer. Later writes go to private pages. Disk writes go
   to a scratch map in the storage server.
2. **Run.** The test may drop the database or panic the kernel. Its result goes
   to a notebook that is not part of the machine's memory.
3. **Rewind.** The monitor parks the processors and drops the private pages.
   Pages that every test writes stay, with their marked bytes copied back. The
   scratch map is emptied. Processors, devices and clocks are put back, and the
   processors run on.
4. **Check.** Every rewind compares processors, devices and the pages it kept
   with the mark. `--prove` compares all of memory too. At the first difference
   the machine stays stopped.

If any step of a rewind fails after parking, the machine never runs again. It
is stopped, not half restored. [Architecture](docs/architecture.md) follows one job through
all the parts, and [State](docs/state.md) lists everything that goes back, with
the function that does it.

## The parts

| Part | Where it runs | Directory |
|---|---|---|
| `mulligan-host` | the server, beside virtax. Owns the job queue, the deadlines and the report | [`runner/`](runner) |
| `mulligan-agent` | inside the machine. Runs one job per mark | [`agent/`](agent) |
| The notebook | 4 MiB of memory that both can write and no rewind touches | [`notebook/`](notebook) |
| `pytest-mulligan` | Python client, pytest plugin and `why` | [`pytest-mulligan/`](pytest-mulligan) |
| `mulligan` | TypeScript client | [`sdk/typescript/`](sdk/typescript) |
| `virtax-vmm`, `virtax-worker` | the server. `mark`, `rewind` and the scratch disk | [our virtax fork](https://github.com/hicksonhaziel/virtax/tree/mulligan) |

virtax's memory module is used unchanged.

## Documentation

- **Start:** [Install](docs/install.md) · [Python](docs/python.md) · [TypeScript](docs/typescript.md) · [pytest](docs/pytest.md)
- **Understand:** [Architecture](docs/architecture.md) · [Rewind, step by step](docs/design.md) · [State that goes back](docs/state.md) · [Notebook](docs/notebook.md) · [`why`](docs/why.md)
- **Judge:** [Security](docs/security.md) · [Benchmarks](docs/benchmarks.md) · [Evidence](evidence/README.md) · [Decisions](docs/decisions)
- **Work on it:** [Contributing](CONTRIBUTING.md) · [The lab](docs/lab.md)

## Check it yourself

```sh
./check
```

One command builds everything here, runs the tests and
[recomputes the published results](evidence/README.md) from their raw logs. It
needs no virtual machine, and it cannot replace one: the logs come from
[the lab](docs/lab.md).

## Limits

**What a machine must look like**

- x86-64, one or two processors, a fixed amount of memory and one boot disk,
  booted by virtax from a container image. The
  [installed runs](evidence/phase-6/README.md#reproduce-on-an-isolated-install)
  use one processor. Two ran only [in the lab harness](evidence/phase-5/README.md).
- No network device. Tests that need the network do not work.
- One mark each time it starts. There is no going back to an older one.

**What a test can notice**

- The clock goes back with the machine. A test that compares its time with the
  outside sees the difference.
- [Random numbers can repeat](docs/security.md#random-numbers-repeat), because
  the generator's state goes back too.
- `fsync` does not reach the real disk while marked. Do not time or test
  durability there.
- Open `exec` sessions and other connections from outside end.
- Timed tests can fail. [One stopwatch test](evidence/phase-6/README.md#the-whole-tortoise-orm-suite)
  took 6.5 seconds in a shuffled plain run and about 30 after a rewind.

**What it costs**

- Every test repeats the setup it does after the mark. If that is a new
  database, a rewind per test is far slower than a plain run.
- Each marked machine can take up to 128 MiB of host memory for clean copies of
  busy pages, besides what its tests change.
- Running plain and rewinding for failures misses tests that pass only because
  of an earlier one. Only a rewind before every test shows them.
- More machines help tests that wait. In our lab they gave
  [1.55 times the work on eight machines](evidence/phase-6/README.md#when-do-more-forks-pay)
  for tests that touch new memory, and nothing for tiny ones.

**What the checks cover**

- `--prove` does not look at the disk. [Separate full reads](evidence/phase-3/README.md)
  checked that the disk comes back.

**When something breaks**

- A failed or unanswered rewind means the machine is thrown away.
- A machine that was ever marked does not get its disk back when the storage
  server restarts, [not after unmark either](evidence/phase-6/README.md#a-lost-connection-after-a-mark).
  An ordinary machine reconnects.
- If the program that controls a run disappears, its machine is lost.
- The guest is trusted to report its own result.
  [Security](docs/security.md) says what a hostile test could do.

## What is new, and what is not

Rewinding a virtual machine in place is not new. [Nyx and Nyx-Net](https://arxiv.org/abs/2111.03013)
do it for fuzzing, and [Groundhog](https://arxiv.org/abs/2205.11458) does it for
single processes between serverless requests. Other entries add rewind to
virtax too. [Rewind](https://github.com/iamrobertmoore/virtax-rewind) and
[virtax-rewind](https://github.com/0Smallcat0/virtax-rewind) both describe a
`vx` command and network support. The latter also
[recovers a crashed guest](https://github.com/0Smallcat0/virtax-rewind/blob/main/FUZZER.md).
[Another Rewind](https://github.com/BashaarJavaid/rewind) checks the state of
a machine with one processor. [RewindLens](https://github.com/alexandrubala/RewindLens)
replays events on forks to find which ones an incident needs.

Finding the earlier test has a history of its own.
[detect-test-pollution](https://pypi.org/project/detect-test-pollution/) finds
failing pairs. [iPFlakies](https://sites.google.com/view/ipflakies/home) also
looks for tests that restore the state.

Mulligan puts the return point inside a collected pytest session. A trial can
change Python objects, commit database rows and write files. The
[notebook](docs/notebook.md) carries the verdict out, then the same machine
returns to the same session for the next question. That is how we
[tested a pair of earlier tests](evidence/phase-6/README.md#one-failure-from-its-full-history)
with PostgreSQL running inside the machine.

**Made during the hackathon.** Everything in this repository, from 28 December
2026, and [our changes to virtax](https://github.com/hicksonhaziel/virtax/compare/144ec78e8...f029a63f7).
The rest of that fork is virtax's own work, and so is its last commit,
[their fix for new images](https://github.com/hicksonhaziel/virtax/commit/86aaf6015).
Everything measured before it ran on `f029a63f7` or an earlier commit.

## License

The code in this repository is under the [Apache License 2.0](LICENSE). Our
changes to virtax keep the licenses of the files they touch. Most of virtax's
core is [source available for noncommercial use](https://github.com/hicksonhaziel/virtax/blob/mulligan/LICENSE)
with exceptions, so read that before you use it at work.
