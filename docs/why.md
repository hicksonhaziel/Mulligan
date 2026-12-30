# Reproducing a failure

[why](../pytest-mulligan/mulligan/why.py) takes a victim, its ordered
predecessors and a trial function. Each trial must start from an
independent copy of the same state. It runs the prefix with no reset
inside it, then returns whether the victim failed. A broken engine must
raise an error. The command wrapper reports a pytest verdict as data
and exits successfully even for a failing test. `trial_verdict` requires
a completed command, the requested node ID and an explicit pass, failure
or setup/teardown error. A timeout, crash, parked machine or scratch
limit aborts the search. A skipped victim has no verdict.

First try the victim alone twenty times. A mixture points to timing.
Consistent failures need no predecessor. If the full prefix passes,
report that the failure did not reproduce.

Try both halves at once. If either still triggers the failure, continue
with that half. Otherwise remove chunks of the prefix, increasing the
granularity until removing any one remaining test stops the failure.
This is the complement step of delta debugging. It preserves order and
can find a locally minimal group. Another group may be smaller.

Require five failing trials with the proposed prefix and five passing
ones without it. Withhold the names if any confirmation disagrees.
The [tests](../pytest-mulligan/tests/test_why.py) use a simulated engine.
They include a pair in opposite halves and disable the complement step
to check that the test detects the missing reduction.

On a [whole shuffled Tortoise ORM order](../evidence/phase-6/README.md#the-whole-tortoise-orm-suite)
the search reduced 2,099 earlier tests to a pair in 55 trials.

Run from `pytest-mulligan` with `python -m pytest tests/test_why.py -s`.

See also [what can be measured and put back](changes.md) inside a trial.
