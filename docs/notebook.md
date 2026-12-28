# A job survives the return

The [host](../runner/src/main.rs) creates a 4 MiB memfd and seals its
size. A control socket carries one event per stop and a deadline for the
next job. The [agent](../agent/src/main.rs) runs a numbered child command.
The [shared layout](../notebook/src/lib.rs) uses aligned atomic words and
release/acquire publication. This lab accepts only its built-in tasks.

| Offset in bytes | Contents |
|---|---|
| 0 | Signature, version and size |
| 64 | Host epoch, published after the job |
| 128 | Guest state, with DONE published last |
| 192 | Result sequence, length, CRC32, epoch, exit status and omitted length |
| 4096 | Next sequence, task and epoch |
| 65536 | Ring of 4096-byte output records |

The guest remembers the starting epoch in its own RAM. After a return,
it sees a different epoch in the shared file and picks up the new job.
The host checks the event, expected epoch, sequence, bounded length,
checksum, child status and expected output. A complete result without a
bell still times out. A fall takes precedence over a complete result.
CRC32 detects accidental damage. Both participants trust the lab image.

## Result format version 2

A job can finish successfully with no output. For longer output the
agent keeps the last 4,096 bytes and writes the number omitted at byte
232. The checksum covers both counts, the retained bytes, status, epoch
and sequence. Both parties require version 2. A valid nonzero exit is
`Failed`. A broken record or a fall is `Crashed`.

Only M and B are valid guest port writes. Fall notifications come
directly from the processor barrier. The [process cases](../evidence/phase-5/logs/offline.log)
include an ordinary failure with the correct text, empty output, long
output and an invalid bell. [Tests](../evidence/phase-5/logs/unit.log)
also change the status word after the checksum is stored.

## Run without a VM

Build on x86-64 Linux with the Rust musl target installed.

```bash
cargo test --locked --workspace
cargo build --locked --release --target x86_64-unknown-linux-musl
bin=target/x86_64-unknown-linux-musl/release
timeout 180 "$bin/mulligan-host" offline "$bin/mulligan-agent"
```

The single-threaded agent forks from a fixed return point. Its child
starts a job, writes into the shared file and exits. The parent stays
at that point for the next fork. The original [version 1 process transcript](../evidence/phase-4/logs/offline.log)
shows a half-written record at SIGKILL, a missing bell with a valid record,
and two bells. The [unit tests](../evidence/phase-4/logs/unit.log) also
check stale records, invalid checksums and publication order. These
processes exercise the protocol independently of KVM.

## Return inside a VM

The opt-in [VMM](https://github.com/hicksonhaziel/virtax/blob/905561ee5198e39ef3c5203dcbb73272a33a2c48/worker/vmm/src/vm/notebook.rs)
maps the file in its own KVM slot, after the reserved assets slot. Its
guest address is 0xe0200000. The range sits above the low PCI window,
ECAM and hotplug registers and below the IOAPIC. Both low and high RAM
exclude that hole. The mapping stays outside the memory regions given
to the storage server and to the host module.

A job runs in a subprocess of the agent. A separate supervisor holds PID 1.
The agent drains the console before marking. Otherwise bytes queued in the
guest terminal can return repeatedly, as in the [initial smoke run](../evidence/phase-4/logs/notebook-smoke.log).
A host-side console cut can only separate bytes already received.

Writing a byte to port 0x5100 signals the coordinator. The processor
never waits for itself to park. A separate fall signal wakes the same
coordinator on reset or shutdown. The VMM latches the fall and checks
it again when the processors park. It drains any duplicate bell, cuts
the console, and exchanges a message with the host before restarting
the processors. A stale or damaged record counts as a crash. The
[offline replay](../evidence/phase-4/logs/offline-drained.log) and
[tests](../evidence/phase-4/logs/unit-drained.log) use the same agent
and host binaries as the [plain QEMU checks](../evidence/phase-4/logs/drained.log).

The local socket belongs to the experimental driver. No public orders API,
network transport or external vsock stream is involved. The guest has
no job isolation beyond the disposable VM and runs trusted commands.

## Two processors

In the [paired guest](../agent/src/paired.rs) the agent runs on CPU 0.
A thread on CPU 1 advances an atomic counter. Each return checks forward
progress and reads two page mappings 2 MiB apart, then swaps them and
checks the new values. The mapping changes exercise different leaf page
tables. Nested hardware can mask a missing translation flush, so the
[separate counter test](../evidence/phase-2/logs/probe.log) still matters.

The [plain QEMU transcript](../evidence/phase-5/logs/paired.log) contains
ten guest actions and five write sizes. The curve allocates its memory
before marking. Each job checks the initial byte of each requested page
and changes it. Even the zero-page case runs the agent and its child.
