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
