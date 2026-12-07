"""S2-09 F26: every accepted command has a bounded settlement path.

Cancellation of the HTTP caller must neither leave a DISPATCHING row or a capability reservation
behind, nor treat a possibly delivered command as a proven failure, nor let a late acknowledgement
reopen a command that already ended. A synthetic gateway with barriers drives each case; no
network and no device are involved.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from ha_home import DEVICES, GW, HOME, all_devices, at, home, members, profile, registry

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import GatewayOutcomeUnknown, StateReport
from smarthome.gateway.dispatch import mark_dispatched
from smarthome.persistence.memory import MemoryCommandStore

LIGHT = DEVICES["light"]
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
ON = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=True)
TRUSTED = registry(profile(LIGHT))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


class RecordingStore(MemoryCommandStore):
    """Records every status written; can block the in-flight (DISPATCHING) write."""

    def __init__(self) -> None:
        super().__init__()
        self.statuses: list[CommandStatus] = []
        self.records: dict = {}
        self.dispatching_reached = asyncio.Event()
        self.hold_dispatching = False
        self.release = asyncio.Event()

    async def save(self, record, expected=None):
        self.statuses.append(record.status)
        self.records[record.id] = record
        if record.status is CommandStatus.DISPATCHING:
            self.dispatching_reached.set()
            if self.hold_dispatching:
                await self.release.wait()
        await super().save(record, expected)


class ScriptedGateway:
    """Records each transmission; ``behavior`` decides what the call does after the boundary."""

    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def __init__(self) -> None:
        self.listeners: list = []
        self.sent: list = []
        self.reached_send = asyncio.Event()
        self.release = asyncio.Event()
        self.outcome: Callable[[], str | None] = lambda: "ctx-late"
        self.hold = False

    def subscribe(self, listener) -> None:
        self.listeners.append(listener)

    def admission_block(self, device, kind):
        return None

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(5)  # the explicit boundary: transmission is considered begun here
        self.sent.append((device.id, kind, value))
        self.reached_send.set()
        if self.hold:
            await self.release.wait()
        return self.outcome()


def build(gateway: ScriptedGateway, store: RecordingStore | None = None) -> ControlService:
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


def test_cancellation_during_the_in_flight_write_sends_nothing_and_settles_the_row() -> None:
    async def body() -> None:
        gateway, store = ScriptedGateway(), RecordingStore()
        store.hold_dispatching = True
        control = build(gateway, store)
        await epoch_ready(control)
        caller = asyncio.ensure_future(control.submit(OWNER, ON))
        await store.dispatching_reached.wait()  # caller is inside the DISPATCHING write
        caller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await caller
        store.release.set()
        await asyncio.sleep(0.05)
        assert gateway.sent == []  # cancelled before any transmission task existed
        assert control._pending == {}  # no capability reservation left behind
        assert store.statuses[-1] is CommandStatus.REJECTED

    run(body)


def test_unknown_outcome_after_caller_cancellation_still_ends_by_evidence_or_deadline() -> None:
    async def body() -> None:
        gateway = ScriptedGateway()
        gateway.hold = True
        gateway.outcome = lambda: (_ for _ in ()).throw(GatewayOutcomeUnknown("HA_ACK_TIMEOUT"))
        store = RecordingStore()
        control = build(gateway, store)
        await epoch_ready(control)
        caller = asyncio.ensure_future(control.submit(OWNER, ON))
        await gateway.reached_send.wait()  # transmission may have begun
        caller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await caller
        gateway.release.set()  # the transport call now ends with an unknown outcome
        (record_id,) = store.records.keys()
        final = await control.wait_until_terminal(record_id, 2.0)
        assert final.status is CommandStatus.TIMED_OUT  # unverified, never FAILED
        assert "GATEWAY_OUTCOME_UNKNOWN" in [r.code for r in final.reasons]
        assert len(gateway.sent) == 1  # never resent
        assert control._pending == {}  # the reservation is released when the window closes

    run(body)


def test_late_acknowledgement_cannot_reopen_a_command_that_already_timed_out() -> None:
    async def body() -> None:
        gateway = ScriptedGateway()
        gateway.hold = True
        gateway.outcome = lambda: "ctx-late"
        store = RecordingStore()
        control = build(gateway, store)
        await epoch_ready(control)
        final_record = await control.submit(OWNER, ON)  # waits for the dispatch deadline
        assert final_record.status in (CommandStatus.DISPATCHED, CommandStatus.TIMED_OUT)
        final = await control.wait_until_terminal(final_record.id, 2.0)
        assert final.status is CommandStatus.TIMED_OUT
        gateway.release.set()  # the acknowledgement finally arrives
        await asyncio.sleep(0.05)
        assert final.status is CommandStatus.TIMED_OUT  # terminal history is preserved
        assert final.correlation_id is None  # the late context does not reopen the command
        assert len(gateway.sent) == 1

    run(body)
