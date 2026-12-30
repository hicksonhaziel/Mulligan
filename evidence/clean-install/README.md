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

## Images must be fetched first

**With our build installed, virtax cannot make a disk from an image that it has
not fetched before.** [Every new image](logs/images.log) fails with

```text
the image's layers unpack to more than 1 bytes, the most a disk of its size takes in
```

The first rewind above worked only because this server already had Alpine 3.24.
On a new server the first command of that section would have failed.

It is not the rewind. Our fork starts from a virtax commit a few hours after
0.1.25, and one commit in between
[limits what an image may unpack to](https://github.com/boxd-sh/virtax/commit/8f7e5c37e)
by the size of its disk. For a disk without a given size that is zero, until
virtax has measured it. virtax
[fixed this later the same day](https://github.com/boxd-sh/virtax/commit/ad6e4d913).
Our fork does not have the fix. That was read in the source. We have not built
our fork with it.

The way around it was run with Alpine 3.23, which the server had never had. Our
build refused it, virtax's own programs fetched it, and after a new install
[the first rewind](logs/unseen-image.log), [the jobs and the
suite](logs/unseen-jobs-pytest.log) all worked from it. The disk that fetched
the image was kept.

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
   snippet [did not find it](logs/snippet.log), and
   [does now](logs/repeat-snippet.log).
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
