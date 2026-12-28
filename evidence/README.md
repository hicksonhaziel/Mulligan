# Evidence index

Each record links the raw observations to the environment that produced them.
Run the commands from the record directory. The two rollback rows use the same
[release, guest and nesting](phase-0/README.md). Times include a checked guest read.

| Claim | Conditions | Raw evidence | Reproduce |
|---|---|---|---|
| [102 stock tests pass](phase-0/README.md) | Eight workers, no test hooks | [Test log](phase-0/logs/memory-stock.log) | `python3 scripts/audit.py` |
| Four mappings lose coverage with seven workers | 16,384 pages per mapping | [Failed test](phase-0/logs/memory-hooks.log) | `python3 scripts/stripes.py` |
| The guest resumes after state transfer | Two CPUs, module memory | [Console](phase-0/logs/vmm.log) | `bash scripts/vmm.sh` in the [lab](../docs/lab.md) |
| Immediate stop, median 771.036 ms | 30 replacements | [Rows](phase-0/data/rollback-forced.jsonl) | `python3 scripts/summarize.py < data/rollback-forced.jsonl` |
| Graceful stop, median 10800.170 ms | 30 replacements | [Rows](phase-0/data/rollback-settled.jsonl) | `python3 scripts/summarize.py < data/rollback-settled.jsonl` |
| An early remove fails | First call from running | [Error](phase-0/logs/rollback-live-error.log) | `bash scripts/measure.sh live` in a fresh cluster |

## In-place rewind

These cases share the [counter lab](phase-1/README.md). Use the
[VM instructions](../docs/lab.md#run-the-rewind-test) for a new run.
From `phase-1/`, run `python3 scripts/check.py` to verify the existing logs.

| Claim | Conditions | Raw evidence | Reproduce in Ubuntu |
|---|---|---|---|
| 100/100 returns to the marked PID, count, checksum and RAM hash | Single processor, stock module, 64 MiB changed per run | [Guest and VMM](phase-1/logs/gate.log) | `bash run.sh gate the_same` |
| Releasing changes restores the marked bytes | Independent module read, 256 MiB | [Module read](phase-1/logs/memory.log) | `bash run.sh memory the_counter` |
| An invalid release keeps the VM parked | Real ioctl returns EINVAL | [Refusal](phase-1/logs/release-error.log) | `bash run.sh release-error the_same` |
| The saved TSC offset fails on rewind two | Same mark, two mutations | [Clock readback](phase-1/logs/offset.log) | `bash run.sh offset the_same` |
| Median release takes 34.549 or 38.104 ms | 1 GiB with 0 or 1,000 private pages | [20 calls](phase-1/logs/release.log) | `bash run.sh release release_walks` |
| Skipping the forced TLB flush escapes detection | Three rewinds with stock page release | [Missed fault](phase-1/logs/tlb.log) | `bash run.sh tlb the_same` |
