"""S2-09 F25/F26 lifecycle: owned settlement, abandoned commands and storage failures.

Synthetic gateway with barriers; no network, no device. Each test names the failure it reproduces.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from ha_home import DEVICES, GW, HOME, all_devices, at, home, members, profile, registry

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService, StoreUnavailableError
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import GatewayError, StateReport
from smarthome.gateway.dispatch import mark_dispatched, may_transmit
from smarthome.persistence.memory import MemoryCommandStore

LIGHT = DEVICES["light"]
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
ON = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=True)
TRUSTED = registry(profile(LIGHT))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


class ScriptedGateway:
    """Records each transmission at its boundary; the ACK is a context id."""

    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def __init__(self) -> None:
        self.listeners: list = []
        self.sent: list = []

    def subscribe(self, listener) -> None:
        self.listeners.append(listener)

    def admission_block(self, device, kind):
        return None

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(5)
        self.sent.append((device.id, kind, value))
        return "ctx-acked"


async def epoch_ready(control: ControlService) -> None:
    await control.on_report(
        StateReport(
            device_id=LIGHT.id,
            connectivity=Connectivity.ONLINE,
            connectivity_at=at(0),
            source=Source.REPORTED,
            observed_at=at(0),
            evidence=EvidenceQuality.UNTRUSTED,
            epoch=1,
        ),
        gateway_id=GW,
    )


class GatedStore(MemoryCommandStore):
    """Blocks the first save of a chosen status until ``release`` is set; can fail a status."""

    def __init__(self) -> None:
        super().__init__()
        self.block_status: CommandStatus | None = None
        self.fail_status: CommandStatus | None = None
        self.reached = asyncio.Event()
        self.release = asyncio.Event()
        self.audit_block: str | None = None
        self.audit_reached = asyncio.Event()
        self.records: dict = {}

    async def save(self, record, expected=None):
        self.records[record.id] = record
        if record.status is self.block_status:
            self.block_status = None
            self.reached.set()
            await self.release.wait()
        if record.status is self.fail_status:
            raise OSError("disk unavailable")
        await super().save(record, expected)

    async def append_audit(self, event):
        if self.audit_block is not None and event.action == self.audit_block:
            self.audit_block = None
            self.audit_reached.set()
            await self.release.wait()
        await super().append_audit(event)


def caller_id(store: GatedStore) -> str:
    """The only command this test submitted."""
    return next(iter(store.records))


def build(gateway, store) -> ControlService:
    devices = all_devices()
    return ControlService(
        [home()],
        members(),
        devices,
        {GW: gateway},
        store=store,
        dispatch_timeout_s=0.1,
        verify_timeout_s=0.1,
        reliability_profiles=TRUSTED.approved(devices),
    )


def test_cancellation_during_the_dispatched_write_still_expires_the_reservation() -> None:
    """F26 reproduction: the DISPATCHED write is cancelled with the caller. The verification timer
    must still run, so the command ends TIMED_OUT and releases its capability reservation."""

    async def body() -> None:
        gateway, store = ScriptedGateway(), GatedStore()
        store.block_status = CommandStatus.DISPATCHED
        control = build(gateway, store)
        await epoch_ready(control)
        caller = asyncio.ensure_future(control.submit(OWNER, ON))
        await store.reached.wait()
        caller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await caller
        store.release.set()
        await asyncio.sleep(0.5)
        assert control._pending == {}  # reservation released by the owned verification path
        assert store.records[caller_id(store)].status is CommandStatus.TIMED_OUT

    run(body)


def test_cancellation_during_the_dispatched_audit_still_expires_the_reservation() -> None:
    async def body() -> None:
        gateway, store = ScriptedGateway(), GatedStore()
        store.audit_block = "command.dispatched"
        control = build(gateway, store)
        await epoch_ready(control)
        caller = asyncio.ensure_future(control.submit(OWNER, ON))
        await store.audit_reached.wait()
        caller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await caller
        store.release.set()
        await asyncio.sleep(0.5)
        assert control._pending == {}
        assert store.records[caller_id(store)].status is CommandStatus.TIMED_OUT

    run(body)


def test_abandoned_command_waiting_before_the_boundary_is_never_transmitted() -> None:
    """F25 reproduction: the caller is cancelled while the send still waits before its boundary.
    The shielded send continues, but the transmission gate must refuse it."""

    async def body() -> None:
        gateway, store = ScriptedGateway(), GatedStore()
        barrier = asyncio.Event()
        refused: list[bool] = []

        original_send = gateway.send

        async def send_waiting_before_boundary(device, kind, value, correlation_id):
            await barrier.wait()  # e.g. waiting for the send lock
            refused.append(may_transmit())
            if not may_transmit():
                raise GatewayError("HA_TRANSMISSION_REFUSED")
            return await original_send(device, kind, value, correlation_id)

        gateway.send = send_waiting_before_boundary  # type: ignore[method-assign]
        control = build(gateway, store)
        await epoch_ready(control)
        caller = asyncio.ensure_future(control.submit(OWNER, ON))
        await asyncio.sleep(0.02)
        caller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await caller
        barrier.set()
        await asyncio.sleep(0.1)
        assert refused == [False]
        assert gateway.sent == []  # the abandoned command never reached the device
        assert control._pending == {}

    run(body)


def test_database_failure_before_dispatch_sends_nothing() -> None:
    async def body() -> None:
        gateway, store = ScriptedGateway(), GatedStore()
        store.fail_status = CommandStatus.DISPATCHING
        control = build(gateway, store)
        await epoch_ready(control)
        try:
            await control.submit(OWNER, ON)
            raised = False
        except StoreUnavailableError:
            raised = True
        assert raised
        assert gateway.sent == []
        assert control._pending == {}

    run(body)


def test_database_failure_after_dispatch_keeps_the_in_memory_verification_window() -> None:
    async def body() -> None:
        gateway, store = ScriptedGateway(), GatedStore()
        store.fail_status = CommandStatus.DISPATCHED
        control = build(gateway, store)
        await epoch_ready(control)
        await control.submit(OWNER, ON)
        await asyncio.sleep(0.5)
        assert gateway.sent and len(gateway.sent) == 1  # one transmission only
        assert control._pending == {}  # the in-memory deadline still closed the command

    run(body)


class RaisingBeforeBoundaryGateway(ScriptedGateway):
    """A correlation-requiring gateway that defects before it opens the boundary (no frame)."""

    async def send(self, device, kind, value, correlation_id):
        raise RuntimeError("defect before the boundary")


def test_failure_before_the_boundary_is_a_definite_non_transmission() -> None:
    """F26 classification: no boundary means no frame, so the command is FAILED with a fixed code
    and does not wait for evidence that can never come."""

    async def body() -> None:
        gateway, store = RaisingBeforeBoundaryGateway(), GatedStore()
        control = build(gateway, store)
        await epoch_ready(control)
        await control.submit(OWNER, ON)
        await asyncio.sleep(0.05)
        final = next(r for r in store.records.values() if r.capability is K.ON_OFF)
        assert final.status is CommandStatus.FAILED
        assert [r.code for r in final.reasons] == ["GATEWAY_ERROR_BEFORE_TRANSMISSION"]
        assert control._pending == {}

    run(body)


class SilentGateway(ScriptedGateway):
    """Crosses the boundary, then never acknowledges within the dispatch deadline."""

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(5)
        self.sent.append((device.id, kind, value))
        await asyncio.sleep(1.0)
        return "ctx-late"


def test_ack_timeout_keeps_its_own_reason_and_is_not_a_generic_defect() -> None:
    async def body() -> None:
        gateway, store = SilentGateway(), GatedStore()
        control = build(gateway, store)
        await epoch_ready(control)
        await control.submit(OWNER, ON)
        record = next(r for r in store.records.values() if r.capability is K.ON_OFF)
        assert "GATEWAY_ACK_TIMEOUT" in [r.code for r in record.reasons]
        assert "GATEWAY_SEND_DEFECT" not in str(record.reasons)
        assert len(gateway.sent) == 1  # no resend after the timeout

    run(body)


class DefectAfterBoundaryGateway(ScriptedGateway):
    """Opens the boundary (the frame may be on the wire), then the adapter defects."""

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(5)
        self.sent.append((device.id, kind, value))
        raise RuntimeError("adapter defect after the boundary")


def test_defect_after_the_boundary_is_an_unknown_outcome_not_a_failure() -> None:
    """F26: after the boundary the transmission may have begun. The command must not be declared
    FAILED. It ends by evidence or the verification deadline, with one transmission only."""

    async def body() -> None:
        gateway, store = DefectAfterBoundaryGateway(), GatedStore()
        control = build(gateway, store)
        await epoch_ready(control)
        await control.submit(OWNER, ON)
        await asyncio.sleep(0.5)
        record = next(r for r in store.records.values() if r.capability is K.ON_OFF)
        assert record.status is CommandStatus.TIMED_OUT
        codes = [r.code for r in record.reasons]
        assert "GATEWAY_OUTCOME_UNKNOWN" in codes and "NOT_VERIFIED" in codes
        assert "GATEWAY_ERROR_BEFORE_TRANSMISSION" not in codes
        assert len(gateway.sent) == 1 and control._pending == {}

    run(body)
