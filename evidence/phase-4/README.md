# Can the guest request its own rewind?

One guest starts once, asks for a mark and runs 1,000 numbered jobs.
The host checks each child's output, exit status, sequence, epoch and
checksum. Three failure cases follow, each paired with a fresh job.

| Test | Observation | Transcript |
|---|---|---|
| Normal jobs | 1,000 of 1,000 in order, one boundary per result | [First](logs/notebook.log#L384-L391) and [last](logs/notebook.log#L3387-L3388) |
| Guest kernel panic | Job 1,001 reports a fall and a crash. Job 1,002 passes | [Console and verdict](logs/notebook.log#L3389-L3420) |
| Agent dies during output | Job 1,003 times out in WRITING. PID 1 reports signal 9. Job 1,004 passes | [Partial record](logs/notebook.log#L3421-L3429) |
| Complete record without a bell | Job 1,005 times out in DONE. Job 1,006 passes | [Missing notification](logs/notebook.log#L3430-L3447) |
| Notebook placement | Both memory layers stay within 512 MiB at both checks. The separate slot starts at 0xe0200000 | [Start](logs/notebook.log#L386-L388) and [end](logs/notebook.log#L3436-L3438) |
| No VM | 1,000 numbered jobs and six extra cases. A doubled bell is invalid | [Fork loop](logs/offline-drained.log) |
| Ordinary disk | Mark refused. The same guest answers a PostgreSQL check | [Control](logs/ordinary-resume.log) |

The [driver](https://github.com/hicksonhaziel/virtax/blob/905561ee5198e39ef3c5203dcbb73272a33a2c48/worker/vmm/tests/support/notebook.rs)
checks each layer's held ranges and requests full RAM verification on
return 1, every hundredth and all six extra returns, 17 in total.
[Separate registration](../../docs/notebook.md#return-inside-a-vm), range
checks and the surviving epoch establish placement. There is no byte
search for a marker. The **single** full run uses built-in jobs, one
vCPU and a local socket. It measures correctness. It does not establish
throughput, multi-CPU coverage or external stream recovery.

## Controls and failures

- On the [saved live root](../phase-3/logs/disk-unfrozen.log), a fresh
  copy [replays only the journal](logs/root-recheck.log). Only the two
  global totals differ by 59 blocks and 5 inodes. A second read-only
  scan after refreshing them is clean. The original digest still matches.
- The [first ordinary disk test](logs/ordinary.log) stopped inside the
  mark probe. [Both peers waited for input](logs/ordinary-observation.log).
  The client expected a fixed payload on an unsupported configuration
  request. [A socket pair alone](logs/socket-before.log) reproduced the
  hang under `timeout 13 ./virtax_vmm ordinary_disk_refuses`. The
  [new probe](https://github.com/hicksonhaziel/virtax/blob/905561ee5198e39ef3c5203dcbb73272a33a2c48/worker/vmm/src/vm/rewind/disk.rs)
  checks the normal configuration first. [Both socket tests](logs/socket-after.log)
  complete, including a second mark refusal after unmark.
- The [nine-job smoke test](logs/notebook-smoke.log) replayed boot messages
  queued in the guest terminal. The agent now drains the terminal before
  asking for a mark. The full run contains one ready message.
- [Nine host tests](logs/unit-drained.log) each fail when their respective
  check is bypassed in a [temporary copy](logs/guards.log). Two exercise
  the same publication guard. A reset view simulates a rolled-back
  notebook. The [processor test](logs/socket-after.log) attempts to
  coordinate on the same thread and checks the refusal. These are unit
  tests. Only the three failures in the table ran on the nested VM.

## Reproduce

Use Mulligan `1428708` for the binaries and
[Virtax `905561ee5`](https://github.com/hicksonhaziel/virtax/tree/905561ee5198e39ef3c5203dcbb73272a33a2c48).
Keep the scripts from this directory. On Linux x86-64, run the
[process test](../../docs/notebook.md#run-without-a-vm) first.
The recorded build uses [Linux 7.3.11 and Rust 1.91.1](logs/unit-drained.log).
From the repository root, replay the logs with Python 3.10 or newer.

```bash
d=evidence/phase-4
python3 "$d/scripts/guards.py"  # uses the cached Cargo dependencies
python3 "$d/scripts/test_check.py"
python3 "$d/scripts/check.py" | diff - "$d/data/summary.txt"
```

The outer 8-vCPU, 32 GiB Boxd VM runs [Linux 6.18.0-boxd6 and Rust 1.100.1](logs/checks-final.log).
Use the [lab headers and test build](../../docs/lab.md#run-under-load)
at the revision above. Run `cargo test --locked -p virtax-vmm` and
[`cargo test --locked -p virtax-storage --lib`](logs/storage.log).
The [earlier build](logs/vmm-checks.log) predates the probe correction.
The ordinary guest’s [plain QEMU checks](logs/vmm-tests.log)
use the [disk lab](../../docs/lab.md#exercise-a-writable-root) template and
`python3 dry-run.py vmlinuz template.ext4 v`.

Place both static executables, the release kernel named `vmlinuz`,
[image.sh](scripts/image.sh) and [dry.py](scripts/dry.py) in a new
directory. Run `bash image.sh` then `python3 dry.py`. An earlier
[KVM attempt](logs/dry-kvm.log) lacked device permission. QEMU 8.2.2
with TCG [runs each of six actions](logs/drained.log) on a separate
snapshot with a shared PCI memory device. The agent publishes the dry
job itself. Plain QEMU performs no rewind.

Inside the nested Ubuntu lab, use the [stock module and TSC preflight](logs/preflight.log)
on 7.0.0-56-generic. The guest boots Linux 6.18.66 with 512 MiB and
a disposable 384 MiB root. Keep `~/phase1/vmlinuz`,
[`~/phase2/host.sh`](../phase-2/closing/scripts/host.sh) and
`~/phase3/template.ext4` in place. Copy `rewind_lab`, `mulligan-host`,
`notebook.ext4` and [run.sh](scripts/run.sh) to `~/phase4`.

```bash
cd ~/phase4
bash run.sh ordinary
bash run.sh notebook 3
bash run.sh notebook 1000
```

Run one case at a time. Use only the disposable lab images. The
[host log](logs/kernel.log) shows the existing diagnostics and clock
restoration. Collection masks address-like strings, including a package
version suffix in the database banner. [Summary](data/summary.txt).
