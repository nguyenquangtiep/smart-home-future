"""Deterministic evidence regressions: no physical devices or real network."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService, StoreUnavailableError
from smarthome.control.policy import Actor, CommandRequest
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.evidence import EvidenceQuality as Q
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import IngressStamp, StateReport
from smarthome.gateway.dispatch import mark_dispatched
from smarthome.gateway.simulator import SimBehavior, SimulatorGateway
from smarthome.persistence.base import PreloadOverflowError
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.realtime.contracts import CommandSummary, Snapshot

LIGHT = "dev-living-light"
REQUEST = CommandRequest(device_id=LIGHT, capability=K.ON_OFF, value=True)
ACTOR = Actor(home_id=HOME_ID, user_id="user-member", role=Role.MEMBER)


class Clock:
    def __init__(self):
        self.t = 0.0

    def mono(self):
        return self.t

    def utc(self):
        return datetime(2026, 12, 4, tzinfo=UTC) + timedelta(seconds=self.t)

    def advance(self, seconds=0.01):
        self.t += seconds


class Sink:
    def __init__(self):
        self.events = []

    def capture(self, event):
        self.events.append(event)


async def setup(gateway=None, store=None):
    clock = Clock()
    gateway = gateway or SimulatorGateway(clock=clock.utc)
    gateway._clock = clock.utc
    sink = Sink()
    home, members, devices = build_demo_home()
    control = ControlService(
        [home],
        members,
        devices,
        {"simulator": gateway},
        store=store,
        clock=clock.utc,
        monotonic=clock.mono,
        dispatch_timeout_s=0.1,
        verify_timeout_s=0.2,
        event_sink=sink,
    )
    for device_id, values in INITIAL_STATE.items():
        await gateway.report(device_id, values)
    await gateway.set_behavior(LIGHT, SimBehavior.SILENT)
    clock.advance()
    return control, gateway, clock, sink


def report(clock, **kw):
    data = dict(
        device_id=LIGHT, values={K.ON_OFF: True}, source=Source.SIMULATED, observed_at=clock.utc()
    )
    data.update(kw)
    return StateReport(**data)


def snapshot():
    return dict(
        schema_version=1,
        type="snapshot",
        home_id=HOME_ID,
        stream_id=str(uuid4()),
        seq=0,
        emitted_at="2026-12-04T00:00:00Z",
        data=dict(
            config_version=1,
            generated_at="2026-12-04T00:00:00Z",
            devices=[],
            active_commands=[],
            alerts=[],
        ),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("seq", True),
        ("seq", -1),
        ("seq", 2**53),
        ("schema_version", 2),
        ("emitted_at", "2026-12-04T00:00:00"),
        ("emitted_at", "2026-12-04T00:00:00+01:00"),
        ("session_id", "secret"),
    ],
)
def test_strict_event_rejects_invalid_envelope(field, value):
    data = snapshot()
    data[field] = value
    with pytest.raises(ValidationError):
        Snapshot.model_validate_json(json.dumps(data))


def test_snapshot_is_deeply_immutable():
    event = Snapshot.model_validate_json(json.dumps(snapshot()))
    with pytest.raises(ValidationError):
        event.seq = 9
    assert event.data.devices == ()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_public_numeric_values_are_finite(bad):
    with pytest.raises(ValidationError):
        CommandSummary(
            id="a",
            device_id="d",
            capability=K.ON_OFF,
            value=bad,
            status=CommandStatus.REQUESTED,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            reasons=(),
            verification=None,
            verified_value=None,
            confirmation_expires_at=None,
        )


def test_capture_is_immutable_and_redacted():
    async def body():
        c, g, clock, sink = await setup()
        record = await c.submit(ACTOR, REQUEST, idempotency_key="sensitive-key")
        captures = [e for e in sink.events if e.type == "command.updated"]
        saved = captures[-1].model_dump_json()
        record.reasons.clear()
        record.value = False
        assert captures[-1].model_dump_json() == saved
        assert "sensitive-key" not in saved and "actor_id" not in saved
        assert "correlation_id" not in saved and "session" not in saved

    asyncio.run(body())


def test_untrusted_real_report_retains_display_but_cannot_verify():
    async def body():
        c, g, clock, sink = await setup()
        r = await c.submit(ACTOR, REQUEST)
        clock.advance()
        await c.on_report(report(clock, source=Source.REPORTED))
        assert r.status is CommandStatus.DISPATCHED
        assert c.state.observation(LIGHT, K.ON_OFF).value is False
        assert c.state.quality[(LIGHT, K.ON_OFF)] is Q.UNTRUSTED

    asyncio.run(body())


class BarrierStore(MemoryCommandStore):
    def __init__(self, fail=False):
        super().__init__()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.fail = fail

    async def save(self, record, expected=None):
        if record.status is CommandStatus.DISPATCHING:
            self.entered.set()
            await self.release.wait()
            if self.fail:
                raise OSError("storage rejected")
        await super().save(record, expected)


@pytest.mark.parametrize("fail", [False, True])
def test_persistence_pending_report_never_verifies_and_failed_write_never_sends(fail):
    async def body():
        store = BarrierStore(fail)
        c, g, clock, sink = await setup(store=store)
        task = asyncio.create_task(c.submit(ACTOR, REQUEST))
        await store.entered.wait()
        clock.advance()
        await c.on_report(report(clock))
        assert not g.sent
        assert next(iter(c._active.values())).status is CommandStatus.DISPATCHING
        store.release.set()
        if fail:
            with pytest.raises(StoreUnavailableError):
                await task
            assert not g.sent
        else:
            r = await task
            assert r.status is CommandStatus.DISPATCHED

    asyncio.run(body())


class Early(SimulatorGateway):
    def __init__(self):
        super().__init__()
        self.after_report = asyncio.Event()
        self.ack = asyncio.Event()

    async def send(self, device, kind, value, correlation_id):
        mark_dispatched()
        await self.report(device.id, {kind: value}, correlation_id="external-context")
        self.after_report.set()
        await self.ack.wait()
        return "external-context"


@pytest.mark.parametrize(
    "invalidation",
    [None, "offline", "offline_equal", "freshness_equal", "untrusted", "epoch", "deadline"],
)
def test_report_before_ack_uses_current_candidate_and_absolute_deadline(invalidation):
    async def body():
        c, g, clock, sink = await setup(Early())
        task = asyncio.create_task(c.submit(ACTOR, REQUEST))
        await g.after_report.wait()
        clock.advance()
        if invalidation == "offline":
            await c.on_report(report(clock, values={}, connectivity=Connectivity.OFFLINE))
        elif invalidation == "offline_equal":
            await c.on_report(
                report(
                    clock,
                    values={},
                    observed_at=clock.utc() - timedelta(seconds=0.01),
                    connectivity=Connectivity.OFFLINE,
                )
            )
        elif invalidation == "freshness_equal":
            await c.on_report(
                report(
                    clock,
                    observed_at=clock.utc() - timedelta(seconds=0.01),
                    correlation_id="external-context",
                    fresh=False,
                )
            )
        elif invalidation == "untrusted":
            await c.on_report(report(clock, evidence=Q.UNTRUSTED))
        elif invalidation == "epoch":
            await c.on_report(report(clock, values={}, epoch=1, connectivity=Connectivity.ONLINE))
        elif invalidation == "deadline":
            clock.advance(1)
        g.ack.set()
        r = await task
        assert (r.status is CommandStatus.SUCCEEDED) == (invalidation is None)

    asyncio.run(body())


def test_late_report_does_not_verify_when_timeout_task_has_not_run():
    async def body():
        c, g, clock, sink = await setup()
        r = await c.submit(ACTOR, REQUEST)
        clock.advance(1)
        await c.on_report(report(clock, correlation_id=r.id))
        assert r.status is not CommandStatus.SUCCEEDED

    asyncio.run(body())


def test_unknown_foreign_invalid_and_old_epoch_reports_cannot_contaminate_state():
    async def body():
        c, g, clock, sink = await setup()
        before = c.state._observations.copy()
        await c.on_report(report(clock, device_id="unknown"), gateway_id="simulator")
        await c.on_report(report(clock), gateway_id="foreign")
        assert c.state._observations == before
        await c.on_report(report(clock, values={}, epoch=2, connectivity=Connectivity.OFFLINE))
        clock.advance()
        await c.on_report(report(clock, epoch=1))
        assert c.state.connectivity(LIGHT) is Connectivity.OFFLINE

    asyncio.run(body())


def test_connectivity_does_not_refresh_capability_and_terminal_success_is_historical():
    async def body():
        c, g, clock, sink = await setup()
        r = await c.submit(ACTOR, REQUEST)
        clock.advance()
        await c.on_report(report(clock, correlation_id=r.id))
        assert r.status is CommandStatus.SUCCEEDED
        observed = c.state.observation(LIGHT, K.ON_OFF).observed_at
        clock.advance()
        await c.on_report(report(clock, values={}, connectivity=Connectivity.OFFLINE))
        assert c.state.observation(LIGHT, K.ON_OFF).observed_at == observed
        assert r.status is CommandStatus.SUCCEEDED

    asyncio.run(body())


def test_preload_is_bounded_scoped_and_copies_records():
    async def body():
        c, g, clock, sink = await setup()
        r = await c.submit(ACTOR, REQUEST)
        rows = await c.store.preload_active(HOME_ID, 1)
        assert [x.id for x in rows] == [r.id]
        rows[0].value = False
        assert r.value is True
        assert await c.store.preload_active("other", 1) == []
        clone = r.model_copy(update={"id": "second", "status": CommandStatus.AWAITING_CONFIRMATION})
        await c.store.create(clone, None, None, clock.utc())
        with pytest.raises(PreloadOverflowError):
            await c.store.preload_active(HOME_ID, 1)

    asyncio.run(body())


def test_real_adapter_pre_send_wait_is_not_dispatch_and_profile_is_required():
    class Prepared(SimulatorGateway):
        async def send(self, device, kind, value, correlation_id):
            # Real adapters may await preparation before touching the transport.
            clock.advance()
            # Pre-boundary frame (sequence 3): it may not verify the command (F22).
            await c.on_report(
                report(
                    clock,
                    source=Source.REPORTED,
                    evidence=Q.REPORTED,
                    fresh=True,
                    profile_revision="approved-v1",
                    correlation_id=correlation_id,
                    ingress=IngressStamp(epoch=0, seq=3, mono=clock.mono()),
                )
            )
            assert next(iter(c._active.values())).status is CommandStatus.DISPATCHING
            mark_dispatched(5)  # the connection's ingress sequence at transmission
            clock.advance()
            await c.on_report(
                report(
                    clock,
                    source=Source.REPORTED,
                    evidence=Q.REPORTED,
                    fresh=True,
                    profile_revision="approved-v1",
                    correlation_id=correlation_id,
                    ingress=IngressStamp(epoch=0, seq=7, mono=clock.mono()),
                )
            )
            return correlation_id

    async def body():
        nonlocal c, clock
        c, g, clock, sink = await setup(Prepared())
        clock.advance()
        await c.on_report(
            report(
                clock,
                source=Source.REPORTED,
                evidence=Q.REPORTED,
                fresh=True,
                profile_revision="approved-v1",
            )
        )
        assert c.state.quality[(LIGHT, K.ON_OFF)] is Q.UNTRUSTED
        c.reliability_profiles[(LIGHT, K.ON_OFF)] = "approved-v1"
        clock.advance()
        await c.on_report(
            report(
                clock,
                values={K.ON_OFF: False},
                source=Source.REPORTED,
                evidence=Q.REPORTED,
                fresh=True,
                profile_revision="approved-v1",
            )
        )
        clock.advance()
        r = await c.submit(ACTOR, REQUEST)
        assert r.status is CommandStatus.SUCCEEDED

    c = clock = None
    asyncio.run(body())


def test_duplicate_out_of_order_foreign_and_assumed_reports_cannot_revive_evidence():
    async def body():
        c, g, clock, sink = await setup()
        r = await c.submit(ACTOR, REQUEST)
        clock.advance()
        original = report(clock, correlation_id="foreign")
        await c.on_report(original)
        assert r.status is CommandStatus.DISPATCHED
        revision = c._candidates[(LIGHT, K.ON_OFF)].revision
        await c.on_report(original)
        assert c._candidates[(LIGHT, K.ON_OFF)].revision == revision
        clock.advance()
        await c.on_report(report(clock, evidence=Q.ASSUMED))
        assert c.state.quality[(LIGHT, K.ON_OFF)] is Q.ASSUMED
        await c.on_report(original)
        assert (LIGHT, K.ON_OFF) not in c._candidates
        assert r.status is CommandStatus.DISPATCHED

    asyncio.run(body())


def test_capture_failure_invalidates_generation_without_breaking_control():
    class Broken:
        def capture(self, event):
            raise RuntimeError("sensitive raw transport exception")

    async def body():
        c, g, clock, sink = await setup()
        c.events = Broken()
        r = await c.submit(ACTOR, REQUEST)
        assert r.status is CommandStatus.DISPATCHED
        assert c.event_capture_generation[HOME_ID] > 0

    asyncio.run(body())


@pytest.mark.parametrize("event_type", ["device.view", "command.updated", "safety.alert"])
def test_all_public_event_variants_reject_mismatched_payload(event_type):
    from smarthome.realtime.contracts import CommandEvent, DeviceEvent, SafetyEvent

    cls = {
        "device.view": DeviceEvent,
        "command.updated": CommandEvent,
        "safety.alert": SafetyEvent,
    }[event_type]
    data = snapshot()
    data["type"] = event_type
    with pytest.raises(ValidationError):
        cls.model_validate_json(json.dumps(data))


def test_invalid_capability_numeric_report_is_not_stored():
    async def body():
        c, g, clock, sink = await setup()
        before = c.state.observation(LIGHT, K.BRIGHTNESS).model_copy()
        clock.advance()
        await c.on_report(report(clock, values={K.BRIGHTNESS: float("nan")}))
        assert c.state.observation(LIGHT, K.BRIGHTNESS) == before
        assert c.state.quality[(LIGHT, K.BRIGHTNESS)] is Q.UNTRUSTED

    asyncio.run(body())


def test_gateway_epoch_invalidation_captures_every_affected_device():
    async def body():
        c, g, clock, sink = await setup()
        sink.events.clear()
        clock.advance()
        await c.on_report(report(clock, values={}, epoch=1))
        views = {e.data.device.id: e.data.device for e in sink.events if e.type == "device.view"}
        assert set(views) == set(c.devices)
        for view in views.values():
            assert all(cap.evidence is Q.UNTRUSTED for cap in view.capabilities)

    asyncio.run(body())
