# Restore queues while the processors are parked

## Context

Virtax normally restores into a new machine. In a running machine,
quiescing a transport already saves its latest queue positions in
`held`. These belong to the execution we want to discard. A backend
can write to guest memory as soon as it starts.

## Decision

[Stage the marked transport](https://github.com/hicksonhaziel/virtax/blob/ec9ddf2d33091091e7a2fd5250215bfc45930406/worker/vmm/src/vm/virtio/mod.rs#L1026-L1134)
on the existing device. Clear the lost and unjoined flags. Replace the
last pause's positions with the mark's positions. Keep the backend
stopped through the interrupt, processor, RAM and clock checks. Thaw once.

Require a completed direct disk read after taking the mark. The
[original test](../../evidence/phase-2/logs/trial-held.log) let an omitted
replacement pass. Its delay left the queue unchanged. With a completed
read the [same omission](../../evidence/phase-2/logs/held.log) leaves
a different position. Changing [one queue index](../../evidence/phase-2/logs/queue.log)
also fails the readback.

## Consequences

The [load test](../../evidence/phase-2/logs/load.log) checks a read-only
disk. Both ends of each socket live in guest RAM. The VMM checks the
staged transport through the device's save path before activation.
A guest read after each return checks that the backend actually works.
Neither test establishes that an external peer or a disk write rolls back.
