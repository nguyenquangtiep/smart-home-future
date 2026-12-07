"""S2-08 F22-F24: evidence receipt ordering, correlation and admission for Home Assistant commands.

A synthetic HA-style gateway (``FakeHaGateway``) calls the real explicit dispatch boundary and
reports into a real ``ControlService``. Time is controlled by a mutable monotonic clock, so
"received before dispatch but processed after the ACK" is deterministic. No network, no
device, synthetic profiles in the ``test`` scope only.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from ha_home import DEVICES, GW, HOME, all_devices, at, home, members, profile, registry

from smarthome.control.commands import CommandStatus, Verification
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import IngressStamp, StateReport
from smarthome.gateway.dispatch import mark_dispatched

LIGHT = DEVICES["light"]
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
ON = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=True)
NOW = at(1000)
PROFILE_REVISION = f"p-{LIGHT.id}#1"
TRUSTED = registry(profile(LIGHT))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


class Clock:
    """Mutable monotonic clock (seconds); the test decides when each step happens."""

    def __init__(self, now: float = 10.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class FakeHaGateway:
    """Synthetic HA-style gateway: ACK after the explicit boundary, optional early report."""

    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def __init__(
        self, ack: str | None = "ctx-1", before_ack: list | None = None, ingress_seq: int = 5
    ) -> None:
        self.listeners = []
        self.sent = []
        self.ack = ack
        self.before_ack = before_ack or []
        self.ingress_seq = ingress_seq  # ingress sequence of the connection at transmission

    def subscribe(self, listener) -> None:
        self.listeners.append(listener)

    async def emit(self, report: StateReport) -> None:
        for listener in self.listeners:
            await listener(report)

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(self.ingress_seq)  # the explicit boundary: no await before this line
        self.sent.append((device.id, kind, value))
        for report in self.before_ack:
            await self.emit(report)
        return self.ack


def build(gateway: FakeHaGateway | None = None, clock: Clock | None = None):
    clock = clock or Clock()
    gw = gateway or FakeHaGateway()
    devices = all_devices()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gw},
        clock=lambda: NOW,
        monotonic=clock,
        dispatch_timeout_s=0.05,
        verify_timeout_s=0.05,
        reliability_profiles=TRUSTED.approved(devices),
    )
    return control, gw, clock


async def epoch_ready(control: ControlService) -> None:
    """The synchronization status of epoch 1 (connectivity online, no values)."""
    await control.on_report(
        StateReport(
            device_id=LIGHT.id,
            connectivity=Connectivity.ONLINE,
            connectivity_at=at(0),  # the synchronization precedes every live revision
            source=Source.REPORTED,
            observed_at=at(0),
            evidence=EvidenceQuality.UNTRUSTED,
            epoch=1,
        ),
        gateway_id=GW,
    )


def on_report(
    *,
    value: bool = True,
    ingress: IngressStamp | None,
    correlation: str | None = "ctx-1",
    revision: str | None = PROFILE_REVISION,
) -> StateReport:
    return StateReport(
        device_id=LIGHT.id,
        values={K.ON_OFF: value},
        source=Source.REPORTED,
        observed_at=NOW,
        connectivity_at=NOW,
        correlation_id=correlation,
        evidence=EvidenceQuality.REPORTED,
        epoch=1,
        profile_revision=revision,
        fresh=True,
        ingress=ingress,
    )


def stamp(mono: float, seq: int = 7) -> IngressStamp:
    return IngressStamp(epoch=1, seq=seq, mono=mono)


# ---- F22 reproductions: ingress time, not processing time, decides ordering --------------


def test_f22_pre_dispatch_ingress_processed_after_ack_never_verifies() -> None:
    async def body() -> None:
        control, _, clock = build()
        await epoch_ready(control)
        clock.now = 10.0  # dispatch boundary at monotonic 10
        record = await control.submit(OWNER, ON)
        assert record.status is CommandStatus.DISPATCHED  # ACK received, no evidence yet
        # The frame was received at monotonic 9.9 (before the boundary at 10.0) but is processed
        # at 10.05, still inside the verification window [10.0, 10.1). Only ingress ordering can
        # reject it.
        clock.now = 10.05
        await control.on_report(on_report(ingress=stamp(mono=9.9, seq=3)), gateway_id=GW)
        assert record.status is not CommandStatus.SUCCEEDED

    run(body)


def test_f22_post_dispatch_ingress_verifies_when_processed_in_time() -> None:
    async def body() -> None:
        control, _, clock = build()
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        clock.now = 10.01
        await control.on_report(on_report(ingress=stamp(mono=10.01, seq=7)), gateway_id=GW)
        assert record.status is CommandStatus.SUCCEEDED
        assert record.verification is Verification.CORRELATED

    run(body)


def test_f22_reported_value_without_ingress_metadata_cannot_verify() -> None:
    async def body() -> None:
        control, _, clock = build()
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        clock.now = 10.01
        await control.on_report(on_report(ingress=None), gateway_id=GW)
        assert record.status is not CommandStatus.SUCCEEDED

    run(body)


def test_f22_ingress_sequence_at_or_before_baseline_is_not_post_dispatch() -> None:
    async def body() -> None:
        control, _, clock = build()
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        clock.now = 10.01
        # Same epoch, but the sequence says the frame was received before the dispatch.
        await control.on_report(on_report(ingress=stamp(mono=10.01, seq=5)), gateway_id=GW)
        assert record.status is not CommandStatus.SUCCEEDED

    run(body)


def test_f22_expired_ingress_deadline_is_rejected_even_if_processed_early() -> None:
    async def body() -> None:
        control, _, clock = build()
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        # deadline = 10 + 0.05 + 0.05 = 10.1; the frame was received at 10.5.
        clock.now = 10.5
        await control.on_report(on_report(ingress=stamp(mono=10.5, seq=8)), gateway_id=GW)
        assert record.status is not CommandStatus.SUCCEEDED

    run(body)


# ---- F22 positive: report before ACK is adopted when the context arrives -------------------


def test_report_before_ack_is_adopted_when_matching_context_is_learned() -> None:
    async def body() -> None:
        early = [on_report(ingress=stamp(mono=10.01, seq=7), correlation="ctx-1")]
        control, _, clock = build(FakeHaGateway(ack="ctx-1", before_ack=early))
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        assert record.status is CommandStatus.SUCCEEDED
        assert record.correlation_id == "ctx-1"

    run(body)


def test_ack_without_report_times_out_and_never_resends() -> None:
    async def body() -> None:
        control, gateway, clock = build()
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        final = await control.wait_until_terminal(record.id, 1.0)
        assert final.status is CommandStatus.TIMED_OUT
        assert len(gateway.sent) == 1  # one transmission, never an automatic resend

    run(body)


class GatedHaGateway(FakeHaGateway):
    """Transmits (boundary) and then waits for the test to release the acknowledgement."""

    def __init__(self) -> None:
        super().__init__(ack="ctx-gated")
        self.transmitted = asyncio.Event()
        self.release = asyncio.Event()

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched(self.ingress_seq)
        self.sent.append((device.id, kind, value))
        self.transmitted.set()
        await self.release.wait()
        return self.ack


def test_caller_cancelled_after_transmission_still_settles_without_resend() -> None:
    async def body() -> None:
        gateway = GatedHaGateway()
        control, _, clock = build(gateway)
        await epoch_ready(control)
        clock.now = 10.0
        submitted = asyncio.ensure_future(control.submit(OWNER, ON))
        await gateway.transmitted.wait()
        submitted.cancel()  # the caller goes away after the frame may have left
        with contextlib.suppress(asyncio.CancelledError):
            await submitted
        gateway.release.set()  # the acknowledgement arrives late
        record = next(iter(control._active.values()))
        final = await control.wait_until_terminal(record.id, 1.0)
        # The late acknowledgement was adopted and the verification window still ran out:
        # no evidence arrived, so the outcome is unverified, not a success and not a failure.
        assert final.correlation_id == "ctx-gated"
        assert final.status is CommandStatus.TIMED_OUT
        assert len(gateway.sent) == 1  # never resent

    run(body)


def test_matching_value_without_correlation_is_never_success_on_home_assistant() -> None:
    """requires_correlation: the state-match fallback of the generic predicate is closed (F24)."""

    async def body() -> None:
        uncorrelated = [on_report(ingress=stamp(mono=10.01, seq=7), correlation=None)]
        control, _, clock = build(FakeHaGateway(ack="ctx-1", before_ack=uncorrelated))
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        final = await control.wait_until_terminal(record.id, 1.0)
        assert final.status is CommandStatus.TIMED_OUT
        assert final.verification is None

    run(body)


def test_foreign_context_with_the_right_value_does_not_verify_the_command() -> None:
    async def body() -> None:
        foreign = [on_report(ingress=stamp(mono=10.01, seq=7), correlation="ctx-foreign")]
        control, _, clock = build(FakeHaGateway(ack="ctx-1", before_ack=foreign))
        await epoch_ready(control)
        clock.now = 10.0
        record = await control.submit(OWNER, ON)
        final = await control.wait_until_terminal(record.id, 1.0)
        assert final.status is CommandStatus.TIMED_OUT
        assert final.correlation_id == "ctx-1"  # the foreign context never replaces ours

    run(body)
