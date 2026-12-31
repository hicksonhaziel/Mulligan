<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/logo-dark.svg">
    <img src=".github/assets/logo-light.svg" alt="Mulligan" width="270">
  </picture>
</p>

<p align="center">
  <b>Why does a test pass alone and fail in the suite?</b><br>
  Mulligan rewinds a whole virtax machine to find the change that caused the failure.
</p>

In the [shop](examples/leaky-suite/test_shop.py), `test_sale` leaves
`prices["tea"]` at **2** instead of **3**. Restore just that price
and the receipt passes **5/5**. Start clean, set just that price to 2,
and the [same failure comes back 5/5](evidence/causes/README.md).

[![Seven recorded trials from one mark. The sale changes the price. Undo and replay explain the failure. One proposed edit passes the receipt by breaking the sale. Restoring the price in finally passes both.](.github/assets/receipt.svg)](evidence/repairs/README.md#replay-the-recording)

<sub>[Step through the recording](evidence/repairs/README.md#replay-the-recording) ·
[Read all 96 returns](evidence/repairs/logs/virtax/returns.raw) ·
[Run the review on GitHub](docs/mcp.md#run-the-review-on-github) ·
[See all 24 orders](evidence/repairs/README.md#every-order-on-github)</sub>

## Five minutes to spare? Open these five

1. [Pick a patch](#try-it). Run the process demo on GitHub and check the recorded VM trials.
2. [Four changes, one failure](evidence/causes/README.md#four-changes-one-failure). A Python value, a file, a PostgreSQL row and a setting all have to change.
3. [A real suite](evidence/causes/README.md#a-package-in-the-wrong-temporary-directory). Tortoise ORM leaves the wrong package cached.
4. [One job inside virtax](docs/architecture.md#one-job). See what goes back and how the result gets out.
5. [The mistakes we planted](evidence/phase-7/README.md#nine-deliberate-mistakes). One escaped detection in the lab and needed a different machine.

## What virtax does

Mulligan adds `mark` and `rewind` to [virtax](https://github.com/boxd-sh/virtax).
The return point is **inside an already collected pytest session**.
A database can be running, a fixture can be open and the failure can
depend on both. One trial can run a whole sequence of tests. Use
[trusted tests](docs/security.md) on a disposable worker.

| Part | What it does for this experiment | What could go wrong without it |
|---|---|---|
| [virtax_host](docs/architecture.md#why-a-rewind-is-quick) | Its existing memory layers freeze the mark. We drop private pages and copy back the busy ones we keep. | A changed Python object could survive into the next trial. |
| [virtax-vmm](docs/state.md) | Our monitor parks the guest and restores KVM state, timers, interrupt controllers and device queues together. | The guest could see an expired timer or a completion from the discarded run. |
| [Storage server](evidence/phase-3/README.md) | Our scratch map holds writes above the marked disk. Returning clears that map. | A committed row could outlive the trial that wrote it. |
| [virtax-worker](docs/notebook.md#installed-command-mode) | It starts the monitor with a local run channel and [refuses to reattach a marked disk](evidence/phase-6/README.md#a-lost-connection-after-a-mark). | Losing the storage connection could reopen the disk without its scratch layer. |
| [Notebook and guest agent](docs/notebook.md) | A shared memory region outside guest RAM carries numbered jobs and replies across the return. | The rewind would erase the verdict along with the change. |

## Three engineering questions

| [Judging criterion](https://virtax.dev/hackathon/#rules) | Where to look |
|---|---|
| What does this add to virtax? | [In-place rewind](docs/design.md) with a test runner that can intervene between tests and [try a repair from the same mark](docs/mcp.md). |
| What makes it hard? | [RAM ownership, processor state, clocks and storage](docs/state.md) must all agree before another instruction runs. Even a [guest kernel panic](evidence/phase-7/README.md) can be a trial outcome. |
| How is it checked? | [21,016 recorded returns](evidence/phase-7/README.md#21016-returns), [independent guest controls](evidence/causes/README.md#repeat) and [one offline command](#check-it-yourself). The [limits](#limits) include a disk mistake the next job had to catch. |

## Why replay the change?

If undoing a change fixes the test, the change might still be only
part of the cause. In the [PostgreSQL example](evidence/causes/README.md#four-changes-one-failure)
undoing **any one** of four changes made the test pass. From a clean
mark all 14 smaller nonempty combinations passed, too. Only the full
set produced the original failure.

Mulligan checks for changes in the absence of any test, narrows the
earlier tests, then tries undo and replay. An unrelated assertion, a
missing observation or an outcome that drifts can leave the answer
[unknown](evidence/causes/README.md#the-cases-that-must-fail).
[What can be observed and changed](docs/changes.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/loop-dark.svg">
  <img src=".github/assets/loop-light.svg" alt="One prepared machine is marked. Each test starts at the mark and sends its result to a notebook outside the machine. A rewind undoes the test.">
</picture>

## What it finds

A previous migration test in Tortoise ORM left `sys.modules["cli_app"]`
pointing to a temporary package. Removing just that entry let
[all 16 CLI tests pass](evidence/causes/README.md#a-package-in-the-wrong-temporary-directory).
Restoring only the stale package search path in a clean machine
reproduced the same failure. The victim also passed after cleanup in
[the full order](evidence/causes/README.md#a-good-explanation-can-still-leave-a-repair-in-doubt),
but an earlier timing test disagreed. The full repair remains unconfirmed.

We also tried [20 published pairs and 12 release modules](evidence/projects/README.md).
Eleven pairs reproduced. Three had a two-way explanation on the first
run. A [fourth](evidence/projects/followup.md#mdutils) left Python inside a
deleted directory. In [ljson](evidence/projects/followup.md#ljson) every
undo passed, but replay never produced the same failure.

In a separate experiment, we shuffled the 2,579 tests of [Tortoise ORM](https://github.com/tortoise/tortoise-orm),
a Python project with a PostgreSQL suite, in two ways.

| | Result | Time |
|---|---|---:|
| Plain run, one process | [19 results change](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) in each order. One is a stopwatch test, 18 depend on earlier tests | 72 s |
| Rewind before every test | [Both orders agree](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) on all 2,579 results | [15 min](evidence/phase-6/README.md#a-higher-limit-for-hot-pages) on six machines, for one order. An earlier build took 48 and 55 min for the two |
| **Plain run, then rewind for its 29 failures** | [14 no longer fail](evidence/phase-6/README.md#a-higher-limit-for-hot-pages), one of them a test that is normally skipped | 122 s on one machine |
| `why` for one failure with 2,099 tests before it | [The two tests that cause it](evidence/phase-6/README.md#one-failure-from-its-full-history), after 55 tries | 469 s |

For a first pass on a large suite, use the third row. **Rerun only the
failures from the mark.** If a test passes on its own, ask Mulligan to
look for a sequence that reproduces its failure. A timing change can
also make a failure disappear.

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

Read these measurements with four limits in mind.

- **It is a nested lab**, a virtual machine inside a virtual machine inside a
  virtual machine. New pages come slowly there, at about
  [5,000 a second](evidence/phase-6/README.md#when-do-more-forks-pay). We have
  no numbers from a plain server.
- A replacement can start on another server and keep its network. A rewind
  stays on one server and requires a guest without a network device.
- **The first three rewinds took about 200 ms**, while the monitor learned
  which pages to keep.
- The file is small and in memory. A test that writes a lot
  [costs more to undo](evidence/phase-5/README.md).

## Does it stay right?

| [Test](evidence/phase-7/README.md) | Result |
|---|---|
| 21,016 rewinds, on three marks | 0 wrong answers. 754 full comparisons of memory, processors and devices found no difference |
| [Filesystem loss, a dropped database, a stopped PostgreSQL process, a kernel panic and a forced reboot](evidence/phase-7/README.md#five-disasters-20-times-each), 20 times each | 100 of 100 back, with the right rows, and a file read again from disk |
| Nine mistakes planted in our own code | Seven stopped before another job ran. One was seen by the next job. The ninth cannot show in our lab. **[A test of its own on GitHub's machines](evidence/translations/README.md) catches it** |

The last one is a skipped flush of the processor's address translations. No
check during a run would see it, so it has a test of its own. That test calls
the function that restores a processor, in a small guest. It is not a whole
rewind. On four of GitHub's machines, Intel and AMD, the guest read wrong memory
in 1,000 of 1,000 rounds without our flush, and in none of 2,000 with it. Our
lab hides the mistake, most likely because
[the system underneath flushes](evidence/clean-install/README.md#the-flush-underneath)
whenever a nested guest is entered or left.

The monitor missed [a stale disk block](evidence/phase-7/README.md#nine-deliberate-mistakes)
that the next job read. The full RAM comparison does not read disk contents.

## Try it

### On GitHub

Fork this repository, enable Actions and open **Actions → review → Run workflow**.
[Pick a patch](docs/mcp.md#run-the-review-on-github). The MCP client tries
all three using process forks and compares the results with the
[installed VM recording](evidence/repairs/README.md). Plain pytest then
runs each version in every possible order.
[Only the third edit passed all six](evidence/repairs/README.md#every-order-on-github).
Download `shop-review` and open `shop.html` to step through the recorded returns.

The [separate hosted VM run](evidence/try/README.md) reached processor
verification and stopped before a verdict. Use an [installed worker](#with-an-installed-worker)
for a live rewind.

### On Linux without a VM

On Linux with Python 3.11 or later, use a trusted suite and an ordinary
user account. On Debian and Ubuntu the `python3-venv` package supplies
the virtual environment tools.

```sh
git clone https://github.com/hicksonhaziel/Mulligan.git
cd Mulligan
python3 -m venv .venv
.venv/bin/python -m pip install ./pytest-mulligan
.venv/bin/mulligan local examples/leaky-suite --prove
```

Expect **exit 1**. The order really contains a failing test. The report
names `test_sale`, shows the tea price changing from 3 to 2, and checks
both directions. This control forks a process. The operating system,
database and external files are shared.

[Try the three source edits over MCP](docs/mcp.md) with the optional
extra. The [recorded run](evidence/repairs/README.md) shows why the
receipt passing five times still leaves one edit rejected.

### With an installed worker

[Install on a disposable server](docs/install.md) with virtax 0.1.25.
[Build the agent](docs/install.md#1-build), install the Python package as
above and run from the source tree on that server. This [one command](docs/pytest.md)
creates, prepares and retires one machine and disk.

```bash
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove --verify-every 10
```

`--prove` asks the pytest client to test a cause. `--verify-every 10`
asks the VMM to compare all guest RAM every tenth return.
[Recorded results and the sale-free control](evidence/causes/README.md)
show what to expect. For arbitrary command jobs, see [the notebook](docs/notebook.md#prepare-a-machine-for-jobs).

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
   with the mark. A full return check compares all guest RAM too. At the first difference
   the machine stays stopped.

If any step of a rewind fails after parking, the machine never runs again. It
stays parked. [Architecture](docs/architecture.md) follows one job through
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

- **Start:** [Install](docs/install.md) · [Python](docs/python.md) · [TypeScript](docs/typescript.md) · [pytest](docs/pytest.md) · [MCP](docs/mcp.md)
- **Understand:** [Architecture](docs/architecture.md) · [Rewind, step by step](docs/design.md) · [State that goes back](docs/state.md) · [Notebook](docs/notebook.md) · [`why`](docs/why.md) · [Proving changes](docs/changes.md)
- **Judge:** [Security](docs/security.md) · [Benchmarks](docs/benchmarks.md) · [Evidence](evidence/README.md) · [Decisions](docs/decisions)
- **Work on it:** [Contributing](CONTRIBUTING.md) · [The lab](docs/lab.md)

## Check it yourself

```sh
./check
```

With the [build tools](CONTRIBUTING.md), this builds the programs, runs
the tests and [recomputes the published results](evidence/README.md)
from their raw logs. To check only the recordings, run `evidence/replay`
with Bash and Python 3.11 or later. Neither command starts a VM.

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

- A full RAM check does not read the disk. [Separate full reads](evidence/phase-3/README.md)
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

[Boxd checkpoints](https://docs.boxd.sh/guides/automations/managing-machines)
save a machine before an experiment. [LayerCI](https://webapp.io/blog/layerci-has-rebranded-to-webapp-io/index.html)
used memory snapshots to reuse test setup.
[Nyx and Nyx-Net](https://arxiv.org/abs/2111.03013)
reset machines for fuzzing, and [Groundhog](https://arxiv.org/abs/2205.11458) does it for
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
looks for tests that restore the state. [PolDet and ODRepair](docs/changes.md#related-work)
compare test state or repair polluted Java fields.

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
The [long correctness trials](evidence/phase-7/README.md) ran on
`f029a63f7`. The [state explanations](evidence/causes/README.md)
and [patch trials](evidence/repairs/README.md) use `86aaf6015`.

## License

The code in this repository is under the [Apache License 2.0](LICENSE). Our
changes to virtax keep the licenses of the files they touch. Most of virtax's
core is [source available for noncommercial use](https://github.com/hicksonhaziel/virtax/blob/mulligan/LICENSE)
with exceptions, so read that before you use it at work.
