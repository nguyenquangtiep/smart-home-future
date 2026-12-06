"""Admission and queue limits, close reasons and admission errors (LLD P0-08 §6).

Transport-neutral: the hub never sends close frames. ``CLOSE_CODES`` tells the S2-04 transport
which WebSocket close code corresponds to each reason.
"""

from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Literal

MAX_SEQ = 9_007_199_254_740_991  # largest integer a JavaScript client can hold exactly

# Hard projection capacity (F5), equal to the SnapshotData contract limits. These bound the
# runtime projection only; durable retention and business command rules are separate.
PROJECTION_MAX_DEVICES = 200
PROJECTION_MAX_ACTIVE_COMMANDS = 500
PROJECTION_MAX_ALERTS = 128  # 127 specific alerts + ALERT_LIMIT, enforced by AlertBook


@dataclass(frozen=True)
class RealtimeLimits:
    """Initial pilot limits accepted with ADR 0007 / D5. Every limit is hard; 0 never means
    unlimited."""

    max_connections: int = 64
    max_connections_per_home: int = 32
    max_connections_per_session: int = 4
    queue_events: int = 128
    queue_bytes: int = 262_144
    event_max_bytes: int = 65_536
    snapshot_max_bytes: int = 1_048_576

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{field.name} must be a positive integer")
        if not (
            self.max_connections_per_session
            <= self.max_connections_per_home
            <= self.max_connections
        ):
            raise ValueError("per-session <= per-home <= total connections required")
        if self.queue_bytes < self.event_max_bytes:
            raise ValueError("queue_bytes must hold at least one maximum-size event")
        if self.snapshot_max_bytes < self.event_max_bytes:
            raise ValueError("snapshot_max_bytes must not be smaller than event_max_bytes")


class CloseReason(StrEnum):
    """Why a subscription stopped. Stable machine codes; never carry exception text."""

    RESYNC_REQUIRED = "RESYNC_REQUIRED"  # queue overflow: events were lost for this subscriber
    SNAPSHOT_LIMIT = "SNAPSHOT_LIMIT"
    STREAM_RESET = "STREAM_RESET"  # projection invalidated; a fresh snapshot is required
    SHUTDOWN = "SHUTDOWN"
    DETACHED = "DETACHED"  # the transport released the subscription normally
    # Set by the S2-03 authorization layer, never by the hub itself.
    AUTH_REVOKED = "AUTH_REVOKED"  # session/membership/role no longer valid
    AUTH_UNAVAILABLE = "AUTH_UNAVAILABLE"  # authorization could not be confirmed in time


CLOSE_CODES: dict[CloseReason, int] = {
    CloseReason.RESYNC_REQUIRED: 1013,
    CloseReason.SNAPSHOT_LIMIT: 1013,
    CloseReason.STREAM_RESET: 1012,
    CloseReason.SHUTDOWN: 1001,
    CloseReason.DETACHED: 1000,
    CloseReason.AUTH_REVOKED: 4401,
    CloseReason.AUTH_UNAVAILABLE: 1011,
}

AdmissionReason = Literal[
    "GLOBAL_LIMIT",
    "HOME_LIMIT",
    "SESSION_LIMIT",
    "UNKNOWN_HOME",
    "PROJECTION_UNAVAILABLE",
    "SNAPSHOT_LIMIT",
    "SHUTDOWN",
]


class AdmissionError(Exception):
    """attach() refused; nothing was registered and no quota is held."""

    def __init__(self, reason: AdmissionReason) -> None:
        super().__init__(reason)
        self.reason: AdmissionReason = reason


class SubscriptionClosedError(Exception):
    """The subscription is closed; the transport must close the connection with ``reason``."""

    def __init__(self, reason: CloseReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


class ProjectionIntegrityError(Exception):
    """A captured event violated home/device/command ownership. The stream was invalidated."""


class ProjectionCapacityError(Exception):
    """Authoritative state exceeds the projection capacity. Nothing is truncated: the home
    fails closed (PROJECTION_CAPACITY) until the state is back within limits."""
