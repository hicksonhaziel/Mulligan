# Can a running guest recover under load and after shutdown?

[Source ec9ddf2d3](https://github.com/hicksonhaziel/virtax/tree/ec9ddf2d33091091e7a2fd5250215bfc45930406)
runs in the [same nested lab](../../docs/lab.md#run-under-load). Boxd
6.18.0-boxd6 (AMD, 8 vCPUs, 32 GiB) hosts Ubuntu 7.0.0-56-generic
(7 vCPUs, 24 GiB, TSC). The [stock module](logs/preflight.log) backs the
guest's RAM. The [test build](logs/checks.log) is unoptimized. The
[read-only guest](logs/root.log) uses Virtax Linux 6.18.66, 512 MiB and
one processor unless noted. Each case starts one new VM.

| Run with `bash run.sh CASE` | Result |
|---|---|
| [load](logs/load.log) | Seed 1374496523. All 1,000 returns pass the fast checks and both pre-opened socket challenges. 41 also pass both whole-RAM hashes |
| [two](logs/two.log) | 10 returns under load with two processors |
| [panic](logs/panic.log), [reboot](logs/reboot.log), [triple](logs/triple.log), [power](logs/power.log) | 20 recoveries apiece. Each run has one boot and one digest. [How the guest triggers each event](../../docs/design.md#when-the-guest-shuts-down) |
| [rpc](logs/rpc.log) | Mark, three rewinds, unmark over Unix gRPC. No mark, busy and stale mark refused. Every second rewind and an explicit request return a digest |
| [capture](logs/capture.log) | Failed capture after quiescence resumes. A new mark and unmark succeed |
| [nohash](logs/nohash.log), [smoke](logs/smoke.log) | The 256 MiB counter guest verifies a 64 MiB scan five times without rewind hashes and three with them. [Timings](../../docs/benchmarks.md#rewind-without-the-ram-hashes) |

## Faults

Run each named case separately. A detected fault normally exits 101.
The half-release case expects the failed operation and exits zero only
after checking that the VM stays parked. The two single-page KVM probes
use [probe.sh](scripts/probe.sh) instead of the Linux guest.

| Planted change | Observation |
|---|---|
| 1. Keep the discarded queue positions | [Initially missed](logs/trial-held.log). A required post-mark read exposes [33 instead of 23](logs/held.log) |
| 2. Change one queue index by one | [queue](logs/queue.log) reads 22 instead of 23 |
| 3. Skip the IOAPIC after changing the selector | [ioapic](logs/ioapic.log) differs at byte 0x10 |
| 4. Skip serial restore with a byte pending | [serial](logs/serial.log) differs |
| 5. Flip one bit in each of two runs | [msr](logs/msr.log) catches STAR, [xsave](logs/xsave.log) catches byte 0xa0 |
| 6. Skip TSC_ADJUST after a guest write | [adjust](logs/probe.log) retains 7 instead of 0 |
| 7. Forward the power port to the end handler | [end](logs/end.log) receives PowerOff instead of parking |
| 8. Thaw before proof | [early](logs/early.log) catches a running device before the hash |
| 9. Fail release halfway | [half](logs/half.log) drops 8,298 of 16,597 private pages before EINVAL. Resume and a second rewind are refused |
| 10. Omit the forced flush | [tlb](logs/probe.log) counts zero on entry versus one with the change enabled |
| Extra control, reuse the saved TSC offset | [t3](logs/t3.log) fails the host time bound on rewind two |

For the wider delay window, completed forks, console fragments and
two additional KVM tests, see the [separate load experiment](closing/README.md).
The [clock-page experiments](closing/clock.md) check the writable layer
after processor restore.

## Reproduce

Follow the [lab instructions](../../docs/lab.md#run-under-load). Run the
table cases one by one. In Ubuntu run `bash probe.sh` and
[`bash regress.sh`](scripts/regress.sh) with [host.sh](closing/scripts/host.sh) in `~/phase2`. The current launcher adds two settle tests to the archived run. The [regression](logs/regress.log)
uses four KVM state tests and a separate Ubuntu 6.8.0-147-generic guest
with a temporary tap for idle and busy save and the network carry case.
The four KVM tests, both save cases and all three carry cases pass.
The [crate suite](logs/checks.log) passes 284 tests in its default run.
Use `cargo test --locked -p virtax-vmm` on the build host.
The [kernel log](logs/kernel.log) records the return to kvm-clock.

From this directory run `python3 scripts/check.py | diff -u data/summary.txt -`
to verify the archived transcripts. It replays the requested delays and
nonces. Instruction scheduling varies. [State and exclusions](../../docs/state.md)
describe the comparison. There is no writable disk, external peer or
claim of native timing in the rewind cases.

Earlier experiments have their own executable hashes. Before `0f7956927`,
[reference time](logs/initial-nohash.log) and [runtime](logs/runtime.log)
differed while parked. Before `6f20088be`, the first queue test passed
with the fault present and [LAPIC priority](logs/live-second.log) differed
on the second rewind. These four development runs explain the changes.
Their exact intermediate sources are untagged. The [anonymous-memory
comparison](../../docs/benchmarks.md#cost-of-the-extra-vm) has no guest OS.
The capture wrapper replaces IPv4 strings with `[address]`, including
the tap addresses in the ping output. It also filters Boxd hostnames
and connection ports. The script shows the isolated test subnet. Boot
logs retain public kernel credits and guest identifiers.
