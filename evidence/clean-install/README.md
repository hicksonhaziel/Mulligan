# A clean install, by the pages alone

On 30 December 2026 Mulligan was installed from `2b8da3c` and virtax `f029a63f7`
by reading only the README and the pages it links to. **The first rewind
gave the files back, and every example gave the right answer. The pages alone
were not enough for either on a new server.** They have been corrected, and the corrected steps
were run again.

Setup: the [nested lab](../../docs/lab.md), a new disk with Ubuntu 24.04, kernel
7.0.0-56-generic, virtax 0.1.25 as one node. The build ran in an empty Ubuntu
24.04 container with 8 processors. `python3 scripts/check.py` recounts the
results below.

| Step | Result | Log |
|---|---|---|
| Build | Eight steps as printed, 801 s, of which the worker 588 s | [Steps](logs/build-steps.txt) |
| Clone | **Failed.** The repository was still private, so a copy of the same commit was used | [Clone](logs/clone.log) |
| Install | As printed | [Install](logs/install.log) |
| First rewind by hand | `before`, 35 entries in `/etc` | [First](logs/first.log) |
| Python and TypeScript, one mark each | Right, after failures from missing steps | [Failures](logs/examples.log), [then](logs/examples-restarted.log) |
| Five jobs from Python | Five `pass` | [Jobs](logs/jobs.log) |
| Five jobs from TypeScript, the third panics the kernel | `pass pass crash pass pass` | [Jobs](logs/jobs.log) |
| The leaky suite in a guest | `test_receipt` does not fail from the mark, `why` names `test_sale` | [Suite](logs/suite.log) |
| The README's minute without a virtual machine | As printed | [Minute](logs/minute.log) |
| `worker.sh --undo` | Both programs have their first checksums | [Undo](logs/undo.log) |

These were the first marks and jobs of the TypeScript client on a real machine.

## New images were refused, and now work

**With our build of virtax `f029a63f7` installed, virtax could not make a disk from
an image that it had not fetched before.** [Every new image](logs/images.log)
failed with

```text
the image's layers unpack to more than 1 bytes, the most a disk of its size takes in
```

The first rewind above worked only because this server already had Alpine 3.24.
On a new server the first command of that section would have failed.

It was not the rewind. Our fork starts from a virtax commit a few hours after
0.1.25, and one commit in between
[limits what an image may unpack to](https://github.com/boxd-sh/virtax/commit/8f7e5c37e)
by the size of its disk. For a disk without a given size that is zero, until
virtax has measured it. virtax
[fixed this later the same day](https://github.com/boxd-sh/virtax/commit/ad6e4d913).

That night the way around it was to fetch each image before installing our
build. It was run with Alpine 3.23, which the server had never had:
[the first rewind](logs/unseen-image.log), [the jobs and the
suite](logs/unseen-jobs-pytest.log) all worked from it.

**Later on 30 December our fork took virtax's fix**, unchanged, as
[`86aaf6015`](https://github.com/hicksonhaziel/virtax/commit/86aaf6015). It is
the only commit since `f029a63f7`. The install page was then followed again on
another new disk, **with no image fetched first**.

| Step | Result | Log |
|---|---|---|
| virtax's own tests of the image code, and of the code that makes disks | 78 and 13 pass. 10 are skipped, 7 of them because they need Docker Hub | [Images](logs/fixed/images-tests.log), [disks](logs/fixed/maker-tests.log) |
| The monitor, built from both commits | The same program. Only the commit and the build ID stored in the file differ | [Compared](logs/fixed/same.log), [script](scripts/same.py) |
| Install | As printed | [Install](logs/fixed/install.log) |
| First rewind by hand, Alpine 3.22, new to this server | `before`, 35 entries in `/etc` | [First](logs/fixed/first.log) |
| Python and TypeScript, one mark each | Right | [Code](logs/fixed/code.log) |
| Five jobs from each, one kernel panic | Right | [Jobs](logs/fixed/jobs.log) |
| The leaky suite, `python:3.12-slim`, new to this server | `why` names `test_sale` | [Suite](logs/fixed/pytest.log) |
| 1,000 jobs, with a full comparison every 20 | 0 wrong | [Long run](logs/fixed/long.log) |
| Five disasters, once each | 5 of 5 came back | [Disasters](logs/fixed/scenes.log) |
| `worker.sh --undo` | Both programs have their first checksums | [Undo](logs/fixed/undo.log) |

The machines for the last two runs were made with [this script](scripts/guest.sh).
The build section of the install page also ran, as printed, on
[an empty Ubuntu 24.04 of GitHub's](https://github.com/hicksonhaziel/Mulligan/actions/runs/52733543372),
in 23 minutes. Only the clones and the copy to the server were left out.

Everything else on these pages was measured with `f029a63f7` or earlier and was
not run again.

## What the pages did not say

1. Where `vx` comes from, and that the API listens on the server's own address
   and not on `127.0.0.1`.
2. What `DISK` and `MACHINE` stand for.
3. That a machine can be marked only once each time it starts. Following the
   install page and then the Python page
   [ran into this](logs/examples.log).
4. That the runner has to be on the `PATH`, and the repository on the server.
5. How to run the examples as root with the virtual environment's Python, and
   how `vx` gets its key there.
6. That the control tool is installed as `virtax-rewind`. The README's own
   snippet [did not find it](logs/snippet.log). Both clients
   now look for it under that name.
7. How to get the agent into a guest and start it. No page had a complete
   machine for `commands`.
8. How to get pytest and a suite into a guest without a network.

## The flush underneath

[One of our deliberate mistakes](../phase-7/README.md#nine-deliberate-mistakes)
leaves out a flush of address translations, and our lab does not notice. The
Linux source says why: on AMD, KVM flushes whenever a nested guest is entered or
left. Here are KVM's own counters for the Ubuntu machine, read on the server
below it, Linux 6.18 on an AMD EPYC. [Raw](logs/flush.log),
[script](scripts/flush.sh).

| | Entries of a nested guest | Flushes | Flushes per entry |
|---|---:|---:|---:|
| Idle, 2 s, three times | 0 | 0 | |
| 100 jobs | 5,322 | 14,383 | 2.70 |
| 100 jobs | 5,412 | 15,027 | 2.78 |
| 100 jobs | 5,363 | 14,733 | 2.75 |

Two per entry is what the source predicts, one on the way in and one on the way
out. We did not trace where the rest comes from. The counters fit the
explanation. They do not show which flush hid the mistake.

## What went wrong on the way

* The flush script first looked for the wrong process ID and read no counters.
  Those two runs measured nothing and are not published.
* The corrected pytest section failed [three](logs/repeat-pytest-1.log)
  [times](logs/repeat-pytest-2.log) [in a row](logs/repeat-pytest-3.log) before
  the image fault was understood. The disk that had first fetched the Python
  image was gone by then.
* The repeats used a copy of the corrected files, because the repository could
  not be cloned.

Machine and disk IDs in the logs are replaced by short ones. Nothing else was
changed. The commands of the repeats were taken from the pages by a script.
