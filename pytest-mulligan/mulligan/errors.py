"""What can go wrong between a caller and a marked machine.

Every class is a RuntimeError, so older callers keep working.
"""


class MulliganError(RuntimeError):
    """The base of every error that this package raises about a machine."""


class MachineLost(MulliganError):
    """An order failed or went unanswered. Throw the machine away.

    The guest may be halfway between two states. Nothing here retries.
    """


class TrialError(MulliganError):
    """A trial gave no usable verdict. This is never a test failure."""
