# Returning a writable root

Does a guest get its database and its filesystem back together? The disk
lab boots PostgreSQL on the guest's ext4 root and keeps the same VM, volume
socket and server throughout each case. Check the [summary](data/summary.txt)
with `python3 scripts/check.py` from this directory.

## Conditions

* [VMM and test driver](https://github.com/hicksonhaziel/virtax/tree/f637441740a5858348e8be73330d5368bcf5e695/worker/vmm)
  with [scratch storage](https://github.com/hicksonhaziel/virtax/blob/0b5a81e3518be72296d41a934f8714f4b19f617a/worker/storage/src/vhost/scratch.rs).
  The block server runs in a thread of the test process. The ordinary
  storage daemon does not opt its volumes into this mode.
* Boxd, Frankfurt, 8 vCPUs and 32 GiB, Linux 6.18.0-boxd6. Inside it,
  [Ubuntu 7.0.0-56-generic](logs/t28-preflight.log) runs the stock module
  and TSC clock source. Inside Ubuntu the test boots Linux 6.18.66 with
  one vCPU, 512 MiB, one 384 MiB disk and no network.
* [Build](logs/root-t28.log) and [guest](scripts/init.c). PostgreSQL 16.16
  uses a Unix socket, fsync and synchronous commit. The serial reader
  recognizes kernel warnings by their bracketed uptime. Early connection
  probes can reach PostgreSQL during startup. The guest requires a
  successful SQL query and a clean `pg_amcheck` before the mark.
* [VMM checks](logs/checks-t28.log), [reader and socket tests](logs/offline-t28.log),
  [storage suite](logs/storage.log) and [flat disk model](logs/model-t28.log).
  The model compares one million seeded operations, including partial writes,
  discard and zeros. All ten test mutations trigger their expected assertions.
  The active-ring mutation simulates the ring count.

## Checks

The guest inserts a numbered row, commits, runs `CHECKPOINT` and reads the
row. After each return it checks the root marker and label, requires an
empty table and runs `pg_amcheck`. The harness checks the disk generation
on every return. It compares all RAM on the first, every 25th and last
insert and after every destructive operation.

| Command in Ubuntu | Recorded checks |
|---|---|
| `bash run.sh disk-smoke` | [One insert, deletion, replacement and exhaustion](logs/disk-smoke.log) |
| `bash run.sh disk` | [200 inserts followed by the three destructive cases](logs/disk.log) |
| `bash run.sh disk-unfrozen` | [20 inserts with a live root](logs/disk-unfrozen.log) |

The guest checks that deletion removes the lab marker, PostgreSQL binary and
database version file. GNU rm skips other mounts and can exit 1. For the
replacement case, the guest creates a filesystem in tmpfs and copies its
first 64 MiB and every later MiB containing data onto the live disk.
A direct read must find the new label. The fill must hit ENOSPC and the
file must disappear on return.

The unfrozen run leaves a 1 MiB file dirty and samples the kernel's dirty
page count immediately before requesting the mark. It checks that file on
every return. The count covers the whole guest at the sample time. The guest
can write again as soon as the processors resume. The test therefore checks
for an empty map **inside the storage order**, with the queues stopped.

Every case checks one backing flush at the mark, zero backing writes or
flushes thereafter, and identical SHA-256 at the mark, after unmark and
after shutdown. Before unmark the guest writes a page and inserts row 301.
After unmark it reads the page through direct I/O, adds row 302 and requires
both rows. The map lasts until disconnect. A flush after the mark does
nothing, so these runs cannot measure durable commit latency.

The [earlier timeout and plain QEMU comparison](format.md) explain why
the formatter runs in tmpfs. The collection filter replaces dotted
IPv4-like strings and lab hostnames, including the numeric suffix of the
Ubuntu package version.

## Live filesystem counts

The [mounted root](logs/disk-unfrozen.log#L462-L480) shows two stale
global totals after journal replay. Both differ from the scan by exactly
the same amounts as the [plain QEMU control](logs/control.log), 59 blocks
and 5 inodes. The control uses software emulation, Ubuntu mainline
6.18.0 and a separate build from the same guest source. A later sample
differs by 59 and 6. The frozen control has no difference.
[ext4](https://github.com/torvalds/linux/blob/v6.18/fs/ext4/super.c#L6126-L6156)
writes the totals to the superblock separately. The
[checker](https://github.com/tytso/e2fsprogs/blob/v1.47.0/e2fsck/problem.c#L2177-L2189)
can report either discrepancy and still exit zero.

The recorded live run ends with the first read-only scan. The control
also refreshes the totals and repeats that scan. The
[current launcher](scripts/run.sh) checks every line, requires exactly
one recovery message and exit zero, allows only these two global
diagnostics on a live copy, and requires a clean scan after the refresh.
It never corrects the original. The [control tests](logs/check-root.log)
cover four good and nine negative cases on the original shell checker.
The [Python replacement](scripts/root_check.py) also rejects incomplete
reports, duplicate replay messages and unpaired prompts in
[transcript tests](logs/strict.log). The original [shutdown log](logs/kernel-t28.log)
identifies the retained files by hash.

## Reproduce

Use the [isolated lab instructions](../../docs/lab.md#exercise-a-writable-root).
Run the three commands in the table in order. The checker accepts case
names to select individual archived transcripts. Its percentiles use nearest
rank. `disk_us` covers the scratch order including confirmation.
For the separate control on a new output directory, run
`python3 scripts/control.py vmlinuz template.ext4 copies` then
`bash scripts/test-check-root.sh copies` with e2fsprogs installed.
Run `python3 scripts/test_root.py` for the parser tests.
