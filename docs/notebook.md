# A job survives the return

In process tests the [host](../runner/src/main.rs) creates a 4 MiB memfd and seals its
size. A control socket carries one event per stop and a deadline for the
next job. The [agent](../agent/src/main.rs) runs one child per job.
The [shared layout](../notebook/src/lib.rs) uses aligned atomic words and
release/acquire publication.

| Offset in bytes | Contents |
|---|---|
| 0 | Signature, version and size |
| 64 | Host epoch, published after the job |
| 128 | Guest state, with DONE published last |
| 192 | Result sequence, length, CRC32, epoch, exit status and omitted length |
| 256 | Incomplete output epoch, sequence and published byte count |
| 4096 | Sequence, task, epoch, command length, CRC32 and bytes |
| 65536 | Ring of 256 KiB output records |

The guest remembers the starting epoch in its own RAM. After a return,
it sees a different epoch in the shared file and picks up the new job.
The host checks the event, expected epoch, sequence, bounded length,
checksum, child status and, for built-in tests, expected output. A complete result without a
bell still times out. A fall takes precedence over a complete result.
CRC32 detects accidental damage. Both participants trust the lab image.

## Command and result format version 3

[Command jobs](../notebook/src/command.rs) carry an absolute directory
and an argument vector. Each field ends with a zero byte. Empty arguments
survive. The CRC covers epoch, sequence, kind, length, padding field
and bytes. An old command with a new header fails the check.
The host publishes the epoch last. Both participants reject version 2.

The agent runs the program directly. Standard input is empty. Standard
output and error share a pipe. Exit codes are 0 through 255, a signal is
256 plus its number, and an I/O error is 512 plus the OS error number
if available. Only zero passes. [JUnit output](../runner/src/commands.rs)
escapes XML and replaces illegal characters. The notebook keeps raw bytes.

The foreground process determines completion. If descendants inherit the
pipe, the agent drains it for at most 20 ms after observing exit. A return
discards background processes. The offline harness removes the process
group. A single result bell arriving between deadline and park counts
as a timeout. Invalid or duplicate bells still abort the batch.

A job can finish successfully with no output. For longer output the
agent keeps the last 262,144 bytes and writes the number omitted at byte
232. The checksum covers both counts, the retained bytes, status, epoch
and sequence. A valid nonzero exit is
`Failed`. A broken record or a fall is `Crashed`.

During a command the agent also [streams diagnostics](../notebook/src/progress.rs)
to two slots separate from the current result. Each chunk fits in half
that space. If a guest falls during an append, the preceding published
tail is intact. The host reads the last 256 KiB only after parking,
matches both job identifiers and labels the output incomplete. It never
uses these bytes as a verdict. A timeout and a guest crash remain
distinct, even if the last bytes say that the test passed.

Only M and B are valid guest port writes. Fall notifications come
directly from the processor barrier. The earlier version 2 [process cases](../evidence/phase-5/logs/offline.log)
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

To run a list of commands with the same local process harness, use

```bash
printf '%s\n' first second > names
"$bin/mulligan-host" run --offline "$bin/mulligan-agent" --dir /tmp \
  --each names --report results.xml --timeout 10 -- /usr/bin/printf '%s\n' '{test}'
python3 evidence/phase-6/scripts/commands.py
```

Only use trusted programs. The offline harness runs with your own
permissions and shares your filesystem. The timeout is in seconds.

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

## Installed command mode

Set `VIRTAX_REWIND_DIR` on both the worker and the storage server.
Use an absolute directory accessible only to their administrator
(mode 0700). With the machine stopped, place a file named for its exact
machine ID there. Write `commands` on one line to select a notebook
and [scratch storage](https://github.com/hicksonhaziel/virtax/blob/9c010cd74/worker/storage/src/blocks.rs).
Use `manual` for scratch storage with individual mark and rewind orders.
Other machines keep their usual attachments. A second field sets the maximum
number of changed 4 KiB pages per attachment. For example, `commands 131072`
allows 512 MiB. The default is 65,536 pages. Remove the file after
stopping the VM.

The storage server latches exhaustion until reset. The VMM checks
the old flag and the new generation. On exhaustion it sends `S`, accepts
only a stop and acknowledges unmark. The host discards the affected
result and exits with status 2. Use the process status even if the
report contains earlier successful jobs.

Use direct kernel boot, one or two fixed processors, one fixed memory
region, put-away off, one writable boot disk and no network devices.
Include the agent and all test dependencies in the guest. Run
`mulligan-agent serve` as guest root. It requires the kernel argument
`mulligan.commands=3` supplied by the [selected VMM](https://github.com/hicksonhaziel/virtax/blob/98a3a8698/worker/vmm/src/orders.rs).
The guest is disposable. Use trusted jobs only.

The [run order](https://github.com/hicksonhaziel/virtax/blob/51b67a543/worker/vmm/src/orders/run.rs)
accepts one local controller per boot. The host opens the VMM's
size-sealed file through the socket peer's process ID, takes an exclusive
lock and checks that the book is unused. Run on the same host, as root,
with the same process namespace. For example,

```bash
mulligan-host run --socket "$VIRTAX_REWIND_DIR/$machine.run" --dir /tmp \
  --each names --timeout 60 --report result.xml -- /bin/sh /job '{test}'
```

`--prove N` requests a full reference and a proof every N jobs.
The host copies the result and publishes the next job while the processors
are parked. A separate thread writes stdout and JUnit in order. With a
blocked reader the queue can grow to one result per job in the input
list, up to 256 KiB of output each. A zero deadline ends the batch. Success requires the unmark
acknowledgement. If the controller disappears, the VMM parks the machine
and reserves it for deletion. A stopped controller cannot reopen the run.
The [socket tests](https://github.com/hicksonhaziel/virtax/blob/51b67a543/worker/vmm/src/orders/run/tests.rs)
substitute a fake machine for KVM.

### Prepare a machine for jobs

[Install the server](install.md) first, with `mulligan-host` and the
repository on it. The agent goes into the guest, at `/mulligan-agent`. This
machine sleeps on its first start, so that the agent can be copied in, and
runs it on every later one. It has no network.

```bash
vx disk from-image docker.io/library/alpine:3.24 --name jobs-boot
vx disk wait DISK
vx machine create DISK --name jobs --cpus 1 --memory 1G -- \
  sh -c '[ -x /mulligan-agent ] || exec sleep 3600; exec /mulligan-agent serve'
vx machine wait MACHINE running
vx machine fs write MACHINE /mulligan-agent --mode 755 --input ~/mulligan/mulligan-agent
vx machine exec MACHINE -- sync
vx machine stop MACHINE
vx machine wait MACHINE stopped
```

Select it on the server, start it, and run the example within three minutes.
After that the agent gives up.

```bash
echo commands | sudo tee /run/virtax/rewind/MACHINE
vx machine start MACHINE
vx machine wait MACHINE running
cd ~/mulligan-src
sudo .venv/bin/python examples/python/jobs.py MACHINE
```

It prints five lines that start with `pass`. A machine takes one run each time
it starts, so stop and start it before the next.

```bash
sudo node examples/typescript/jobs.mts MACHINE
```

Here job 3 panics the guest's kernel. It comes back as `crash`, and job 4
passes. Clean up as in [the first rewind](install.md#3-the-first-rewind).

## Restoring a prepared session

On the isolated worker, set the stopped parent to `source` in the same
directory. Prepare the database and collect the tests in that guest.
Have the application wait **before** starting the agent. Capture a
normal point and stop the parent. The point contains no notebook.

Write `fork` and an optional page limit to a file named for the point
before creating any copies. The [worker](https://github.com/hicksonhaziel/virtax/blob/9fbc0ca5f/worker/bin/src/work.rs#L11013-L11022)
links this setting under each new machine ID before opening its disks.
Leave the file unchanged. Remove the point name once all selected
copies are running. Each machine keeps its own link until cleanup.
This switch applies to every restore of the point on that worker while
the file is present. Use a dedicated point.

Call [image.point](https://github.com/hicksonhaziel/virtax/blob/144ec78e8/sdk/typescript/src/internal/things.ts#L253-L267)
once per fork. Its return value identifies a writable copy of the
boot disk. Sharing that value asks two machines to use the same disk.
The [VMM](https://github.com/hicksonhaziel/virtax/blob/9fbc0ca5f/worker/vmm/src/orders.rs#L828-L875)
gives each restored fork a fresh notebook and run socket. Check the
boot ID and collection, then signal each guest to start its agent.
Each controller takes its own mark after the restore has settled.
The [example](../evidence/phase-6/scripts/installed.ts) uses a file
in the guest for that signal and checks the same ordinary neighbour
before and after the batch.

The [run socket name](https://github.com/hicksonhaziel/virtax/blob/f17049d87/worker/vmm/src/orders/run.rs)
belongs to the held run. Unmark or stop removes it even when the
controller has yet to send its first order. On controller loss the
machine stays reserved until stop. Remove the machine setting after
the VM has stopped and the socket is gone. Delete the boot disk with
the disposable machine.

## Two processors

In the [paired guest](../agent/src/paired.rs) the agent runs on CPU 0.
A thread on CPU 1 advances an atomic counter. Each return checks forward
progress and reads two page mappings 2 MiB apart, then swaps them and
checks the new values. The mapping changes exercise different leaf page
tables. Nested hardware can mask a missing translation flush, so the
[separate counter test](../evidence/phase-5/logs/flush.log) still matters.

The [plain QEMU transcript](../evidence/phase-5/logs/paired.log) contains
ten guest actions and five write sizes. The curve allocates its memory
before marking. Each job checks the initial byte of each requested page
and changes it. Even the zero-page case runs the agent and its child.

## Adaptive orders

For a local controller, `run --each -` reads one nonempty UTF-8 line
per job. The host substitutes it for `{test}` as a single argument.
Each reply has a line with the sequence, outcome, omitted byte count,
retained byte count and elapsed microseconds, then exactly the retained
bytes. Read the entire reply before choosing the next line. Close
stdin to unmark and require a successful controller exit. A test verdict
inside a successful command is separate from the command's exit code.

The [Python reader](../pytest-mulligan/mulligan/engine.py) checks sequence
and length. The peer has at most 30 seconds to submit the next order at
a live boundary. A blocked reader cannot extend that deadline. Use a
finite list for a host JUnit report. In a guest, `mulligan-agent request
SOCKET TEXT` sends one request to a prepared session and copies its reply
to stdout. The [process check](../evidence/phase-6/logs/stream.log) covers
binary framing, truncation, silence, failure and the session socket.

The [two-controller check](../runner/src/commands.rs) accepts two real
run sockets in `MULLIGAN_LEFT` and `MULLIGAN_RIGHT`. In the test build
only, the second controller tries to claim the first file through a
separate open before claiming its own. It requires the exclusive lock
to refuse the duplicate. Both controllers then have to run a distinct
item and receive unmark. This tests a mistaken controller assignment,
without mapping a shared page into two guests. Run the ignored test
only on two prepared disposable forks.
