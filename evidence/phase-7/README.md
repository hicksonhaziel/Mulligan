# Does it stay right for 10,000 returns?

One machine with one processor and 1 GiB answered 10,000 command jobs
from one mark, with the installed build of virtax `f029a63f7` in the
[nested lab](../../docs/lab.md). Each [job](scripts/job.sh) writes and
syncs a file that the next job must not find, and answers with its own
number. Every hundredth writes 40,000 pages.

| Checked | Result |
|---|---|
| [Answers](logs/long-prove.log) | 10,000 of 10,000 right |
| [Full proofs](logs/long-prove.raw), every 20th return | 500, no difference |
| Monitor after 10 and after 10,000 returns | 2,066 and 2,067 MiB, 14 threads, 53 open files |
| Storage server after 10 and after 10,000 | 383 MiB both times, 53 and 54 threads, 33 open files |
| New warnings on the host | 0 |

It took 1,723 seconds. The monitor holds a second copy of the guest's
memory here because `--prove` needs one.

One big job in a hundred does not change which pages the mark keeps. A
page counts once three of the last eight jobs wrote it, so the mark kept
about 500 pages and gave back about 41,000 after each big job. This run
says little about a kept set that grows and shrinks.

[The driver](scripts/long.py) now also has a pattern with big jobs in a
row. The published run used the version before that, which gave the big
jobs a plain number as their name. `python3 long.py SOCKET 10000 steady
20` repeats it as root on the server, beside `mulligan-host` and the
`mulligan` package.
