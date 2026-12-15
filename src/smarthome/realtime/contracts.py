"""Strict immutable public DTOs; nested collections are tuples, never mutable model aliases."""

from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StrictBool,
    StrictStr,
    field_validator,
)

from smarthome.control.commands import CommandStatus, Verification
from smarthome.domain.capabilities import CapabilityKind, is_guest_private
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Connectivity, DisplayStatus, Source

Value = StrictBool | FiniteFloat | StrictStr
Identifier = Annotated[str, Field(min_length=1, max_length=128)]


class PublicModel(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", allow_inf_nan=False)

    @field_validator("*", mode="after")
    @classmethod
    def utc_only(cls, value):
        if isinstance(value, datetime) and (
            value.tzinfo is None or value.utcoffset() != timedelta(0)
        ):
            raise ValueError("UTC timezone required")
        return value


class Placement(PublicModel):
    room_id: Identifier
    position: tuple[FiniteFloat, FiniteFloat, FiniteFloat]
    rotation_y_deg: FiniteFloat


class CapabilityView(PublicModel):
    kind: CapabilityKind
    status: DisplayStatus
    value: Value | None
    source: Source | None
    observed_at: datetime | None
    pending_value: Value | None
    pending_command_id: Identifier | None
    evidence: EvidenceQuality | None = None
    quality_reason: (
        Literal["UNTRUSTED_REPORT", "ASSUMED_REPORT", "INVALID_REPORT", "UNSUPPORTED_MAPPING"]
        | None
    ) = None


class DeviceView(PublicModel):
    id: Identifier
    name: str
    type: str
    room_id: Identifier
    manufacturer: str
    model: str
    gateway: Identifier
    placement: Placement | None
    connectivity: Connectivity
    last_seen: datetime | None
    capabilities: Annotated[tuple[CapabilityView, ...], Field(max_length=32)]


def has_private_reading(view: DeviceView) -> bool:
    """Door-lock or occupancy reading: hidden from guests (GUEST_PRIVATE_KINDS)."""
    return any(is_guest_private(cap.kind) for cap in view.capabilities)


def guest_device_view(view: DeviceView) -> DeviceView:
    """Guest representation of a realtime device view; same rule as domain.state.guest_view."""
    if not has_private_reading(view):
        return view
    return view.model_copy(
        update={
            "capabilities": tuple(
                cap for cap in view.capabilities if not is_guest_private(cap.kind)
            ),
            "last_seen": None,
        }
    )


class CommandSummary(PublicModel):
    id: Identifier
    device_id: Identifier
    capability: CapabilityKind
    value: Value
    status: CommandStatus
    created_at: datetime
    updated_at: datetime
    reasons: Annotated[
        tuple[Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]*$")], ...], Field(max_length=16)
    ]
    verification: Verification | None
    verified_value: Value | None
    confirmation_expires_at: datetime | None


class AlertSummary(PublicModel):
    id: Identifier
    code: Literal[
        "GATEWAY_OFFLINE",
        "DEVICE_UNAVAILABLE",
        "STATE_UNVERIFIABLE",
        "COMMAND_UNVERIFIED",
        "STORAGE_DEGRADED",
        "ALERT_LIMIT",
    ]
    severity: Literal["warning", "critical"]
    state: Literal["active", "resolved"]
    occurred_at: datetime
    device_id: Identifier | None = None
    command_id: Identifier | None = None


class SnapshotData(PublicModel):
    config_version: Annotated[int, Field(ge=1)]
    generated_at: datetime
    devices: Annotated[tuple[DeviceView, ...], Field(max_length=200)]
    active_commands: Annotated[tuple[CommandSummary, ...], Field(max_length=500)]
    alerts: Annotated[tuple[AlertSummary, ...], Field(max_length=128)]


class DeviceData(PublicModel):
    device: DeviceView


class CommandData(PublicModel):
    command: CommandSummary


class AlertData(PublicModel):
    alert: AlertSummary


class Envelope(PublicModel):
    schema_version: Literal[1]
    home_id: Identifier
    stream_id: UUID
    seq: Annotated[int, Field(ge=0, le=9007199254740991)]
    emitted_at: datetime

    @field_validator("schema_version", mode="before")
    @classmethod
    def strict_version(cls, value):
        if type(value) is not int or value != 1:
            raise ValueError("schema_version must be integer 1")
        return value


class Snapshot(Envelope):
    type: Literal["snapshot"]
    data: SnapshotData


class DeviceEvent(Envelope):
    type: Literal["device.view"]
    data: DeviceData


class CommandEvent(Envelope):
    type: Literal["command.updated"]
    data: CommandData


class SafetyEvent(Envelope):
    type: Literal["safety.alert"]
    data: AlertData
