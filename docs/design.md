# Rewinding a running machine

A mark identifies a point in a machine's execution. An in-place rewind
requires a consistent view of RAM, the processor and every device that can
change memory. This diagram shows the ordering constraint.

```mermaid
flowchart LR
    A[Running guest] --> B[Park CPUs and settle I/O]
    B --> C[Quiesce device writers]
    C --> D{Operation}
    D -->|Mark| E[Save state and freeze RAM]
    D -->|Rewind| F[Validate the memory layer]
    F --> G[Release changes and verify RAM]
    G --> H[Restore CPU and clock state]
    E --> A
    H --> A
    F -->|Stale| I[Stay parked]
    G -->|Error| I
    H -->|Error| I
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
