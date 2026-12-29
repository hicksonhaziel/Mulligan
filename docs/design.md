# Rewinding a running machine

A mark identifies a point in a machine's execution. An in-place rewind
requires a consistent view of RAM, the processor and every device that can
change memory. This diagram shows the ordering constraint.

```mermaid
flowchart LR
    A[Running guest] --> B[Park CPUs and settle I/O]
    B --> C[Quiesce device writers]
    C --> D{Operation}
    D -->|Mark| V[Check disk capability if writable]
    V -->|Unsupported| A
    V -->|Ready| E[Save state and freeze RAM]
    D -->|Rewind| F[Validate the memory layer]
    F --> L[Reset scratch disk if present]
    L --> G[Release changes and verify RAM]
    G --> J[Stage devices and interrupt chips]
    J --> H[Restore processors and check state]
    H --> P[Publish next job if attached]
    P --> K[Set clocks and thaw devices]
    E --> M[Flush backing and start scratch if present]
    M --> P
    K --> A
    F -->|Stale| I[Stay parked]
    L -->|Error| I
    M -->|Unconfirmed| I
    G -->|Error| I
    J -->|Error| I
    H -->|Error| I
    K -->|Error| I
```

The [stock transfer check](../evidence/phase-0/logs/vmm.log) exercises
module-backed memory and resumes into a new VMM. A live machine also owns
[resources that survive a pause](state.md). In particular the pause clock
belongs to the execution being discarded. Writing that clock during resume
would move time back to the wrong point.

The [comparison](benchmarks.md) times a replacement through a verified
guest read. Disk contents, external connections and host input have separate
lifetimes. A memory check alone says nothing about those resources.

## One processor and a read-only disk

The [lab test](../evidence/phase-1/README.md) boots a guest once. The
counter writes to tmpfs. At a mark the VMM parks the processor, saves
state and freezes its memory region. Guest writes now land in the new
writable layer. The mark holds the VM identity, region and layer names,
saved state, clock, RAM digest and capture time.

Each rewind checks the identities before releasing pages. The VMM checks
both [bytes and ownership](decisions/0002-check-page-ownership.md). It
then restores the processor and checks RAM again. Writing the wall-clock
MSR during this step [changes the digest](../evidence/phase-1/logs/wall.log).

On the first rewind the live TSC offset still matches the mark. On the
second, the first rewind has already changed it. The VMM reads the live
offset, subtracts the ticks since the marked TSC and checks the result
against the time spent setting and reading the clock. The
[saved-offset experiment](../evidence/phase-1/logs/offset.log) catches
the error on rewind two. Reusing the ordinary resume path would
[replace this clock](../evidence/phase-1/logs/still.log) with the one
from the abandoned execution.

The lab thaws the same block device and sends the next serial command only
after rewind returns. A failure after parking leaves the processor parked.
[The error test](../evidence/phase-1/logs/release-error.log) checks the
barrier directly and attempts both an ordinary resume and a second rewind.

## Restore under load

Devices stay stopped while the VMM [replaces their queue positions](decisions/0003-restore-queues-while-parked.md).
The processor threads execute restore jobs inside the park barrier. The
coordinator waits for every reply before reading KVM state back. It moves
all TSC offsets by the same amount relative to the mark and arms deadlines
last. The initial mark uses the same clock path. Only then does it start the backends and let the processors run.

The [load transcript](../evidence/phase-2/logs/load.log) records the seed
and each requested delay. A fresh number must pass through a Unix stream
and a loopback TCP connection opened before the mark. The guest also
reads a disk page with direct I/O, checks its pattern and reports over the
serial port. Replaying the seed repeats the requests. Host scheduling and
the exact instruction interrupted can vary.

## When the guest shuts down

The [park barrier](https://github.com/hicksonhaziel/virtax/blob/2dbc5cb547d04d5db928cf9ae48ee569c81d9b80/worker/vmm/src/vm/vcpu.rs#L607-L660)
retains the first shutdown reason on a marked machine. The keyboard and
power ports use the same barrier. A shutdown kicks the other processor into the barrier. [Both stay parked](../evidence/phase-2/closing/logs/fall.log) and unmark is refused until recovery.
The ordinary end handler receives no request to free or replace the VM.
An explicit host stop still disposes of it.

The guest runs with `panic=-1`. [SysRq](../evidence/phase-2/logs/panic.log)
and [forced reboot](../evidence/phase-2/logs/reboot.log) exercise keyboard
reset. [Poweroff](../evidence/phase-2/logs/power.log) goes through the power
port. For [triple fault](../evidence/phase-2/logs/triple.log) the guest uses
`reboot=t`, the [x86 triple-fault reboot path](https://github.com/torvalds/linux/blob/v6.18/arch/x86/kernel/reboot.c).
KVM reports shutdown. This last test identifies the path by the boot
argument and exit source. It has no independent hardware trace.

## Control and verification

[The orders service](https://github.com/hicksonhaziel/virtax/blob/2dbc5cb547d04d5db928cf9ae48ee569c81d9b80/worker/vmm/src/orders/rewind.rs)
serializes mark, rewind and unmark with the ordinary VM lifecycle. A
second request can return busy. A missing or mismatched mark returns a
typed refusal before release. The mark identifier is local to the VMM
process. Discard it on restart. Unmark preserves the current execution
and leaves its underlying memory layers in place.

Each rewind checks [ownership and saved state](state.md). With
`--prove N` the VMM also checks all RAM every Nth successful rewind.
Bare `--prove` checks RAM every time. Only a mark created with proof enabled
supports an extra full check. The [socket test](../evidence/phase-2/logs/rpc.log)
uses a period of two and requests an extra check on the third call.
The reply includes released pages, step durations in microseconds and
the digest when computed.

A proof mark keeps a guest-sized reference to locate the first difference.
An [ordinary mark](https://github.com/hicksonhaziel/virtax/blob/8e7d63508/worker/vmm/src/vm/rewind/reference.rs)
copies only the enabled system time pages at capture. To learn a hot
page it releases the writable page first, then reads the underlying
frozen bytes. It can keep the writable page on a later return.
Dropping a page from the selection also drops its reference unless
the clock still needs it. The hot references occupy at most 128 MiB.
A capture error before freeze can [return to service](../evidence/phase-2/logs/capture.log).
If a [release fails partway through](../evidence/phase-2/logs/half.log),
the processors stay parked. Stop the machine after a failed restore.

## A writable root

The [disk lab](../evidence/phase-3/README.md) attaches one disposable
volume. The storage server owns its queues. A control message on the
same socket orders each change after the queues stop. The VMM requires
the new generation and mode in the reply before it resumes the guest.

At mark, the [scratch layer](https://github.com/hicksonhaziel/virtax/blob/0b5a81e3518be72296d41a934f8714f4b19f617a/worker/storage/src/vhost/scratch.rs)
flushes the backing file once. Later writes change 4 KiB pages in RAM.
Reads prefer private pages. A partial write preserves surrounding bytes.
Discard and zero operations shadow the old bytes with zeros. A request
that exceeds the cap fails and latches an error until rewind. No write
can spill into the backing file.

Rewind exchanges the map for an empty one. A worker frees retired pages
with a bounded backlog. Unmark keeps the map for the rest of the
attachment and refuses a second mark. **Flush is a no-op once marked,
including after unmark.** The [database test](../evidence/phase-3/logs/disk-smoke.log)
checks rollback and continued use. Disconnect loses the private writes.

The [ordinary disk control](../evidence/phase-4/logs/ordinary-resume.log)
checks a refusal. The VMM looks for scratch support in the normal block
configuration before freezing RAM. The guest resumes if support is missing.
Once the VMM starts sending the mark order, a lost reply leaves it parked.

## A guest that asks to return

The [notebook](notebook.md) keeps the next job outside the rewind. The
guest rings a port and waits for an epoch change. The coordinator parks
the processors, restores the mark and asks the host for a new job while
the processors are still parked. The host checks the previous record,
writes the new job and publishes its epoch last.

A fall wakes the same coordinator. The latched reason survives until
the coordinator reads it. In the [recovery sequence](../evidence/phase-4/logs/notebook.log#L3387-L3439),
the host reports the panic, keeps its console text and receives a valid
result from the very next job.

## Retaining frequently written pages

New marks [default to hot pages](https://github.com/hicksonhaziel/virtax/blob/a124be43ed527ef82bfc73d491628013defcab97/worker/vmm/src/vm/rewind/hot.rs)
in builds with the rewind feature. [The driver](../evidence/phase-5/logs/default.log)
leaves this setting alone for 10,000 jobs. A caller with a mutable mark
can select `Policy::All` or `Policy::Runs` through `Mark::set_policy`.
Changing the policy clears the history.

A mark keeps the original bytes and a [history](https://github.com/hicksonhaziel/virtax/blob/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b/worker/vmm/src/vm/rewind/hot.rs)
of private pages. One byte per page tracks the last eight returns. A
page held on at least three qualifies. If too many qualify, the most
frequent win, with lower addresses breaking ties. The limit rounds the
current private count up to a power of two, capped at one eighth of
RAM and 32,768 pages. A cap below what a test writes makes it fault the
rest again [on every return](../evidence/phase-6/README.md#a-higher-limit-for-hot-pages).

A retained page stays private even when the next job never writes it.
A rotating sample releases up to one sixty-fourth of the candidates,
rounded up, on each return. A single remaining page is sampled once in
64 returns. A released page must fault again to rejoin the set. The
counts approximate writes. They cannot distinguish an unchanged private
copy from a fresh write.

While devices and processors are stopped, the VMM copies marked bytes
over retained pages and releases the intervening ranges. A short release
stops the restore. [The verifier](https://github.com/hicksonhaziel/virtax/blob/e41d7bd03d1c6707a2cc5eddebea8e086fb90b9b/worker/vmm/src/vm/rewind/prove.rs)
lists the layer again and requires exactly the selected pages and bytes.
After processor restore the only permitted additions are unchanged
clock pages. A forced translation flush covers the restored page tables.
The [negative controls](../evidence/phase-5/logs/build.log) exercise
the byte and ownership checks.
