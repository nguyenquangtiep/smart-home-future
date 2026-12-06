"""Bounded public safety-alert lifecycle (LLD P0-08 §2.5).

At most ``capacity`` (127) specific alerts are active, plus one aggregate ``ALERT_LIMIT``; the
snapshot therefore never exceeds 128. Raising an alert that is already active is deduplicated
(no new event). Resolving sends the same ID once with ``state=resolved`` and removes it.

``ALERT_LIMIT`` means "some alert could not be tracked". It stays active until the projection is
rebuilt, because resolving it would wrongly claim nothing was missed.

Alerts are software notifications derived from observed state; they are not a certified
safety or alarm system and say nothing about physical validation.
"""

import hashlib
from datetime import datetime
from typing import Literal

from smarthome.control.commands import CommandStatus
from smarthome.domain.state import Connectivity
from smarthome.realtime.contracts import AlertSummary, CommandSummary, DeviceView

AlertCode = Literal[
    "GATEWAY_OFFLINE",
    "DEVICE_UNAVAILABLE",
    "STATE_UNVERIFIABLE",
    "COMMAND_UNVERIFIED",
    "STORAGE_DEGRADED",
    "ALERT_LIMIT",
]
ALERT_LIMIT_ID = "alert-limit"
SPECIFIC_CAPACITY = 127
# Re-derived from runtime state on every rebuild instead of being carried over. GATEWAY_OFFLINE
# joined in S2-05: the gateway lifecycle state lives in ControlService, so a gateway that
# recovered while the home was not hydrated must not keep a stale active alert.
RUNTIME_DERIVED = frozenset(
    {"DEVICE_UNAVAILABLE", "STATE_UNVERIFIABLE", "STORAGE_DEGRADED", "GATEWAY_OFFLINE"}
)
_SEVERITY: dict[str, Literal["warning", "critical"]] = {
    "GATEWAY_OFFLINE": "warning",
    "DEVICE_UNAVAILABLE": "warning",
    "STATE_UNVERIFIABLE": "warning",
    "COMMAND_UNVERIFIED": "warning",
    "STORAGE_DEGRADED": "critical",
    "ALERT_LIMIT": "warning",
}
_UNVERIFIED = frozenset({CommandStatus.TIMED_OUT, CommandStatus.INTERRUPTED})


def alert_id(code: str, *parts: str) -> str:
    """Stable ID for one alert condition. Readable when short, a digest otherwise."""
    readable = "-".join([code.lower().replace("_", "-"), *parts])
    if len(readable) <= 128:
        return readable
    digest = hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:32]
    return f"{code.lower().replace('_', '-')}-{digest}"


def make_alert(
    code: AlertCode,
    at: datetime,
    key: tuple[str, ...],
    *,
    active: bool = True,
    device_id: str | None = None,
    command_id: str | None = None,
) -> AlertSummary:
    return AlertSummary(
        id=alert_id(code, *key),
        code=code,
        severity=_SEVERITY[code],
        state="active" if active else "resolved",
        occurred_at=at,
        device_id=device_id,
        command_id=command_id,
    )


def device_conditions(view: DeviceView, at: datetime) -> list[AlertSummary]:
    """Desired state (active or resolved) of every device-derived alert for this view."""
    unverifiable = any(cap.quality_reason is not None for cap in view.capabilities)
    return [
        make_alert(
            "DEVICE_UNAVAILABLE",
            at,
            (view.id,),
            active=view.connectivity is Connectivity.OFFLINE,
            device_id=view.id,
        ),
        make_alert("STATE_UNVERIFIABLE", at, (view.id,), active=unverifiable, device_id=view.id),
    ]


def command_conditions(command: CommandSummary, at: datetime) -> list[AlertSummary]:
    """A timed-out or interrupted command raises COMMAND_UNVERIFIED for its capability; a later
    verified success on the same capability resolves it."""
    key = (command.device_id, command.capability.value)
    if command.status in _UNVERIFIED:
        return [
            make_alert(
                "COMMAND_UNVERIFIED",
                at,
                key,
                device_id=command.device_id,
                command_id=command.id,
            )
        ]
    if command.status is CommandStatus.SUCCEEDED:
        return [make_alert("COMMAND_UNVERIFIED", at, key, active=False)]
    return []


class AlertBook:
    def __init__(self, capacity: int = SPECIFIC_CAPACITY) -> None:
        if type(capacity) is not int or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self.capacity = capacity
        self._active: dict[str, AlertSummary] = {}
        self._limit: AlertSummary | None = None

    def apply(self, alert: AlertSummary) -> list[AlertSummary]:
        """Return the public alert events this desired state produces (possibly none)."""
        if alert.code == "ALERT_LIMIT" or alert.id == ALERT_LIMIT_ID:
            raise ValueError("ALERT_LIMIT is managed by the alert book")
        if alert.state == "resolved":
            current = self._active.pop(alert.id, None)
            if current is None:
                return []  # never active, or untracked after ALERT_LIMIT: nothing to resolve
            resolved = {"state": "resolved", "occurred_at": alert.occurred_at}
            return [current.model_copy(update=resolved)]
        if alert.id in self._active:
            return []  # deduplicated
        if len(self._active) >= self.capacity:
            if self._limit is not None:
                return []
            self._limit = make_alert("ALERT_LIMIT", alert.occurred_at, ())  # id: alert-limit
            return [self._limit]
        self._active[alert.id] = alert
        return [alert]

    def active(self) -> tuple[AlertSummary, ...]:
        alerts = tuple(self._active.values())
        return alerts + ((self._limit,) if self._limit is not None else ())

    def carry_over(self) -> "AlertBook":
        """New book for a rebuilt projection: keeps alerts that cannot be re-derived from
        runtime state; runtime-derived ones are recomputed by the caller."""
        book = AlertBook(self.capacity)
        for alert in self._active.values():
            if alert.code not in RUNTIME_DERIVED:
                book._active[alert.id] = alert
        return book
