# The demo on GitHub's own machine

**It finishes on Intel and AMD.** The [manual workflow](../../.github/workflows/try.yml)
installs virtax 0.1.25 on a fresh GitHub runner, swaps in our worker and
monitor, and asks why the shop's receipt fails. Each full run rewinds a real
machine 65 times and gives the same answer:

```text
test_shop.prices["tea"]  3 -> 2, left by test_sale
  receipt alone                              passes 5/5
  sale, then receipt                         fails 5/5
  sale, restore just the price, receipt      passes 5/5
  change just the price, receipt             same failure 5/5
```

Then it puts virtax's own programs back and checks their hashes. Everything
runs inside the job. It needs no server and no secret.

## Every run

**The last six runs, on 31 December 2026, all passed**, on one Intel and five
AMD processors. Together with three earlier ones that is 9 full runs and 585
returns, on five kinds of processor. Before them 15 runs stopped that evening,
each at a check, while we fixed what this page describes.

| What ended it | Processors | Logs |
|---|---|---|
| Comparison of one processor field | AMD EPYC 9V45 | [45015](runs/53035745015.log) |
| **Passed** | Intel Xeon 8573C twice, 6973P-C | [43761](runs/53036743761.log), [66789](runs/53036766789.log), [36687](runs/53040336687.log) |
| Register warnings in the server's kernel log | AMD EPYC 9V45, 7763 | [54793](runs/53036754793.log), [27075](runs/53040327075.log) |
| A mistake in our new receipt check | Intel Xeon 6973P-C | [18979](runs/53043418979.log) |
| One register warning still unexplained | AMD EPYC 9V74 twice, 7763 | [24347](runs/53043424347.log), [30534](runs/53043430534.log), [35809](runs/53043435809.log) |
| A warning in the guest's kernel log | AMD EPYC 9V74 three times, 7763 | [93204](runs/53045293204.log), [00465](runs/53045300465.log), [06523](runs/53045306523.log), [12281](runs/53045312281.log) |
| The kernel counted warnings instead of printing them | AMD EPYC 7763, 9V45 twice, 9V74 | [87411](runs/53046787411.log), [93044](runs/53046793044.log), [99174](runs/53046799174.log), [06399](runs/53046806399.log) |
| **Passed** | Intel Xeon 8573C, AMD EPYC 9V74, 7763, 9V45 | [45346](runs/53047945346.log), [51054](runs/53047951054.log), [56416](runs/53047956416.log), [62416](runs/53047962416.log) |
| **Passed**, started with the field empty | AMD EPYC 7763, 9V74 | [98841](runs/53048998841.log), [04221](runs/53049004221.log) |

In time order. The log's name is the number of [its run](https://github.com/hicksonhaziel/Mulligan/actions/workflows/try.yml)
on GitHub, and a run that passed has its receipts in a folder beside it.

A run that stopped does not count here, even where the suite had already
answered. We cancelled eight more before their demo began, because they had
started on the wrong commit. The [first three attempts](first-attempts.md)
were on 30 December and stopped too.

## What stopped it

**Two processors read back differently from how they were written.** After a
rewind the monitor reads every register back and compares it with the mark.
[Our lab](../../docs/lab.md) never showed a difference. GitHub's machines did.

* Intel. KVM [marks a segment as accessed](https://github.com/torvalds/linux/blob/v6.18/arch/x86/kvm/vmx/vmx.c)
  when it writes it, even one that a 64-bit guest does not use. The type of
  such a segment means nothing to the processor. A [test on the runner](runs/53036743761.log)
  shows it as `marked=0 read=1`.
* AMD. The saved area for the SSE registers has a bit that says whether they
  are in use. For registers that all hold their first value the processor may
  say either. On an [EPYC 9V45](runs/53035745015.log) it said the other one
  after the same bytes went back.

The [fixed core](https://github.com/hicksonhaziel/virtax/compare/86aaf6015...b273f3592)
ignores that one bit, and only in those two cases. All other bytes still
compare. The [planted mistakes](../phase-7/README.md#again-on-the-fixed-core)
are still caught.

**The audit read normal warnings as ours.** After each suite the
[audit](../phase-6/scripts/audit.sh) refuses any new warning in the server's
kernel log, and any in the guest's. On AMD there are some that have nothing to
do with Mulligan. We did not want to argue that away, so the job now measures
it. [Before our programs go in](../../install/try/before.sh), it boots the same
guest on the released virtax, lets it hibernate and wake, and writes down what
both kernels say:

| Said by | Line | When |
|---|---|---|
| Server | `Unhandled WRMSR(0xc0010007) = 0xffff` | The guest's kernel starts and tries a performance counter |
| Server | `Unhandled WRMSR(0x1d9) = 0x0` | virtax puts a processor's registers back, as it does to wake a machine |
| Guest | `Speculative Return Stack Overflow: WARNING: See …` | The guest's kernel starts on this processor |

The audit accepts exactly those lines, with the same register and value.
Anything else still [ends the run](../phase-6/scripts/audit-test.sh).

When many come quickly, the server's kernel prints some and only counts the
rest. A counted line could be another one, so the check adds them up. A suite
may cause one for each return and one for each of its two starts.
[One run](runs/53047951054/shop/audit.log) printed 26 and counted 40. That is
66, for 64 returns and two starts.

One Intel run stopped on [our own mistake](runs/53043418979.log). The new line
in the audit made the receipt longer than its checker expected.

## Check the record

From the repository root with Python 3.11 or newer. It runs no machine.

```sh
python3 evidence/try/scripts/check.py
```

It recounts the returns of each full run, follows its trials to the answer,
and matches every stopped run with the line that stopped it. The logs are
excerpts of the demo job. We left out setup output, and names of disposable
machines where they appeared.

## Run it yourself

Fork the repository, enable Actions, then **Actions → try → Run workflow**.
Leave the field empty. It takes about 30 minutes, most of it building virtax. Our two took 28 and 23.
The [script](../../install/try/run.sh) refuses to run anywhere but on a
temporary GitHub runner. For a server of your own use
[the install page](../../docs/install.md).
