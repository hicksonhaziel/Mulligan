# State at a mark

Source paths below are relative to worker/vmm/src/vm in the
[measured checkout](../evidence/phase-0/logs/source.log). They identify
owners and restore requirements. The [stock transfer](../evidence/phase-0/logs/vmm.log)
exercises a fresh VMM.

| State | Owner | Live restore requirement |
|---|---|---|
| Guest RAM and layer identity | worker/kernel/src/memory.rs, Memory::release | Validate the writable layer, then release its pages and propagate errors |
| Partially completed I/O | vcpu.rs, settle | Complete it before restoring registers |
| Registers, FPU, MSRs, events, debug | arch/x86_64/state.rs, restore_processor | Preserve CPUID and exclude MSRs that write RAM |
| Address translations | arch/x86_64/state.rs, restore_processor | Discard translations after changing page tables |
| TSC and KVM clock | arch/x86_64/state.rs, run_on | Derive the shift from the current offset |
| Paused time | mod.rs, Vm::resume | Discard the clock of the abandoned execution |
| Local APIC and timer deadline | arch/x86_64/state.rs, restore_processor | Install the deadline after the local APIC |
| PIC, IOAPIC and PIT | arch/x86_64/state.rs, restore_chips | Reconcile pending interrupts before running |
| Queue positions and vhost writers | virtio/mod.rs, quiesce and thaw | Exclude concurrent writers and stale queue positions |
| Serial, RTC and ACPI time | mod.rs, Built::set | Retain handles to live devices |
| Disk and page cache | worker/storage, volume backend | Require read-only media until disk writes can be rolled back |
| Tap traffic, console input and async faults | mod.rs, Vm::type_in and Vm::save_timed | Keep host input outside the saved interval |
| Test coordination | External to guest RAM | Preserve the next command across rewind |
