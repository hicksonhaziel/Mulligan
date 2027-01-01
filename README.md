<h1 align="center">Mulligan</h1>

<p align="center">
  <strong>Rewind a whole computer to find the change that broke one test.</strong>
</p>

<p align="center">
  <a href="https://mulligan.boxd.sh"><strong>Break&nbsp;a&nbsp;real&nbsp;machine</strong></a> ·
  <a href="#try-it">Try&nbsp;locally</a><br>
  <a href="#run-it-on-github">Actions</a> ·
  <a href="#a-repair-that-passes-the-wrong-test">MCP</a> ·
  <a href="#under-the-key">virtax</a> ·
  <a href="evidence/README.md">Evidence</a>
</p>

**Tea costs 3. The sale is over. Why does the receipt still say 2?**

In [three small Python tests](examples/leaky-suite/test_shop.py), the receipt
passes on its own. Run the sale first and it fails. Mulligan finds the test
that changed the price, puts back **just the price**, then asks a harder
question. Can that one change break the receipt again, starting clean?

```text
test_shop.py::test_receipt  reproduced
  after  test_shop.py::test_sale
  test_shop.prices["tea"]  3 -> 2
  alone passes  5/5
  after fails  5/5
  undo passes  5/5
  replay fails the same way  5/5
```

[Follow four jobs](#why-the-answer-survives) or [turn the price dial](https://mulligan.boxd.sh/#proof)
to inspect [the proof](evidence/causes/README.md). If replay trips a different
assertion, the answer is [**unknown**](#when-the-answer-is-unknown).

Mulligan adds `mark` and `rewind` to [virtax](https://github.com/boxd-sh/virtax).
Mark a running virtual machine **inside pytest**, with its tests collected
and its database open. Try an order. Rewind memory, processors, devices,
clocks and disk together. A notebook outside the guest keeps the answer.
The next experiment starts in the same session, on the same boot.

## Try it

**Linux, Python 3.11 or newer.** From an unprivileged account, run the shop.
Debian and Ubuntu may need `sudo apt install python3-venv` first.

```sh
git clone https://github.com/hicksonhaziel/Mulligan.git && cd Mulligan
python3 -m venv .venv
.venv/bin/python -m pip install ./pytest-mulligan
.venv/bin/mulligan local examples/leaky-suite --prove
```

Expect the report above and **exit 1**. The original order really failed.
Now give each test its own process with the [pytest plugin](docs/pytest.md#run-each-test-in-its-own-process).

```sh
.venv/bin/python -m pytest -p mulligan.plugin --mulligan-fork -q examples/leaky-suite/
```

All three pass. Both commands use [process forks](docs/pytest.md#without-a-machine).
The first also copies the test tree for each order. They run trusted code
on your computer. External state, including open database connections, can
still be shared.

### Run it on GitHub

Fork the repo, enable Actions in your fork and pick **Run workflow**.
Neither workflow needs a server or secrets from you.

- [**try**](.github/workflows/try.yml) · Leave the field empty. GitHub installs
  virtax, rewinds a **real VM 65 times**, finds the price and puts the original
  programs back. Allow about 30 minutes. [Intel and AMD logs, including the runs that stopped](evidence/try/README.md).
- [**review**](.github/workflows/review.yml) · Bet on a repair. The MCP client
  tries patches with process forks. The workflow checks its answers against a VM
  recording, then runs [all 24 orders](evidence/repairs/README.md#every-order-on-github)
  from scratch with plain pytest.

### Run your own machine

[Install on a disposable server](docs/install.md) with virtax 0.1.25.
Use [trusted tests](docs/security.md). From this repository on that worker,
[one command](docs/pytest.md) prepares a guest, runs the suite, investigates
the failures and removes the guest.

```sh
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/mulligan run docker.io/library/python:3.12-slim examples/leaky-suite \
  --agent ~/mulligan/mulligan-agent --prove --verify-every 10
```

`--prove` tests a proposed explanation in both directions.
`--verify-every 10` independently compares **all guest RAM** with the mark
on every tenth return. [What gets checked](docs/state.md).

## Why the answer survives

**The machine forgets. The host keeps the receipt.**

[Four consecutive jobs](evidence/repairs/logs/virtax/trials.jsonl)
started with tea at 3. The receipt passed alone and failed after the
sale. Job 46 undid just the price change. Job 47 skipped the sale and set
the price to 2. The same assertion failed.

![From one mark. Job 44 passes alone, 45 fails after the sale, 46 passes on undo and 47 fails on replay.](.github/assets/mark.svg)

A [4 MiB notebook](docs/notebook.md) sits outside the mark. The guest
writes its answer there and rings a bell. While the guest is parked,
virtax rewinds and checks it. Only then does the host read the answer
and write the next question.

[Four returns in the monitor log](evidence/repairs/logs/virtax/returns.raw#L44-L47) · [Follow one job](docs/architecture.md#one-job) · [Check the diagram](tools/receipt.py)

## A repair that passes the wrong test

The [Model Context Protocol server](docs/mcp.md) gives a coding agent a way to test a patch
without editing your checkout. It can explain a failure, try several edits
from one mark and compare **every test in the order** with an unedited run.

The obvious way to stop charging 2 is to charge 3. It fixes every receipt.
[Compare the three patches](https://mulligan.boxd.sh/#agent) over five runs each.

| Edit | Receipt | Sale |
|---|---:|---:|
| Charge 3 | 5/5 | **0/5** |
| Leave 4 at the end | **0/5** | 5/5 |
| Restore the old price in `finally` | 5/5 | 5/5 |

Only the last edit keeps the discount and fixes the receipt in this order.

[96 VM returns](evidence/repairs/README.md) · [Exact diffs](evidence/repairs/logs/virtax/result.jsonl) · [Every trial](evidence/repairs/logs/virtax/trials.jsonl)

[Connect your agent](docs/mcp.md#connect-a-client) or try the example locally. A [short rule](examples/agent/try_shop.py)
chooses the edits from the two prices. No model or API key is required.

```sh
.venv/bin/python -m pip install './pytest-mulligan[mcp]'
.venv/bin/python examples/agent/try_shop.py --local
```

The client checks the untouched suite again. The original failure still
reproduces. It closes the session and prints the surviving diff.

<details>
<summary><b>See the change that keeps the discount</b></summary>

```diff
 def test_sale():
-    prices["tea"] -= 1
-    assert prices["tea"] == 2
+    previous_value = prices["tea"]
+    try:
+        prices["tea"] -= 1
+        assert prices["tea"] == 2
+    finally:
+        prices["tea"] = previous_value
```

</details>

When collected from scratch, the repair passes [all six orders](evidence/repairs/README.md#every-order-on-github).

## From 2,099 earlier tests to two

In a shuffled [Tortoise ORM](https://github.com/tortoise/tortoise-orm)
suite with PostgreSQL, `test_explain_format_text` fails. It passes alone
20 times. Which earlier tests does it need to fail?

```text
test_explain_option_false
  ↓ opens a shared context
test_schema
  ↓ resets it
test_explain_format_text
  × no default connection
```

[Step through the search](https://mulligan.boxd.sh/#scale). It took
[55 trials and 469 seconds](evidence/phase-6/README.md#one-failure-from-its-full-history)
on one machine. Remove either earlier test and the failure disappears.
Swap them and it disappears again. [Plain QEMU](evidence/phase-6/logs/suite/alone-qemu.log)
reproduced that result without a mark.

| How we ran the 2,579 tests | What we learned | Time |
|---|---|---:|
| One process | [19 verdicts change](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) in each shuffle. One test uses a timer. | 72 s |
| Rewind before every test | [Two orders agree](evidence/phase-6/README.md#the-whole-tortoise-orm-suite) on all verdicts. | 48 and 55 min |
| Same, after tuning | One order on six machines. | [15 min](evidence/phase-6/README.md#a-higher-limit-for-hot-pages) |
| **Rewind for failures** | [14 of 29 no longer fail](evidence/phase-6/README.md#a-higher-limit-for-hot-pages) on one machine. 13 pass and one skips. | 122 s |

**Run plain first.** Rewinding costs time. A changed verdict tells you
where to look. It can also come from timing. And if an earlier test *hides*
a bug, retrying failures will miss it.

### When the answer is unknown

Undo alone can fool you. A visible flag fixed one failure when undone.
Replaying it alone failed at a **different assertion**. Mulligan
[refused the explanation](evidence/causes/README.md#the-cases-that-must-fail).
[Compare the two failures](https://mulligan.boxd.sh/#unknown). The
[original test](examples/leftovers/test_counter.py#L111-L124) stops at
line 122. The replay stops at line 124.

<details>
<summary><b>Make Mulligan say unknown</b></summary>

After the [local setup](#try-it), try this order.

```sh
.venv/bin/mulligan local examples/leftovers --order /dev/stdin --prove <<'JSON'
["test_counter.py::test_wrong_change", "test_counter.py::test_wrong_read"]
JSON
```

Expect exit 1 and these lines in the report.

```text
test_counter.py::test_wrong_read  reproduced
  after  test_counter.py::test_wrong_change
  cause unknown  no tested change worked in both directions
```

Mulligan can see the flag `reduced`. The first test also changes a value
inside an object the observer cannot read. That value decides which
assertion runs. [Other orders to try](examples/leftovers).

</details>

- [Four changes, one failure](evidence/causes/README.md#four-changes-one-failure).
  Undoing any one of a Python value, a file, a PostgreSQL row and a setting
  hid the failure. It took all four together to bring it back.
- [The wrong package](evidence/causes/README.md#a-package-in-the-wrong-temporary-directory).
  A migration test left an entry in `sys.modules`. Removing it let 16 of
  16 command-line tests pass. A timing test changed too in the full order,
  so the [repair stayed unconfirmed](evidence/causes/README.md#a-good-explanation-can-still-leave-a-repair-in-doubt).
- [20 published Python pairs](evidence/projects/README.md).
  Eleven reproduced. Three yielded a two-way explanation on the first run.
  [A fourth](evidence/projects/followup.md#mdutils) did once we watched
  changes to the working directory.

[How the search works](docs/why.md) · [What the observer can see and change](docs/changes.md)

## Under the key

The [live demo](https://mulligan.boxd.sh) lets you delete files, crash a
kernel or use a shell in a disposable guest. The page waits for an answer
**from inside** before it says the guest is back. [How a visit works](demo/README.md).

**What comes after 57?** We marked a machine while a program in it
showed 28. We deleted its files and let it count to 57. After rewind,
the next number it printed was **29**.

[![Guest counter rises to 57, then resumes at 29 on the same boot.](.github/assets/counter.svg)](evidence/film/README.md)

Each dot is one count in the [original terminal recordings](evidence/film/README.md).
The horizontal axis is time in the recording. The boot ID, root listing
and host process match before and after.

<details>
<summary><b>See a file come back</b></summary>

Here is a separate [recorded run](evidence/phase-6/logs/final/first.log),
shortened. We wrote `after` and removed `/etc` and `/usr` after the mark.

```text
$ vx machine exec MACHINE -- sh -c 'cat /root/note; ls /etc | wc -l'
after
ls: /etc: No such file or directory

tool> rewind ok released=1358

$ vx machine exec MACHINE -- sh -c 'cat /root/note; ls /etc | wc -l'
before
35
```

</details>

1. **Mark.** Park the processors. Save CPU and device state. Freeze memory
   as a layer. Later writes get private pages. Disk writes go to a scratch
   map in the storage server.
2. **Run.** A job can drop the database or panic the kernel. A 4 MiB
   [notebook](docs/notebook.md) carries requests and replies across rewinds.
3. **Rewind.** Park again. Drop private pages. Copy marked bytes back into
   pages worth keeping hot. Clear the scratch map. Restore the processors,
   devices and clocks.
4. **Check.** Compare processors, devices and kept pages with the mark.
   Optionally compare all RAM. If a step fails after parking, the machine
   stays parked. A half-restored guest never gets another job.

[Turn the machine](https://mulligan.boxd.sh/#how) · [Follow one job](docs/architecture.md) · [Rewind step by step](docs/design.md) · [Every restored field](docs/state.md)

## What a rewind costs

We timed virtax’s own rollback example and our in-place rewind through
the same check. The guest had to read back a small file. One processor,
1 GiB, Alpine, in a nested lab on the [earlier core](evidence/phase-6/README.md#the-final-build-on-a-clean-install).

| Task | Median (ms) | Max (ms) |
|---|---:|---:|
| [Replace and read](evidence/phase-6/logs/final/replacement.log) · 30 runs | 641 | 867 |
| [Rewind and read](evidence/phase-6/logs/final/rewind.log) · 30 runs | 23 | 216 |
| [Rewind alone](evidence/phase-6/logs/final/rewind.log) in those same trials · 30 runs | 7 | 11 |
| [Small job plus rewind](evidence/phase-6/README.md#installed-trial) after five warm-ups · 95 runs | 14 | 28 |

These are different operations. A replacement can move to another server
and keep a network. The first three in-place rewinds took about 200 ms
while the monitor learned which pages to keep. The file was small and in
memory. [Heavy writes cost more](evidence/phase-5/README.md). The nested
lab handles about [5,000 new pages a second](evidence/phase-6/README.md#when-do-more-forks-pay).
We have no bare-metal timings.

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
| A stale disk block | [The next job’s disk read](evidence/phase-7/logs/faults-scratch.log), outside the rewind checks |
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

## The parts

| Part | Responsibility |
|---|---|
| [`mulligan-host`](runner) | Runs beside virtax. Owns the job queue, deadlines and report |
| [`mulligan-agent`](agent) | Runs one job per mark inside the guest |
| [Notebook](notebook) | 4 MiB of shared memory that survives rewind |
| [`pytest-mulligan`](pytest-mulligan) | Python client, pytest plugin, MCP server and `why` |
| [`mulligan`](sdk/typescript) | TypeScript client |
| [virtax fork](https://github.com/hicksonhaziel/virtax/tree/mulligan) | `virtax-vmm` and `virtax-worker` implement `mark`, `rewind` and the scratch disk |

virtax's memory module is used unchanged. See the [engineering decisions](docs/decisions).

## Check it yourself

With the [build tools](CONTRIBUTING.md) installed, run `./check`.
It builds the components here, runs the tests and
[recounts the evidence](evidence/README.md) from the raw logs. It needs no
VM. To check just the logs, run `evidence/replay` with Bash and Python 3.11.

[Build the lab](docs/lab.md) · [Read the benchmarks](docs/benchmarks.md) · [Contribute](CONTRIBUTING.md)

## Limits

Single host, one mark, no network. A return also rolls back time and
random state. Read the [security notes](docs/security.md) before running
anything outside the examples.

<details>
<summary><b>Machine requirements, side effects and failure modes</b></summary>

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

**When something breaks**

- A failed or unanswered rewind means the machine is thrown away.
- A previously marked machine loses access to its disk when the storage
  server restarts, [even after unmark](evidence/phase-6/README.md#a-lost-connection-after-a-mark).
  An ordinary machine reconnects.
- If the program that controls a run disappears, its machine is lost.
- The guest is trusted to report its own result.
  [Security](docs/security.md) says what a hostile test could do.

</details>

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
