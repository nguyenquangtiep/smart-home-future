"""Adapters call mark_dispatched immediately before external transmission, after preparation.

Calling send or waiting for readiness is not proof of transmission. Legacy simulator test
adapters may use the controlled send entry; real evidence requires this explicit boundary.
"""

from collections.abc import Callable
from contextvars import ContextVar

dispatch_boundary: ContextVar[Callable[[int | None], None] | None] = ContextVar(
    "dispatch_boundary", default=None
)


def mark_dispatched(ingress_seq: int | None = None) -> None:
    """Open the verification window. ``ingress_seq`` is the adapter's ingress sequence at the
    moment of transmission (S2-08 F22): only frames with a higher sequence in the same epoch can
    be post-dispatch evidence. Adapters without per-frame ingress pass None."""
    callback = dispatch_boundary.get()
    if callback is not None:
        callback(ingress_seq)


transmission_gate: ContextVar[Callable[[], bool] | None] = ContextVar(
    "transmission_gate", default=None
)


def may_transmit() -> bool:
    """Eligibility of the pending command at the actual transmission point (S2-09 F25).

    ControlService installs a predicate that re-checks the command, its reservation, its
    capability generation and admission. Without an installed gate (simulator, direct adapter
    use) transmission is not restricted here; the adapter's own gates still apply."""
    gate = transmission_gate.get()
    return True if gate is None else bool(gate())
