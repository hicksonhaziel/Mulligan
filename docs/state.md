# State at a mark

The [load test](../evidence/phase-2/logs/load.log) runs on x86-64 with
one fixed memory region and a read-only block export. Rewind needs sole
control of the memory layers. The VMM accepts one or two fixed processors.
Build with the `rewind` feature. Other builds return an unimplemented
status for the three orders.

Paths below start at
[worker/vmm/src/vm in 2dbc5cb54](https://github.com/hicksonhaziel/virtax/tree/2dbc5cb547d04d5db928cf9ae48ee569c81d9b80/worker/vmm/src/vm).
The [lab](lab.md#run-under-load) lists the inputs.

## What goes back

| State | File and function | Restore and check |
|---|---|---|
| Unfinished port and memory accesses | `mod.rs:1877` pause, `vcpu.rs:594` settle | Complete pending accesses before parking. A KVM shutdown parks directly |
| Ownership and topology | `rewind.rs:136,210,367` lab_memory, capture and rewind_checked | Require fixed RAM and CPUs, no put-away and matching VM, region and layer. Require an empty writable layer immediately after release. Check ownership again after processor restore, even on a fast rewind |
| RAM | `rewind.rs:367` rewind_checked, `rewind/prove.rs:136` ram | Release the full region. On a full check hash all stretches twice, after release and after restoring processors. Locate the first differing byte against the original capture |
| PCI and virtio | `pci.rs:621` stage, `virtio/mod.rs:1026` restore_transport | Restore PCI address, pending eject bits, device config, transport, MSI-X and [queue positions](decisions/0003-restore-queues-while-parked.md). Read the staged state through the save path before thaw |
| Serial | `serial.rs:244,263` Port::restore and save | Keep the interrupt and output channel. Rebuild registers and input FIFO. [Skipping restore](../evidence/phase-2/logs/serial.log) leaves an extra byte |
| ACPI timer and RTC | `arch/x86_64/legacy.rs:136,196` set_count and set_setting | Check timer base and CMOS index. The timer keeps counting. RTC setting is a no-op and the clock still reads host UTC |
| PICs and IOAPIC | `arch/x86_64/state.rs:531` restore_interrupts, `rewind/prove.rs:165` devices | Set all three controllers, then read each from KVM. [A changed selector](../evidence/phase-2/logs/ioapic.log) differs at byte 0x10 |
| Registers and events | `vcpu.rs:426` restore, `arch/x86_64/state.rs:300` restore_registers, `rewind/prove.rs:23` processor | Restore on each parked thread. Read back general, special and debug registers, MP state, XSAVE, XCRs, MSRs, LAPIC and pending events from KVM. Check TSC frequency. Keep the original VM's CPUID |
| Address translations | `arch/x86_64/rewind.rs:18` processor | Toggle CR4.PGE before restoring CR4. The [counter test](../evidence/phase-2/logs/probe.log) checks the flush on the next guest entry |
| LAPIC and deadline | `arch/x86_64/rewind.rs:18,65` processor and clocks | Install the saved LAPIC before the ordinary register restore sets it again. Compare every byte. Arm the deadline afterwards |
| TSC and KVM clock | `arch/x86_64/state.rs:424,448` still and run_on, `arch/x86_64/rewind.rs:65` clocks | Use CPU 0's live offset, restore relative offsets and subtract one elapsed tick count. Check equal changes from the mark, deadlines, TSC bounds and KVM stability. Discard the clock of the abandoned pause |
| Guest shutdown | `vcpu.rs:78,607` fall and run, `arch/x86_64/legacy.rs` Power and Keyboard | Retain a reset or poweroff at the barrier until rewind consumes it. The [ordinary ending path](../evidence/phase-2/logs/end.log) would stop the guest |

## What may differ

The checker reads every saved MSR. Four have special rules.

* The TSC (`0x10`) advances during measurement. CPU 0 must fall within
  the measured host interval. Each processor's offset relative to CPU 0
  must equal the marked difference. A [stale offset](../evidence/phase-2/logs/t3.log)
  fails on the second rewind.
* The TSC deadline (`0x6e0`) must match exactly after arming. The LAPIC
  write can cancel it, so the earlier register check defers this comparison.
* [Hyper-V VP runtime](../evidence/phase-2/logs/runtime.log) (`0x40000010`)
  and [reference time](../evidence/phase-2/logs/initial-nohash.log)
  (`0x40000020`) can advance while the processor is parked.
  [KVM derives them from runtime and elapsed time](https://github.com/torvalds/linux/blob/v7.0/arch/x86/kvm/hyperv.c#L1587-L1710).
  The checker excludes their values from equality.

[TSC_ADJUST](https://github.com/torvalds/linux/blob/v7.0/arch/x86/kvm/x86.c#L4041-L4053) must match. The VMM skips writes to both wall-clock MSRs
because [a write changes RAM](../evidence/phase-1/logs/wall.log). Their
readable values still have to match. The KVM clock is set to the marked
value and checked for stability. No test requires elapsed wall time to
stand still.

## Clock pages

Restoring an enabled system-time MSR can [map its page for writing](https://github.com/torvalds/linux/blob/v7.0/arch/x86/kvm/x86.c#L2450-L2470).
After processor restore, `rewind/prove.rs:78` translates held pages to guest
addresses. Each must match an enabled saved system-time address (0x12
or 0x4b564d01 with bit zero set) and equal the original 4 KiB byte for
byte. Two processors can [share a page](../evidence/phase-2/closing/logs/trace-fall.log).
The checker rejects both [a different page](../evidence/phase-2/closing/logs/fast-wall.log)
and [a changed byte on the right page](../evidence/phase-2/closing/logs/clock-byte.log).

## Writable storage

The [scratch volume](../evidence/phase-3/README.md) adds one state
transition while all queues are stopped. The VMM sends each command
through [Disk::order](https://github.com/hicksonhaziel/virtax/blob/f637441740a5858348e8be73330d5368bcf5e695/worker/vmm/src/vm/rewind/disk.rs).
The server checks the old state and
[changes the map](https://github.com/hicksonhaziel/virtax/blob/0b5a81e3518be72296d41a934f8714f4b19f617a/worker/storage/src/vhost/scratch.rs#L221-L277).
The disk generation advances even when RAM returns to the same bytes.
The host keeps the counter outside the guest. Backing writes stop at
the mark and the map must be empty on return, before queues restart.
An ambiguous storage response leaves the VM parked.

## Limits

The VMM checks its own view of the transport. A successful
[guest exchange](../evidence/phase-2/logs/load.log) also exercises the
backend after thaw. The profile excludes external networking, ordinary
writable disks, hotplug, concurrent layer operations and external input replay.
Only both ends of connections inside the guest can return together.
Host console output, the test driver and its timestamps remain outside
the mark. There is no explicit drain of asynchronous page faults or
save of an x86 PIT. The guest uses TSC deadlines.

The [second return in an early run](../evidence/phase-2/logs/live-second.log)
read 0xe0 at LAPIC priority byte 0xa0 where the mark had 0x10.
[Linux 7.0](https://github.com/torvalds/linux/blob/v7.0/arch/x86/kvm/lapic.c#L3256-L3298)
updates priority before refreshing its APICv bookkeeping. A cached
in-service interrupt from the discarded execution could explain the
difference. The [1,000-return run](../evidence/phase-2/logs/load.log)
uses two LAPIC installations and checks that byte on every return.
