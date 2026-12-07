"""Gateway contract.

``send`` returning means only "the gateway accepted the command". It is never proof that the
device changed. Proof arrives later as a ``StateReport`` delivered to subscribed listeners and
must satisfy the verification policy in ``control/execution.py``.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.models import Device
from smarthome.domain.state import Connectivity, Source


class GatewayError(Exception):
    """The gateway refused or could not deliver the command."""


class GatewayOutcomeUnknown(TimeoutError):
    """Delivery may have occurred; await evidence, never automatically resend."""


class IngressStamp(BaseModel):
    """Internal evidence receipt: when the gateway's socket received the frame behind a report.

    ``mono`` is the original monotonic ingress time (never the mapper's processing time), ``seq``
    the ingress sequence within one connection ``epoch``. Used only for verification ordering;
    never part of a public DTO (S2-08 F22).
    """

    epoch: int
    seq: int
    mono: float


class StateReport(BaseModel):
    device_id: str
    values: dict[CapabilityKind, CommandValue] = {}
    connectivity: Connectivity | None = None
    source: Source
    observed_at: datetime
    # Set when the protocol can tie this report to the command that caused it (e.g. the
    # Home Assistant context id, or the command id echoed by the device).
    correlation_id: str | None = None
    evidence: EvidenceQuality | None = None
    connectivity_at: datetime | None = None
    epoch: int = 0
    profile_revision: str | None = None
    fresh: bool | None = None
    # Capabilities this report says something about without a trusted value: the capability's
    # quality is downgraded (generic public code, e.g. INVALID_REPORT, UNSUPPORTED_MAPPING,
    # UNTRUSTED_REPORT, ASSUMED_REPORT) and its verification candidate is dropped, without
    # touching the device's other capabilities (S2-07).
    unverified: dict[CapabilityKind, str] = {}
    # Internal ingress receipt (S2-08 F22). Required for verification of a REPORTED value.
    ingress: IngressStamp | None = None


ReportListener = Callable[[StateReport], Awaitable[None]]


class DeviceGateway(Protocol):
    name: str

    async def send(
        self, device: Device, kind: CapabilityKind, value: CommandValue, correlation_id: str
    ) -> str | None:
        """Deliver a command. ``correlation_id`` is offered for adapters that can echo it.

        Returns the id the gateway will put on resulting reports (may equal
        ``correlation_id``), or None when the protocol has no correlation.
        """
        ...

    def subscribe(self, listener: ReportListener) -> None: ...
