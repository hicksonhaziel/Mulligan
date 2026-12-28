# Measure through a checked guest read

## Context

[The API](../../evidence/phase-0/data/rollback-forced.jsonl) acknowledges
a replacement before the guest returns a usable result. The worker can also
[refuse removal](../../evidence/phase-0/logs/rollback-live-error.log) while
a stop is pending.

## Decision

Start timing before the stop. Wait for it to complete, call the upstream
example, observe the replacement and read the saved value inside it. Record
the intermediate timestamps. Keep graceful and immediate stops separate.

## Consequences

The measurement includes command transport and observation delays. The
[breakdown](../benchmarks.md) exposes those costs. A VMM-only timer cannot
stand in for this measurement.
