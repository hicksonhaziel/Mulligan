# Does it stay right, and do the checks notice when it does not?

The installed build of virtax `f029a63f7`, one processor and 1 GiB per
machine, in the [nested lab](../../docs/lab.md). Run
`python3 scripts/check.py logs` here to repeat every count below.

## Nine deliberate mistakes

We broke [a copy of our own code](faults/README.md) on purpose, one way
at a time. Each machine first made clean returns, so that the kept pages
were in use. Then one return made the mistake.

| Mistake | Noticed by | When |
|---|---|---|
| A page not given back | [Check of the private pages](logs/faults-plain.log) | Same return |
| A kept page counted as copied, but not copied | [Compare with the mark](logs/faults-plain.log) | Same return |
| One bit in a register | [Register read back](logs/faults-plain.log) | Same return |
| One bit in a model-specific register | [Register read back](logs/faults-plain.log) | Same return |
| One position in a disk queue | [Device compare](logs/faults-plain.log) | Same return |
| **No flush of address translations** | **Nothing in our lab.** [A test on GitHub's machines](../translations/README.md) does, on four of four. Here only [a counter in KVM](logs/probe.log) | Never during a run |
| Clock not put back, three ways | [Clock read back, private pages](logs/faults-plain.log) | Before the next job ran |
| One disk block left behind | [A read of the whole disk](logs/faults-scratch.log) in the guest. `--prove` did not see it | Next job |
| An old reply under a new number | [The host refuses it](logs/faults-other.log) | Same job |

The first five and the clocks stop the machine [with](logs/faults-prove.log)
and without `--prove`. The machine stays parked, and the host gets no
answer to accept. The same faulty build with nothing planted answered 30 of
30 jobs both ways.

**The missing flush cannot show in our lab.** All 30 jobs still gave the right
answer. So we wrote [a program that should notice](scripts/remap.c). It
moves 256 pages of its memory in every job, and the next job first reads
them at their old addresses. With the flush left out of
[1,000 returns in a row](logs/faults-flush.log) it never read a wrong page.

The likely reason is one level down. The lab runs on an AMD server, inside a
virtual machine. There KVM [flushes all translations of the processor](https://github.com/torvalds/linux/blob/v6.18/arch/x86/kvm/svm/nested.c#L552)
each time a nested guest is entered or left, and a rewind always does both.
[Its counters fit that](../clean-install/README.md#the-flush-underneath). Around
100 jobs the server counted 2.7 flushes for each entry of a nested guest, and
none while the guest was idle. That does not show which flush hid this mistake.
The counter in the log here is from the level above. It shows 7.5 flushes per job with ours and
6.7 without.

Elsewhere the mistake does show. We ran [a test of the same
function](../translations/README.md) on four of GitHub's machines. Without the
flush the guest read wrong memory in 1,000 of 1,000 rounds on each, and with it
never. Another entry
[reports 211 wrong reads in 1,000 rewinds](https://github.com/iamrobertmoore/virtax-rewind)
without a flush of its own. No check in this lab would tell if ours stopped
working.

**The disk is not part of `--prove`.** The jobs in this trial read all
10 GiB past the page cache. The root was read-only at the mark, because a
live file system writes on its own during such a read. Three jobs saw the
same disk, the fourth saw another. [Without the mistake](logs/faults-other.log)
five of five agreed.

**The old reply** shows that the number matters. With the
check [taken out of the host](faults/host.patch), the same reply was
accepted, and job 6 got the answer of job 5.

## 21,016 returns

| Run | Returns | Full proofs | Wrong answers | Pages kept |
|---|---:|---:|---:|---:|
| [One big job in 100](logs/long-prove.log) | 10,000 | 500 | 0 | up to 507 |
| [Eight big jobs, then 492 small ones](logs/long-plain.log) | 10,000 | 0 | 0 | 0 to 31,743 |
| [The same bursts](logs/long-waves.log) | 1,016 | 254 | 0 | 0 to 32,256 |

Every [job](scripts/job.sh) writes and syncs a file that the next one
must not find, and answers with its own number. A big job writes 40,000
pages, more than the 32,768 a mark can keep.

A page counts as busy once three of the last eight jobs wrote it. One
big job in 100 therefore never changes the kept pages. The bursts do.

Between return 10 and return 10,000 the monitor went from 2,066 to 2,067
MiB in the first run and from 422 to 301 MiB in the second. It held 14
threads and 53 open files each time. The storage server grew from 64 to
73 MiB in the second run, and by one thread. The first run needs 2 GiB because
`--prove` keeps a full copy of the guest's memory.

The first run used an earlier version of [the driver](scripts/long.py),
which gave big jobs a plain number as their name.

## Five disasters, 20 times each

One guest with [PostgreSQL, 5,000 rows and a file](scripts/heavy.sh) was
ruined 100 times from one mark. After each return a check read the
rows, and the file again from disk, and compared them with values [worked
out on the host](scripts/scenes.py). PostgreSQL may answer from its own memory. All 200 returns were proved in full.

| [Disaster](scripts/scene.sh) | Back |
|---|---:|
| `rm -rf /*` | 20 of 20 |
| `DROP DATABASE` | 20 of 20 |
| `kill -9` of every PostgreSQL process | 20 of 20 |
| Kernel panic | 20 of 20 |
| `reboot -f` | 20 of 20 |

[Log](logs/scenes.log). Each disaster also had to prove its damage, or it
did not count.

## Again on the fixed core

GitHub's processors showed [two bits](../try/README.md#what-stopped-it) that our
comparison read too strictly. After that fix, `b273f3592`, we ran part of this
page again on 31 December 2026. The planted mistakes are the same, on top of the
fix.

| Run | Result |
|---|---|
| [Five disasters, 20 times each](fixed/scenes.log) | 100 of 100 back, all 200 returns compared in full |
| Ten machines [with](fixed/faults-prove.log) and [without](fixed/faults-plain.log) `--prove` | Each mistake noticed by the same check as before. The missing flush by none, as before |
| [One big job in 100](fixed/long-prove.log) | 0 wrong answers in 10,000 returns, 500 of them compared in full |

The disk block, the old reply, the two other long runs and the clock question
did not run again. `python3 scripts/check.py fixed rerun` repeats the counts.

## What went wrong on the way

* The Python client took a crashed job for a lost run. All 100
  disasters had come back, then it raised an error. Fixed, and the
  run repeated from zero.
* The first group of mistakes ran one machine after another. A guest
  gives up after three minutes without a host, so the last four never
  started. They now run five at a time.
* The clock check first allowed 1.5 seconds. With five machines at once
  the first job starts later than that. It now allows five. The host's
  own check stopped every clock mistake before a job could see it.
* The first disk trial compared a live file system and saw a change with
  nothing planted. Freezing it stopped the agent before its mark. A
  read-only root worked.
* Logs of these first tries are not published. Every log here is from a run
  that started again from zero.

## The timer warning

Linux on the lab server sometimes says `hrtimer: interrupt took`, which means
that an interrupt was held up. We gave the question 15 minutes. Six machines
wrote 20,000 pages per job for five minutes, once on the original virtax and
once on ours, each after a fresh boot. [Neither run](logs/timer.log)
brought the warning back. It came once more on this day, 3.8 ms long, while
the build with the mistakes ran. **The cause is not proven.** No wrong result
went with it.

Our build did far fewer of these jobs: about 215 on two machines and 46 on
four, against 8,100 each on the original, which has no returns and reuses its
pages. [One more minute](logs/load.raw) of the same load shows most of
the cost. The first four jobs of each machine took about 16 seconds each,
because six machines asked for 120,000 new pages at once, and only from then
on were pages kept. We do not know why four machines stayed slower than two.

## Kept pages under memory pressure

[One test of the monitor](logs/pressure.log) moves all of its 1,024 test pages
out of memory between two returns. Bytes and ownership were right in five of
five returns, and a page skipped on purpose was caught.
