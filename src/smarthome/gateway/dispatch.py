"""Adapters call mark_dispatched immediately before external transmission, after preparation.

Calling send or waiting for readiness is not proof of transmission. Legacy simulator test
adapters may use the controlled send entry; real evidence requires this explicit boundary.
"""

from collections.abc import Callable
from contextvars import ContextVar

dispatch_boundary: ContextVar[Callable[[], None] | None] = ContextVar(
    "dispatch_boundary", default=None
)


def mark_dispatched() -> None:
    callback = dispatch_boundary.get()
    if callback is not None:
        callback()
