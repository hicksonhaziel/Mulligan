"""Mark a running virtax machine, and take it back to that instant.

The names below load on first use. The pytest plugin runs inside the
guest, where importing the client would change what tests see loaded.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mulligan.client import Machine, Mark
    from mulligan.engine import Engine, Reply
    from mulligan.errors import MachineLost, MulliganError, TrialError
    from mulligan.suite import Suite, Triage
    from mulligan.why import Finding

__all__ = [
    "Engine",
    "Finding",
    "Machine",
    "MachineLost",
    "Mark",
    "MulliganError",
    "Reply",
    "Suite",
    "Triage",
    "TrialError",
]

_HOME = {
    "Engine": "engine",
    "Finding": "why",
    "Machine": "client",
    "MachineLost": "errors",
    "Mark": "client",
    "MulliganError": "errors",
    "Reply": "engine",
    "Suite": "suite",
    "Triage": "suite",
    "TrialError": "errors",
}


def __getattr__(name: str) -> Any:
    if name not in _HOME:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(f"{__name__}.{_HOME[name]}"), name)
