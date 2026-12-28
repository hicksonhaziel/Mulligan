# Check ownership as well as RAM contents

## Context

A guest can store a value that is already present. The module can then
hold a private copy with exactly the bytes of the frozen page. In the
[skipped-page experiment](../../evidence/phase-1/logs/page.log), release
left the first held page alone. The RAM digest still matched.

## Decision

Keep devices quiet and processors parked. After a successful whole-range
release, hash RAM through the live guest mapping. Then use
`Control::holds` to require an empty writable layer. Only then restore
the processor. Hash again to catch [register writes to memory](../../evidence/phase-1/logs/wall.log).

## Consequences

A stale private page fails the check even when a guest read cannot see it.
[An ioctl error](../../evidence/phase-1/logs/release-error.log) also stops
the operation, before any comparison. A genuine release of zero held pages
is legal. These checks cost two complete reads and a layer query. A design
that deliberately retains writable pages needs its own rule for which
pages may remain.
