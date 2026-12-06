"""Per-home projection: the current public view one home's subscribers share.

It holds only current state, never history: device views, non-terminal commands (including
``awaiting_confirmation``), active alerts, the configuration version, the stream ID and the
sequence cursor. Every value is an immutable public DTO, so a snapshot can share them safely.

``apply_*`` validates ownership, mutates and returns the public events to publish, in order.
An identical update produces no event. A terminal command leaves the projection but its final
update is still returned for delivery.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from smarthome.control.commands import TERMINAL
from smarthome.realtime.alerts import AlertBook, command_conditions, device_conditions
from smarthome.realtime.contracts import (
    AlertData,
    AlertSummary,
    CommandData,
    CommandSummary,
    DeviceData,
    DeviceView,
    SnapshotData,
)
from smarthome.realtime.limits import (
    PROJECTION_MAX_ACTIVE_COMMANDS,
    PROJECTION_MAX_DEVICES,
    ProjectionCapacityError,
    ProjectionIntegrityError,
)

EventType = Literal["device.view", "command.updated", "safety.alert"]
PublicEvent = tuple[EventType, DeviceData | CommandData | AlertData]


class HomeProjection:
    """Hard capacity is checked at mutation time, not only when a snapshot is built (F5)."""

    def __init__(
        self,
        home_id: str,
        config_version: int,
        stream_id: UUID,
        device_ids: frozenset[str],
        alerts: AlertBook | None = None,
    ) -> None:
        if len(device_ids) > PROJECTION_MAX_DEVICES:
            raise ProjectionCapacityError("device capacity exceeded")
        self.home_id = home_id
        self.config_version = config_version
        self.stream_id = stream_id
        self.device_ids = device_ids
        self.seq = 0
        self.devices: dict[str, DeviceView] = {}
        self.commands: dict[str, CommandSummary] = {}
        self.alerts = alerts or AlertBook()

    # ---- ownership -----------------------------------------------------------------------

    def _owned_device(self, device_id: str | None) -> None:
        if device_id is not None and device_id not in self.device_ids:
            raise ProjectionIntegrityError("device does not belong to this home")

    # ---- mutation ------------------------------------------------------------------------

    def apply_device(self, view: DeviceView, at: datetime) -> list[PublicEvent]:
        self._owned_device(view.id)
        current = self.devices.get(view.id)
        if current == view:
            return []
        if current is None and len(self.devices) >= PROJECTION_MAX_DEVICES:
            raise ProjectionCapacityError("device capacity exceeded")
        self.devices[view.id] = view
        events: list[PublicEvent] = [("device.view", DeviceData(device=view))]
        for alert in device_conditions(view, at):
            events.extend(self._alert_events(alert))
        return events

    def apply_command(self, command: CommandSummary, at: datetime) -> list[PublicEvent]:
        self._owned_device(command.device_id)
        current = self.commands.get(command.id)
        if current is not None and current.device_id != command.device_id:
            raise ProjectionIntegrityError("command changed device")
        if command.status in TERMINAL:
            self.commands.pop(command.id, None)
        elif current == command:
            return []
        else:
            if current is None and len(self.commands) >= PROJECTION_MAX_ACTIVE_COMMANDS:
                raise ProjectionCapacityError("active command capacity exceeded")
            self.commands[command.id] = command
        events: list[PublicEvent] = [("command.updated", CommandData(command=command))]
        for alert in command_conditions(command, at):
            events.extend(self._alert_events(alert))
        return events

    def apply_alert(self, alert: AlertSummary) -> list[PublicEvent]:
        self._owned_device(alert.device_id)
        if alert.command_id is not None and alert.command_id not in self.commands:
            raise ProjectionIntegrityError("alert references a command outside this home")
        return self._alert_events(alert)

    def _alert_events(self, alert: AlertSummary) -> list[PublicEvent]:
        return [("safety.alert", AlertData(alert=a)) for a in self.alerts.apply(alert)]

    # ---- reads ---------------------------------------------------------------------------

    def snapshot_data(self, generated_at: datetime) -> SnapshotData:
        """Immutable snapshot at the current cursor. Raises ValueError past the count limits."""
        return SnapshotData(
            config_version=self.config_version,
            generated_at=generated_at,
            devices=tuple(self.devices.values()),
            active_commands=tuple(self.commands.values()),
            alerts=self.alerts.active(),
        )
