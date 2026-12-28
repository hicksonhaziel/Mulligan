# The first format attempt

The [first smoke test](logs/smoke.log#L391-L414) timed out after two
returns. The [in-flight observation](logs/observation.log) and
[post-exit check](logs/after-smoke.log) show unchanged backing bytes.
That run used an [earlier image](logs/root.log) and an uncommitted driver
on top of `0b5a81e35`. The log identifies the executable by hash.
[This source patch](scripts/trial.patch) reconstructs the earlier guest
from the current source for inspection.

A separate [plain QEMU reproduction](logs/plain-hang.log#L47-L56) used
the same PID 1 binary, software emulation and Ubuntu mainline 6.18.0.
The guest froze its root and waited for a formatter that
[tries to create a file there](https://github.com/tytso/e2fsprogs/blob/v1.47.0/lib/ext2fs/ismounted.c#L204-L215).
Only the waiting process could thaw the root. The current guest builds
the replacement in tmpfs and requests blocked task stacks after 60 s.

In the [new plain QEMU run](logs/dry-run.log) the replacement destroys
ext4 metadata and PostgreSQL loses its WAL writer. That VM has no rewind.
Each order sequence uses a new temporary snapshot. The same template hash
appears at both ends. The collection filter replaces dotted IPv4-like
strings and lab hostnames, including the numeric suffix of the Ubuntu
package version. The saved transcripts retain the collected bytes.

## Reproduce the guest checks

The first case ran with `bash run.sh disk-smoke` on a 512 MiB,
single-processor guest with a 384 MiB ext4 image. The machine was a
Boxd 8 vCPU, 32 GiB VM running Linux 6.18.0-boxd6, then Ubuntu
7.0.0-56-generic and the stock module, then the Linux 6.18.66 guest.
[Ubuntu kernel log](logs/kernel.log). The earlier image also passed
a [PostgreSQL startup check](logs/postgres-preflight.log).

Build a fresh image from [root.sh](scripts/root.sh) and
[init.c](scripts/init.c) in `~/phase3` on disposable Ubuntu 24.04 as
UID 1000. The build needs static BusyBox, static libc, e2fsprogs,
timezone data and access to the PostgreSQL 16 packages. Use the
[guest kernel](../phase-2/logs/preflight.log) in a directory on the outer
QEMU host with that image and [dry-run.py](scripts/dry-run.py).
Run the following only on the disposable image.

```bash
set -e
sha256sum template.ext4
for step in i vi vd vm vf vku live-i live-vi live-vku; do
    python3 dry-run.py vmlinuz template.ext4 "$step"
done
sha256sum template.ext4
```
