<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/logo-dark.svg">
    <img src=".github/assets/logo-light.svg" alt="Mulligan" width="330">
  </picture>
</p>

<p align="center">
  <b>Rewind a whole computer to find the change that broke one test.</b><br>
  Memory, processors, devices, clocks and disk go back together. No reboot, no new machine.
</p>

<p align="center">
  <a href="https://youtu.be/r5kTlPPUKUo"><b>Watch the film</b></a> ·
  <a href="https://mulligan.boxd.sh"><b>Break a real machine</b></a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#what-it-finds">What it finds</a> ·
  <a href="#give-it-to-your-coding-agent">MCP</a> ·
  <a href="#what-a-rewind-costs">Cost</a> ·
  <a href="#use-it-from-code">SDK</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/security.md">Security</a> ·
  <a href="evidence/README.md">Evidence</a>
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

Then it puts that to work. It finds the earlier test that broke yours, names
**the exact change** it left behind, and proves it in both directions.

## Why

A test passes alone and fails in the suite, because an earlier test left
something behind: a row, a file, a changed setting. The usual cure is a clean
machine for every test. That is right and slow, so most suites share one
machine and live with failures that nobody can repeat.

Mulligan marks a running machine **inside pytest**, with the tests collected
and the database open. Every experiment starts from that same instant, on the
same boot, whatever the one before it destroyed. **The machine forgets. The
host keeps the receipt.**

## Break it yourself

The [live demo](https://mulligan.boxd.sh) gives you a disposable Linux machine.
Delete its files, crash its kernel or open a shell and do worse. Then press the
yellow key. The page says the machine is back only after Linux has answered
**from inside**, and shows how long that took.

<a href="https://mulligan.boxd.sh">
  <img src=".github/assets/demo.webp" alt="The Mulligan demo page after deleting a machine's files. The computer on the page has burst apart. The text says that 3,023 of 3,030 watched files are gone and 7 are left. A yellow button says Rewind.">
</a>

<sup>The page playing back a real visit from 31 December 2026. It shows
recordings, and says so, when no machine is free. [How a visit
works](demo/README.md).</sup>

## Where the engineering is

| Start with | What you will see |
|---|---|
| [Four changes, one failure](#four-changes-one-failure) | A Python value, a file, a committed database row and a database setting, separated by experiment |
| [What we changed in virtax](https://github.com/hicksonhaziel/virtax/blob/mulligan/MULLIGAN.md) | The monitor and the storage server of our fork, file by file. virtax's kernel module is untouched |
| [Everything that goes back](docs/state.md) | Registers, interrupt controllers, device queues, clocks, memory and disk, each with its function and its check |
| [Nine mistakes we planted](#does-it-stay-right) | Which check caught each one, and the one that escaped our lab |
| [What it cannot do](#limits) | No network, one mark, a small set of machines, and failures it cannot explain |

## What it finds

**The exact change.** In [three small tests](examples/leaky-suite/test_shop.py),
tea costs 3. The sale is over, and the receipt still says 2. Mulligan says why:

```text
test_shop.py::test_receipt  reproduced
  after  test_shop.py::test_sale
  test_shop.prices["tea"]  3 -> 2
  alone passes  5/5
  after fails  5/5
  undo passes  5/5
  replay fails the same way  5/5
```

Put back **just the price** and the test passes. Start clean, change **just the
price**, and the same failure returns. Both must hold before Mulligan calls
it the cause.

**Or an honest "unknown".** Undo alone can fool you. In one case a flag fixed
the failure when undone, but replaying it failed at a different assertion, so
Mulligan [refused the explanation](evidence/causes/README.md#the-cases-that-must-fail).

**Two tests out of 2,099.** In a shuffled [Tortoise ORM](https://github.com/tortoise/tortoise-orm)
suite with PostgreSQL, one test fails that passes alone. Mulligan searched the
2,099 tests before it and [found the two that cause it](evidence/phase-6/README.md#one-failure-from-its-full-history),
in 55 tries and 469 seconds on one machine. Remove either one, or swap them,
and the failure is gone.

| All 2,579 Tortoise tests, shuffled | Result | Time |
|---|---|---:|
| Plain run, one process | [19 results change](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) in each order. One is a stopwatch test, 18 depend on earlier tests | 72 s |
| Rewind before every test | [Two orders agree](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) on all 2,579 results | 48 and 55 min |
| The same, after tuning | One order, on six machines | [15 min](evidence/phase-6/README.md#a-higher-limit-for-hot-pages) |
| **Plain run, then rewind for its 29 failures** | [14 no longer fail](evidence/phase-6/README.md#a-higher-limit-for-hot-pages). 13 pass, and one is normally skipped | 122 s on one machine |

The last row is how to use it. **Mulligan does not make a suite faster.** It
tells you which failures to believe, and why. A changed timing can also make a
failure go away.

### Four changes, one failure

One earlier test leaves four things behind: a Python value, a file, a committed
PostgreSQL row and a database setting. The next test fails. Which of them did it?

| Experiment, each from the same mark | Next test |
|---|---|
| Undo any of the four, alone or in any combination (all 15 ways) | passes |
| Start clean and replay one, two or three of them (all 14 ways) | passes |
| **Start clean and replay all four** | **the same failure, 5 of 5** |

Undoing alone would have blamed whichever change was tried first. It took both
directions to show that the failure needs all four. This ran in a virtual
machine with PostgreSQL open, where one rewind has to take back Python's memory,
a file, a committed row and a live session at once.
[The experiment](evidence/causes/README.md#four-changes-one-failure) ·
[the tests](examples/postgres/test_prices.py) ·
[every trial](evidence/causes/logs/postgres/result.jsonl)

### In other people's code

Of [20 published pairs of tests](evidence/projects/README.md),
11 still reproduced. Three of those were explained in both directions on the first run,
and [a fourth](evidence/projects/followup.md#mdutils) after we taught it to
watch the working directory. The other seven stay unexplained. In Tortoise ORM, a migration test
[left a temporary package](evidence/causes/README.md#a-package-in-the-wrong-temporary-directory)
in `sys.modules`. Without that entry, 16 of 16 command line tests pass. A timing
test changed too in the full order, so the [repair stays
unconfirmed](evidence/causes/README.md#a-good-explanation-can-still-leave-a-repair-in-doubt).

## Give it to your coding agent

The obvious way to stop charging 2 is to charge 3. It fixes the receipt and
breaks the sale. The [MCP server](docs/mcp.md) lets an agent ask for the cause,
try several edits from the same mark, and see **every test in the order**, without
touching your checkout:

| Edit | Receipt | Sale |
|---|---:|---:|
| Charge 3 | 5/5 | **0/5** |
| Leave 4 at the end | **0/5** | 5/5 |
| **Restore the old price in `finally`** | 5/5 | 5/5 |

Only the last one fixes the receipt and keeps the discount.
[The recorded run](evidence/repairs/README.md) took 96 rewinds of a virtual
machine. Its client picks the edits with a [short rule](examples/agent/try_shop.py),
not a language model. Try the same thing locally after the [setup](#try-it), with no
API key:

```sh
.venv/bin/python -m pip install './pytest-mulligan[mcp]'
.venv/bin/python examples/agent/try_shop.py --local
```

[Connect your own agent](docs/mcp.md#connect-a-client).

## Try it

**In a minute, without a virtual machine.** Needs Linux and Python 3.11 or
later, and an account without root. On Ubuntu and Debian, `sudo apt install python3-venv` first.

```sh
git clone https://github.com/hicksonhaziel/Mulligan.git && cd Mulligan
python3 -m venv .venv
.venv/bin/python -m pip install ./pytest-mulligan
.venv/bin/mulligan local examples/leaky-suite --prove
```

It prints the report [above](#what-it-finds) and ends with exit code 1, because
the suite really contains a failing test. Here each test runs in a fork of the
prepared process. A fork undoes process memory only. The machine's memory,
database and files need the real thing.

**On GitHub, without installing anything.** Fork this repository, enable
Actions and open **Actions → review → Run workflow**. It tries
[three repairs](docs/mcp.md#run-the-review-on-github) of the shop with process
forks, runs each in every order of the tests, and checks them against
[the recorded machine](evidence/repairs/README.md).

**On GitHub, with a real virtual machine.** In the same fork, open
**Actions → try → Run workflow** and leave the field empty. It installs virtax
on GitHub's own machine, rewinds a guest 65 times and names the price. That
takes about 30 minutes, or [read a finished run](evidence/try/README.md).

**With a virtual machine.** [Install it on a disposable server](docs/install.md)
with virtax 0.1.25. The page ends with a first rewind by hand. Then
[one command](docs/pytest.md) prepares a machine, runs a suite in it, explains
the failures and removes it:

```sh
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove --verify-every 10
```

`--prove` tests a change in both directions. `--verify-every 10` compares all of
the machine's memory with the mark at every tenth rewind. Run only
[tests you trust](docs/security.md).

## How it works

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/rewind-dark.svg">
  <img src=".github/assets/rewind-light.svg" alt="A table in three steps: mark, one job, rewind. The job changes processors, devices, clocks, memory and disk, and the rewind puts all of them back. The notebook is outside the mark and keeps the result of the job.">
</picture>
</p>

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
   with the mark. On request it compares all of memory too. At the first
   difference the machine stays parked.

If any step of a rewind fails after parking, the machine never runs again. It
stays parked, not half restored. [Architecture](docs/architecture.md) follows one job through
all the parts, and [State](docs/state.md) lists everything that goes back, with
the function that does it.

## The parts

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/parts-dark.svg">
  <img src=".github/assets/parts-light.svg" alt="Your program sends jobs to mulligan-host, which writes them to the notebook. The agent in the machine reads them there, runs one job and rings the monitor, virtax-vmm. The monitor rewinds the machine with the kernel module for memory and the storage server for the disk.">
</picture>
</p>

| Part | Where it runs | Directory |
|---|---|---|
| `mulligan-host` | the server, beside virtax. Owns the job queue, the deadlines and the report | [`runner/`](runner) |
| `mulligan-agent` | inside the machine. Runs one job per mark | [`agent/`](agent) |
| The notebook | 4 MiB of memory that both can write and no rewind touches | [`notebook/`](notebook) |
| `pytest-mulligan` | Python client, pytest plugin, MCP server and `why` | [`pytest-mulligan/`](pytest-mulligan) |
| `mulligan` | TypeScript client | [`sdk/typescript/`](sdk/typescript) |
| `virtax-vmm`, `virtax-worker` | the server. `mark`, `rewind` and the scratch disk | [our virtax fork](https://github.com/hicksonhaziel/virtax/blob/mulligan/MULLIGAN.md) |

virtax's memory module is used unchanged.

## What a rewind costs

We timed virtax's own rollback example and our in-place rewind through
the same check. The guest had to read back a small file. One processor,
1 GiB, Alpine, in a nested lab on the [earlier core](evidence/phase-6/README.md#the-final-build-on-a-clean-install).

| Task | Median (ms) | Max (ms) |
|---|---:|---:|
| [Replace and read](evidence/phase-6/logs/final/replacement.log) · 30 runs | 641 | 867 |
| [Rewind and read](evidence/phase-6/logs/final/rewind.log) · 30 runs | 23 | 216 |
| [Rewind alone](evidence/phase-6/logs/final/rewind.log) in those same trials · 30 runs | 7 | 11 |
| [Small job plus rewind](evidence/phase-6/README.md#installed-trial) after five warm-ups · 95 runs | 14 | 28 |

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

| On [the current core](evidence/phase-7/README.md#again-on-the-fixed-core), `b273f3592` | Result |
|---|---|
| [10,000 rewinds](evidence/phase-7/fixed/long-prove.log) with one large job in 100 | 0 wrong answers, 500 full comparisons |
| [Five disasters, 20 times each](evidence/phase-7/fixed/scenes.log) · delete files, drop the database, kill PostgreSQL, panic the kernel, reboot | 100/100 back, 200 full comparisons |

The [older run](evidence/phase-7/README.md) covered 21,016 returns on three
marks and 754 full comparisons. We also [planted nine mistakes](evidence/phase-7/README.md#nine-deliberate-mistakes).
Seven were caught before another job ran. A stale disk block got through
to the [next job](evidence/phase-7/logs/faults-scratch.log). Even a full
comparison leaves out disk, which has [separate read tests](evidence/phase-3/README.md).

**One mistake escaped the lab entirely.** We left out a flush of the
processor's address translations. A [dedicated test](evidence/translations/README.md)
on four GitHub machines, Intel and AMD, read wrong memory in 1,000 of
1,000 rounds without our flush and none of 2,000 with it. It exercises
processor restore in a small guest. A [flush underneath](evidence/clean-install/README.md#the-flush-underneath)
probably hides the mistake in the nested lab.

<details>
<summary><b>Which check caught each mistake?</b></summary>

| Mistake | What caught it |
|---|---|
| A private page left behind | [Page ownership](evidence/phase-7/logs/faults-plain.log#L1), even when the bytes matched |
| A kept page left dirty | [Comparing it with the mark](evidence/phase-7/logs/faults-plain.log#L2) |
| One wrong register bit | [Reading the processor state back](evidence/phase-7/logs/faults-plain.log#L3) |
| One wrong bit in a model-specific register | [Checking the register](evidence/phase-7/logs/faults-plain.log#L4) |
| A disk queue one place off | [Checking the device position](evidence/phase-7/logs/faults-plain.log#L5) |
| Clock restored wrongly, three ways | [Clock and memory checks](evidence/phase-7/logs/faults-plain.log#L7-L9) before the next job |
| A reply from an older job | [Checking the job number](evidence/phase-7/logs/faults-other.log#L2-L3) |
| A stale disk block | [The next job's disk read](evidence/phase-7/logs/faults-scratch.log), outside the rewind checks |
| No translation flush | [Nothing in the lab](evidence/phase-7/logs/faults-plain.log#L6). [All four GitHub machines](evidence/translations/README.md) showed wrong reads in the separate test. |

We repeated the monitor checks on the current core
[with](evidence/phase-7/fixed/faults-prove.log) and
[without](evidence/phase-7/fixed/faults-plain.log) a full memory comparison.
The same fault escaped both times.

</details>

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

cmd = ["/bin/sh", "/job", "{test}"]
with machine.run(cmd) as jobs:
    reply = jobs.request("7")
```

**TypeScript**

```ts
import { Machine } from "mulligan";

const machine = new Machine("mch_...");

await machine.marked(async (mark) => {
  // break the guest
  await mark.rewind(); // and take it back
});

const cmd = ["/bin/sh", "/job", "{test}"];
const reply = await machine.jobs(
  cmd, (jobs) => jobs.request("7")
);
```

[Python](docs/python.md) also sorts a pytest suite's failures and explains
them. [TypeScript](docs/typescript.md) has the calls above. Both have small
[examples](examples). Any other language can speak
[the line protocol](docs/notebook.md#adaptive-orders) of `mulligan-host`.

## Documentation

- **Start:** [Install](docs/install.md) · [Python](docs/python.md) · [TypeScript](docs/typescript.md) · [pytest](docs/pytest.md) · [MCP](docs/mcp.md)
- **Understand:** [Architecture](docs/architecture.md) · [Rewind, step by step](docs/design.md) · [State that goes back](docs/state.md) · [Notebook](docs/notebook.md) · [`why`](docs/why.md) · [Proving a change](docs/changes.md)
- **Judge:** [Security](docs/security.md) · [Benchmarks](docs/benchmarks.md) · [Evidence](evidence/README.md) · [Decisions](docs/decisions)
- **Work on it:** [Contributing](CONTRIBUTING.md) · [The lab](docs/lab.md)

## Check it yourself

```sh
./check
```

One command builds everything here, runs the tests and
[recomputes the published results](evidence/README.md) from their raw logs. It
needs the [build tools](CONTRIBUTING.md) and no virtual machine, and it cannot
replace one: the logs come from [the lab](docs/lab.md). For the logs alone,
`evidence/replay` needs only Bash and Python 3.11.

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

- The full comparison does not look at the disk. [Separate full reads](evidence/phase-3/README.md)
  checked that the disk comes back.

**When something breaks**

- A failed or unanswered rewind means the machine is thrown away.
- A machine that was ever marked does not get its disk back when the storage
  server restarts, [not after unmark either](evidence/phase-6/README.md#a-lost-connection-after-a-mark).
  An ordinary machine reconnects.
- If the program that controls a run disappears, its machine is lost.
- The guest is trusted to report its own result.
  [Security](docs/security.md) says what a hostile test could do.

## Prior work and our contribution

[Nyx and Nyx-Net](https://arxiv.org/abs/2111.03013)
rewind VMs in place for fuzzing. [Groundhog](https://arxiv.org/abs/2205.11458) restores
single processes between serverless requests. [LayerCI](https://webapp.io/blog/layerci-has-rebranded-to-webapp-io/index.html)
used memory snapshots to reuse test setup. [boxd checkpoints](https://boxd.sh/blog/boxd-101)
let you take one machine back to an earlier state. The [virtax rollback example](docs/benchmarks.md)
replaces a machine from a snapshot.

Other hackathon entries also add in-place rewind to virtax, including [Rewind](https://github.com/iamrobertmoore/virtax-rewind),
[virtax-rewind](https://github.com/0Smallcat0/virtax-rewind) and
[another Rewind](https://github.com/BashaarJavaid/rewind). By their own pages,
the first two work through `vx` and keep the network, which Mulligan does not,
and the second also [recovers a crashed guest](https://github.com/0Smallcat0/virtax-rewind/blob/main/FUZZER.md).
[RewindLens](https://github.com/alexandrubala/RewindLens) replays events on
forks to find which ones an incident needs.

[detect-test-pollution](https://pypi.org/project/detect-test-pollution/) and
[iPFlakies](https://sites.google.com/view/ipflakies/home) find earlier tests by
rerunning Python suites. [PolDet and ODRepair](docs/changes.md#related-work)
compare or repair the state between Java tests.

**Mulligan joins the two and tests the change itself.** The mark lies inside a pytest session that has already
collected its tests, with the database running. One trial can change Python
objects, commit rows and write files, carry its result out past the rewind, and
leave the same session ready for the next question.

**Made during the hackathon.** We started Mulligan on 28 December 2026.
Our changes to virtax are [the core](https://github.com/hicksonhaziel/virtax/compare/144ec78e8...f029a63f7)
and [a fix for GitHub's processors](https://github.com/hicksonhaziel/virtax/compare/86aaf6015...b273f3592).
The rest of that fork is virtax's own work, and so is the commit between the two,
[their fix for new images](https://github.com/hicksonhaziel/virtax/commit/86aaf6015).
The [long correctness trials](evidence/phase-7/README.md) ran on `f029a63f7`,
and [part of them again](evidence/phase-7/README.md#again-on-the-fixed-core) on
`b273f3592`, which you get today. The [state explanations](evidence/causes/README.md)
and [patch trials](evidence/repairs/README.md) use `86aaf6015`.

## License

The code in this repository is under the [Apache License 2.0](LICENSE). Our
changes to virtax keep the licenses of the files they touch. Most of virtax's
core is [source available for noncommercial use](https://github.com/hicksonhaziel/virtax/blob/mulligan/LICENSE)
with exceptions, so read that before you use it at work.
