# State at a mark

The [counter lab](../evidence/phase-1/README.md) rewinds one x86-64
processor and one memory region. It requires exclusive access to the
module and a read-only disk. The entry points belong to the VMM's
`testing` feature. Ordinary workers have no rewind API.

Paths below are relative to
[worker/vmm/src/vm at 2072fe583](https://github.com/hicksonhaziel/virtax/tree/2072fe5831fdff80d1d40b5da2e0d74bb1e814ba/worker/vmm/src/vm)
unless they start with `worker/`.

## Live rewind

| State | Source and operation | Invariant |
|---|---|---|
| Unfinished port or memory access | `mod.rs:1869` Vm::pause, `vcpu.rs:471,496` settle | Complete pending access before the thread parks |
| Memory ownership | `rewind.rs:35,140,194` Module::region, Vm::mark and Vm::rewind_with | Same VM, region, capacity and writable layer. No put-away |
| RAM | `worker/kernel/src/control.rs:143,448` Control::freeze and holds, `worker/kernel/src/memory.rs:77` Memory::release | Drop the whole writable range, hash every RAM stretch and [check the layer](decisions/0002-check-page-ownership.md) |
| Topology | `mod.rs:1761,1796,1822,1836,1858` resize, plug and unplug | Refuse changes while marked |
| General and special registers, MP state, XSAVE, XCRs, debug, events and MSRs | `arch/x86_64/state.rs:127,300` save_processor and restore_registers, `arch/x86_64/rewind.rs:18` processor | Keep CPUID, filter time MSRs, read back general registers, recheck RAM |
| Address translations | `arch/x86_64/rewind.rs:35` processor and `arch/x86_64/state.rs:303` restore_registers | Toggle CR4.PGE while parked and restore saved CR4. [Omission escapes detection](../evidence/phase-1/logs/tlb.log) |
| Local APIC and deadline | `arch/x86_64/state.rs:317,448` restore_registers and run_on | Install the TSC deadline after LAPIC state |
| TSC and KVM clock | `arch/x86_64/rewind.rs:50` clocks, `arch/x86_64/state.rs:424,448` still and run_on | Apply elapsed ticks to the **current** offset and require a stable KVM clock |
| Pause clock | `rewind.rs:240–248` Vm::rewind_with, `mod.rs:1924,1939` thaw and run | Discard the pause clock and skip the host time notification |

## Outside this guarantee

The [stock transfer](../evidence/phase-0/logs/vmm.log) restores devices in
a fresh VM. Live rewind keeps the existing devices. It requires an idle
disk and serial input synchronized with each reply.

| State | Owner | Limit |
|---|---|---|
| IOAPIC and PIC | `arch/x86_64/state.rs:505,519` save_chips and restore_chips | Fresh VM only. No x86 PIT save or restore found |
| Queue indices, vhost-net and vhost-user | `virtio/mod.rs:815,835,1022` quiesce, thaw and restore, `virtio/net.rs:413` and `virtio/vhost_user.rs:1106` quiesce | Thaw continues at the last pause, which can differ from the mark |
| Serial port, RTC, ACPI timer, PCI address | `mod.rs:1339` Built::set, `serial.rs:244` Port::restore, `arch/x86_64/legacy.rs:105,165,167` set_count, set_setting and set_index | Fresh VM only. The x86 RTC setting method does nothing |
| Disk and page cache | `worker/vmm/tests/support/guest.rs:85` serve_volume and `worker/vmm/tests/rewind_lab.rs:180` boot | Read-only export and mount, tmpfs for writes |
| Network, serial input, async page faults | `virtio/vsock/mod.rs:121` activate, `mod.rs:2095` type_in and `arch/x86_64/rewind.rs:18` processor | No network session, input replay or explicit async fault drain |
| Test coordination | `worker/vmm/tests/rewind_lab.rs:282` rewind | The loop and transcript live outside guest RAM |
