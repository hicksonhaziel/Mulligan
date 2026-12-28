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
