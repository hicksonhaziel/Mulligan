# The ninth mistake, on machines that show it

One of our [nine deliberate mistakes](../phase-7/README.md#nine-deliberate-mistakes)
is a rewind that does not flush the processor's address translations. Our
[lab](../../docs/lab.md) cannot show it. **GitHub's own test machines do: four ran, and all
four read wrong memory without our flush, in every round. With it, none did.**

[One run](https://github.com/hicksonhaziel/Mulligan/actions/runs/52733543372)
of [this workflow](../../.github/workflows/machine.yml) on 30 December 2026.
`python3 check.py` recounts the table.

| Machine | With our flush | Without it | Control | Log |
|---|---:|---:|---:|---|
| Intel Xeon 6975P-C | 0 of 2,000 | 1,000 of 1,000 | 1,000 of 1,000 | [1](logs/remap-1.log) |
| Intel Xeon 6975P-C | 0 of 2,000 | 1,000 of 1,000 | 1,000 of 1,000 | [2](logs/remap-2.log) |
| AMD EPYC 7763 | 0 of 2,000 | 1,000 of 1,000 | 1,000 of 1,000 | [3](logs/remap-3.log) |
| Intel Xeon Platinum 8573C | 0 of 2,000 | 1,000 of 1,000 | 1,000 of 1,000 | [4](logs/remap-4.log) |

Each number counts the rounds in which the guest read at least one wrong page.
These were the first runs of the test on real KVM, and none was left out.

**Again on the fixed core.** The table is from `86aaf6015`. On 31 December 2026
[the same test](https://github.com/hicksonhaziel/Mulligan/actions/runs/53046784361)
ran on `b273f3592`, the build you get today, on an
[Intel Xeon Platinum 8573C](fixed/remap-1.log) and on an
[AMD EPYC 9V45](fixed/remap-2.log), [9V74](fixed/remap-3.log) and
[7763](fixed/remap-4.log). All four gave the numbers of the table.

## What the test does

[The patch](remap_test.patch) adds one test to a copy of our virtax fork. The fork itself does not have it. A small guest reads 64 pages,
points its page tables one page on, and reads them again, so that the processor
remembers the new addresses. The test puts the page tables back and calls the
function that restores the processor in a rewind. Then the guest reads its 64
pages once more.

- **With our flush** it must read the pages of the mark.
- **Without it** the same function runs with the flush left out.
- **The control** leaves the page tables as they are. The guest must then read
  wrong pages, or the test could not see anything.

## What it does not show

- It is one processor and one function, not a whole rewind through the
  installed programs.
- No check of a running Mulligan would notice this mistake. `--prove` compares
  memory and registers, and those are all equal. Only a test like this one sees it.
- It does not prove why our lab hides the mistake. That is
  [the most likely reason](../clean-install/README.md#the-flush-underneath) from
  the Linux source and KVM's counters.
