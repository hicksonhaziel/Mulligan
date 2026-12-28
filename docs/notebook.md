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
| 192 | Result sequence, length, CRC32, epoch and exit status |
| 4096 | Next sequence, task and epoch |
| 65536 | Ring of 4096-byte output records |

The guest remembers the starting epoch in its own RAM. After a return,
it sees a different epoch in the shared file and picks up the new job.
The host checks the event, expected epoch, sequence, bounded length,
checksum, child status and expected output. A complete result without a
bell still times out. A fall takes precedence over a complete result.
CRC32 detects accidental damage. Both participants trust the lab image.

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
at that point for the next fork. The [process transcript](../evidence/phase-4/logs/offline.log)
shows a half-written record at SIGKILL, a missing bell with a valid record,
and two bells. The [unit tests](../evidence/phase-4/logs/unit.log) also
check stale records, invalid checksums and publication order. These
processes exercise the protocol independently of KVM.
