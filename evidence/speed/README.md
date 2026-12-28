# Can we avoid dropping the same pages every time?

All three policies use the same [load image](../phase-2/logs/root.log)
and the [nested lab](../../docs/lab.md#run-under-load), with one CPU,
512 MiB of RAM and read-only disk. Linux 6.18.66 runs inside Ubuntu
7.0.0-56-generic, hosted by Boxd 6.18.0-boxd6. Each case boots once,
then repeats the same 120 requested delays below 8 ms. The seed is
1374496523. Six rounds include both whole-memory hashes. The other
114 include training and relearning. Every return checks both sockets,
a direct read and a fresh nonce.

* **All** releases the entire memory region. This remains the default.
* **Runs** lists private ranges and releases each one. This trades more
  calls for a shorter walk.
* **Hot** takes up to 256 private pages from the first run, intersects
  with two more runs, then restores the common pages in place. It drops
  the set after 64 rounds and learns it again. Every other page goes
  through ordinary release. The before-CPU proof requires exactly the
  retained set and checks all its bytes. The second proof checks those
  bytes again and allows [unchanged clock pages](../phase-2/closing/clock.md).
  The [flush probe](logs/probe.log) still detects the omitted flush.

The [first build](logs/checks.log) searches for the first unequal byte
on every private page. The [second build](logs/checks-slice.log) compares
whole slices first and locates the byte only on mismatch. A
[one-byte change](logs/byte-slice.log) on the enabled clock page is still
refused at the correct offset. Both builds are unoptimized. Boot layout,
the number of pages touched and host scheduling vary between runs.

## Median and p99 in milliseconds

[All timings and release counts](data/summary.txt). The cycle ends at the
guest reply. The two proof steps include ownership and processor checks.

| Build and case | Release p50 | Proof p50 | Rewind p50 | Cycle p50 | Cycle p99 |
|---|---:|---:|---:|---:|---:|
| [a63c62b49](https://github.com/hicksonhaziel/virtax/tree/a63c62b49) [all](logs/all.log) | 17.932 | 0.322 | 21.808 | 72.122 | 86.734 |
| [Runs](logs/runs.log) | 1.778 | 0.305 | 5.500 | 63.303 | 81.681 |
| [Hot](logs/hot.log) | 0.502 | 19.092 | 22.478 | 27.305 | 55.931 |
| [ca4e7bad3](https://github.com/hicksonhaziel/virtax/tree/ca4e7bad3) [all](logs/all-slice.log) | 17.455 | 0.233 | 20.930 | 69.456 | 92.653 |
| [Runs](logs/runs-slice.log) | 1.613 | 0.223 | 5.155 | 61.767 | 79.971 |
| [Hot](logs/hot-slice.log) | 0.529 | 0.659 | 3.989 | 8.842 | 57.852 |

Retaining pages shortens the wait for the next answer. The first
implementation spends much of the saved time checking identical pages
one byte at a time. The slice comparison removes that cost in this build.
The slow tail includes rounds that drop and relearn the set. These are
single-boot measurements per policy, with no writes to disk.

## Reproduce

Use the [load lab](../../docs/lab.md#run-under-load) at each linked
revision, with the original `load.ext4` and the
[launcher](../phase-2/closing/scripts/run.sh) and
[host monitor](../phase-2/closing/scripts/host.sh) from the wider test.
In Ubuntu run `bash run.sh speed-all`, `bash run.sh speed-runs`, then
`bash run.sh speed-hot`. The latter two require the testing feature,
which the lab test enables. Use [probe.sh](../phase-2/scripts/probe.sh)
for the flush check and `bash run.sh clock-byte` for the refusal.
From this directory run
`python3 scripts/compare.py | diff -u data/summary.txt -` without a VM.
Capture replaces network addresses and Boxd hostnames.
