"""S2-02 projection wired to the real ControlService and simulator (no network, no hardware).

Covers capture-generation recovery (F1), stale durable records after failed saves, mutations
during preload, preload overflow, the stale timer, approval expiry and scheduler cleanup.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.execution import ControlService, StoreUnavailableError
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.state import DisplayStatus
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.realtime.contracts import CommandEvent, DeviceEvent, SafetyEvent
from smarthome.realtime.hub import EventHub, HomeState
from smarthome.realtime.limits import AdmissionError, CloseReason, SubscriptionClosedError
from smarthome.realtime.service import RealtimeService

LIGHT = "dev-living-light"
HEATER = "dev-water-heater"
MOTION = "dev-living-motion"
MEMBER = Actor(home_id=HOME_ID, user_id="user-member", role=Role.MEMBER)
OWNER = Actor(home_id=HOME_ID, user_id="user-owner", role=Role.OWNER)
_MODELS = {"device.view": DeviceEvent, "command.updated": CommandEvent, "safety.alert": SafetyEvent}


class Clock:
    def __init__(self):
        self.t = 0.0

    def mono(self):
        return self.t

    def utc(self):
        return datetime(2026, 12, 4, tzinfo=UTC) + timedelta(seconds=self.t)

    def advance(self, seconds):
        self.t += seconds


class FlakyStore(MemoryCommandStore):
    """Memory store whose best-effort saves or preloads can be made to fail or to pause."""

    def __init__(self):
        super().__init__()
        self.fail_saves = False
        self.fail_preload = 0
        self.preload_gate: asyncio.Event | None = None
        self.preload_started: asyncio.Event | None = None
        self.preload_calls = 0

    async def save(self, record, expected=None):
        if self.fail_saves:
            raise OSError("disk unavailable")
        await super().save(record, expected)

    async def preload_active(self, home_id, limit=500):
        self.preload_calls += 1
        rows = await super().preload_active(home_id, limit)  # read before the pause
        if self.fail_preload:
            self.fail_preload -= 1
            raise OSError("database unavailable")
        if self.preload_gate is not None:
            gate, self.preload_gate = self.preload_gate, None
            self.preload_started.set()
            await gate.wait()
        return rows


async def setup(store=None, hydrate=True, latency=0.02, **service_kw):
    clock = Clock()
    store = store or FlakyStore()
    gateway = SimulatorGateway(latency_s=latency, clock=clock.utc)
    ids = iter(UUID(int=i) for i in range(1, 10_000))
    hub = EventHub(stream_ids=lambda: next(ids))
    home, members, devices = build_demo_home()
    control = ControlService(
        [home],
        members,
        devices,
        {"simulator": gateway},
        store=store,
        clock=clock.utc,  # StateStore freshness and expiry use this fake UTC clock
        dispatch_timeout_s=0.1,
        verify_timeout_s=0.2,
        confirmation_ttl_s=120,
        event_sink=hub,
    )
    for device_id, values in INITIAL_STATE.items():
        await gateway.report(device_id, values)
    clock.advance(1)  # later reports must not share the seed instant (equal-time conflict rule)
    service = RealtimeService(
        hub, control, store, {HOME_ID: 7}, monotonic=clock.mono, retry_s=1.0, **service_kw
    )
    if hydrate:
        assert await service.hydrate(HOME_ID)
    return control, hub, service, store, clock


def drain(sub):
    frames = []
    while (frame := sub.begin_delivery()) is not None:
        data = json.loads(frame)
        _MODELS[data["type"]].model_validate_json(frame)  # every frame matches the contract
        frames.append(data)
        sub.complete_delivery()
    return frames


def awaiting_record(command_id="stored-1", expires_in=60.0, now=None):
    now = now or datetime(2026, 12, 4, tzinfo=UTC)
    return CommandRecord(
        id=command_id,
        home_id=HOME_ID,
        device_id=HEATER,
        capability=K.ON_OFF,
        value=True,
        actor_id="user-member",
        origin=Origin.UI,
        status=CommandStatus.AWAITING_CONFIRMATION,
        created_at=now,
        updated_at=now,
        confirmation_expires_at=now + timedelta(seconds=expires_in),
    )


# ---- end-to-end projection --------------------------------------------------------------


def test_command_lifecycle_reaches_subscriber_in_order_and_leaves_active_set():
    async def body():
        control, hub, _, _, _ = await setup()
        attachment = hub.attach(HOME_ID, "session-1")
        assert attachment.snapshot.data.config_version == 7
        assert len(attachment.snapshot.data.devices) == len(control.home_devices(HOME_ID))
        record = await control.submit(MEMBER, CommandRequest(device_id=LIGHT, capability=K.ON_OFF,
                                                             value=True))  # fmt: skip
        await control.wait_until_terminal(record.id, 2)
        frames = drain(attachment.subscription)
        seqs = [f["seq"] for f in frames]
        assert seqs == list(range(1, len(seqs) + 1))
        statuses = [
            f["data"]["command"]["status"] for f in frames if f["type"] == "command.updated"
        ]
        assert statuses == ["requested", "dispatching", "dispatched", "succeeded"]
        assert hub.attach(HOME_ID, "session-2").snapshot.data.active_commands == ()
        for frame in frames:
            assert "actor_id" not in json.dumps(frame) and "idempotency" not in json.dumps(frame)

    asyncio.run(body())


def test_capture_failure_invalidates_stream_and_rebuilds_from_runtime():
    async def body():
        control, hub, _, _, _ = await setup()
        first = hub.attach(HOME_ID, "s")
        original = control.public_command
        calls = {"n": 0}

        def failing(record):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ValueError("cannot serialize")
            return original(record)

        control.public_command = failing
        record = await control.submit(OWNER, CommandRequest(device_id=HEATER, capability=K.ON_OFF,
                                                            value=True))  # fmt: skip
        assert record.status is CommandStatus.AWAITING_CONFIRMATION
        assert control.event_capture_generation[HOME_ID] == 1
        with pytest.raises(SubscriptionClosedError) as err:
            first.subscription.begin_delivery()
        assert err.value.reason is CloseReason.STREAM_RESET
        fresh = hub.attach(HOME_ID, "s2")
        assert fresh.snapshot.stream_id != first.snapshot.stream_id and fresh.snapshot.seq == 0
        assert [c.id for c in fresh.snapshot.data.active_commands] == [record.id]

    asyncio.run(body())


def test_event_arriving_during_rebuild_window_is_not_lost():
    async def body():
        control, hub, _, _, clock = await setup()
        sub = hub.attach(HOME_ID, "s").subscription
        control.event_capture_generation[HOME_ID] = 5  # a capture was lost
        # Next mutation arrives while the home is still invalid: dropped from the stream...
        await control.submit(OWNER, CommandRequest(device_id=HEATER, capability=K.ON_OFF,
                                                   value=True))  # fmt: skip
        assert sub.closed is CloseReason.STREAM_RESET
        await asyncio.sleep(0)  # coalesced rebuild callback
        assert hub.status(HOME_ID).state is HomeState.READY
        # ...but the rebuilt snapshot contains it, read from runtime state.
        snap = hub.attach(HOME_ID, "s2").snapshot
        assert [c.status for c in snap.data.active_commands] == [
            CommandStatus.AWAITING_CONFIRMATION
        ]

    asyncio.run(body())


# ---- durable state and preload ----------------------------------------------------------


def test_stale_durable_record_after_failed_save_is_never_revived():
    async def body():
        store = FlakyStore()
        await store.create(awaiting_record(expires_in=10), None, None, datetime.now(UTC))
        store.fail_preload = 1
        control, hub, service, _, clock = await setup(store, hydrate=False)
        assert not await service.hydrate(HOME_ID)  # startup preload failed: fail closed
        assert hub.status(HOME_ID).reason == "PRELOAD_FAILED"
        with pytest.raises(AdmissionError):
            hub.attach(HOME_ID, "s")
        # Meanwhile REST reads the row and it expires; the best-effort save fails.
        clock.advance(11)
        store.fail_saves = True
        record = await control.get_command(HOME_ID, "stored-1")
        assert record.status is CommandStatus.EXPIRED
        assert (await store.get("stored-1")).status is CommandStatus.AWAITING_CONFIRMATION
        store.fail_saves = False
        clock.advance(1)
        await service.tick()  # retry: preload returns the stale AWAITING row
        snap = hub.attach(HOME_ID, "s").snapshot
        assert snap.data.active_commands == ()
        # Storage is still degraded in runtime state: re-derived on rebuild, not lost.
        assert [a.code for a in snap.data.alerts] == ["STORAGE_DEGRADED"]
        assert "stored-1" not in control._active

    asyncio.run(body())


def test_mutation_during_preload_forces_a_fresh_read():
    async def body():
        store = FlakyStore()
        await store.create(awaiting_record(expires_in=10), None, None, datetime.now(UTC))
        control, hub, service, _, clock = await setup(store, hydrate=False)
        gate = asyncio.Event()
        store.preload_gate, store.preload_started = gate, asyncio.Event()
        hydration = asyncio.create_task(service.hydrate(HOME_ID))
        await store.preload_started.wait()  # first read holds stored-1 as AWAITING, paused
        clock.advance(11)
        await control.get_command(HOME_ID, "stored-1")  # expires while the read is in flight
        created = await control.submit(OWNER, CommandRequest(device_id=HEATER, capability=K.ON_OFF,
                                                             value=True))  # fmt: skip
        gate.set()
        assert await hydration
        assert store.preload_calls == 2  # the stale first read was discarded
        snap = hub.attach(HOME_ID, "s").snapshot
        assert [c.id for c in snap.data.active_commands] == [created.id]

    asyncio.run(body())


def test_preload_race_that_never_settles_fails_closed():
    async def body():
        control, hub, service, store, _ = await setup(hydrate=False, preload_attempts=2)
        original = store.preload_active

        async def racing(home_id, limit=500):
            rows = await original(home_id, limit)
            control._command_revisions[HOME_ID] = control.command_revision(HOME_ID) + 1
            return rows

        store.preload_active = racing
        assert not await service.hydrate(HOME_ID)
        assert hub.status(HOME_ID).reason == "PRELOAD_RACE"

    asyncio.run(body())


def test_preload_overflow_fails_closed_without_truncation_then_recovers():
    async def body():
        store = FlakyStore()
        for i, ttl in enumerate((30, 600, 600)):
            await store.create(awaiting_record(f"stored-{i}", ttl), None, None, datetime.now(UTC))
        control, hub, service, _, clock = await setup(store, hydrate=False, preload_limit=2)
        assert not await service.hydrate(HOME_ID)
        assert hub.status(HOME_ID).reason == "PRELOAD_OVERFLOW"
        with pytest.raises(AdmissionError) as err:
            hub.attach(HOME_ID, "s")
        assert err.value.reason == "PROJECTION_UNAVAILABLE"
        assert control.active_command_summaries(HOME_ID) == []  # nothing partially adopted
        clock.advance(31)
        await control.get_command(HOME_ID, "stored-0")  # backlog shrinks: stored-0 expires
        await service.tick()  # retry after the 1 s back-off
        snap = hub.attach(HOME_ID, "s").snapshot
        assert sorted(c.id for c in snap.data.active_commands) == ["stored-1", "stored-2"]

    asyncio.run(body())


def test_startup_order_recover_then_hydrate_adopts_only_awaiting():
    async def body():
        store = FlakyStore()
        await store.create(awaiting_record("wait-1"), None, None, datetime.now(UTC))
        dispatching = awaiting_record("run-1").model_copy(
            update={"status": CommandStatus.DISPATCHING, "device_id": LIGHT}
        )
        await store.create(dispatching, None, None, datetime.now(UTC))
        control, hub, service, _, _ = await setup(store, hydrate=False)
        store.fail_saves = True  # recovery cannot persist INTERRUPTED
        assert [r.id for r in await control.recover()] == ["run-1"]
        store.fail_saves = False
        assert await service.hydrate(HOME_ID)
        snap = hub.attach(HOME_ID, "s").snapshot
        assert [c.id for c in snap.data.active_commands] == ["wait-1"]  # run-1 never revived

    asyncio.run(body())


# ---- timers, expiry and alerts ----------------------------------------------------------


def test_stale_timer_publishes_once_without_synthetic_reports():
    async def body():
        control, hub, service, _, clock = await setup()
        sub = hub.attach(HOME_ID, "s").subscription
        observed = control.state.observation(MOTION, K.OCCUPANCY)
        clock.advance(599)
        await service.tick()
        assert drain(sub) == []
        clock.advance(2)
        await service.tick()
        await service.tick()
        frames = drain(sub)
        assert [f["data"]["device"]["id"] for f in frames] == [MOTION]
        cap = frames[0]["data"]["device"]["capabilities"][0]
        assert cap["status"] == DisplayStatus.STALE.value
        assert control.state.observation(MOTION, K.OCCUPANCY) is observed  # observed_at untouched
        assert cap["observed_at"] == observed.observed_at.isoformat().replace("+00:00", "Z")

    asyncio.run(body())


def test_confirmation_expiry_goes_through_control_service():
    async def body():
        control, hub, service, store, clock = await setup()
        record = await control.submit(MEMBER, CommandRequest(device_id=HEATER, capability=K.ON_OFF,
                                                             value=True))  # fmt: skip
        sub = hub.attach(HOME_ID, "s").subscription
        clock.advance(121)
        await service.tick()
        frames = [f for f in drain(sub) if f["type"] == "command.updated"]
        assert [
            (f["data"]["command"]["status"], f["data"]["command"]["reasons"]) for f in frames
        ] == [("expired", ["CONFIRMATION_EXPIRED"])]
        assert (await store.get(record.id)).status is CommandStatus.EXPIRED
        audit = [e.action for e in await store.list_audit(HOME_ID)]
        assert "command.expired" in audit
        assert hub.attach(HOME_ID, "s2").snapshot.data.active_commands == ()

    asyncio.run(body())


def test_storage_degraded_alert_is_deduplicated_and_resolved():
    async def body():
        control, hub, service, store, clock = await setup()
        heater_on = CommandRequest(device_id=HEATER, capability=K.ON_OFF, value=True)
        # Two distinct requesters: identical requests from one actor share one approval (M-02).
        pending = [
            await control.submit(MEMBER.model_copy(update={"user_id": f"member-{i}"}), heater_on)
            for i in range(2)
        ]
        sub = hub.attach(HOME_ID, "s").subscription
        store.fail_saves = True
        for record in pending:  # outcome kept in memory, best-effort save fails twice
            assert (await control.confirm(OWNER, record.id, approve=False)).status is (
                CommandStatus.CANCELLED
            )
        snap = hub.attach(HOME_ID, "s2").snapshot
        assert [(a.code, a.severity) for a in snap.data.alerts] == [
            ("STORAGE_DEGRADED", "critical")
        ]
        store.fail_saves = False
        record = await control.submit(MEMBER, CommandRequest(device_id=LIGHT, capability=K.ON_OFF,
                                                             value=True))  # fmt: skip
        await control.wait_until_terminal(record.id, 2)
        # F6: another command's successful write does not prove the two earlier outcomes
        # were persisted, so the alert stays active until they are reconciled.
        assert control.storage_alert(HOME_ID) is not None
        await service.tick()  # starts the reconcile back-off
        clock.advance(5)
        await service.tick()  # reconciles both outcomes, then resolves
        assert control.storage_alert(HOME_ID) is None
        assert {(await store.get(r.id)).status for r in pending} == {CommandStatus.CANCELLED}
        alerts = [f["data"]["alert"] for f in drain(sub) if f["type"] == "safety.alert"]
        storage = [(a["id"], a["state"]) for a in alerts if a["code"] == "STORAGE_DEGRADED"]
        assert storage == [("storage-degraded", "active"), ("storage-degraded", "resolved")]

    asyncio.run(body())


def test_capture_failures_never_generate_recursive_alerts():
    async def body():
        control, hub, _, store, _ = await setup()
        calls = {"n": 0}

        def broken(event):
            calls["n"] += 1
            raise RuntimeError("sink broken")

        control.events = type("Broken", (), {"capture": staticmethod(broken)})()
        store.fail_saves = True
        with pytest.raises(StoreUnavailableError):
            await control.submit(MEMBER, CommandRequest(device_id=LIGHT, capability=K.ON_OFF,
                                                        value=True))  # fmt: skip
        generation = control.event_capture_generation[HOME_ID]
        assert generation == calls["n"]  # one bump per failed capture, no extra alert captures
        assert calls["n"] < 20

    asyncio.run(body())


# ---- scheduler lifecycle ----------------------------------------------------------------


def test_scheduler_start_stop_and_cleanup_are_bounded():
    async def body():
        control, hub, service, _, _ = await setup(tick_s=0.001)
        sub = hub.attach(HOME_ID, "s").subscription
        baseline = len(asyncio.all_tasks())
        service.start()
        service.start()  # idempotent: still one scheduler task
        assert len(asyncio.all_tasks()) == baseline + 1
        await asyncio.sleep(0.01)
        assert service.running
        await service.stop(timeout_s=1)
        assert not service.running and len(asyncio.all_tasks()) == baseline
        assert sub.closed is CloseReason.SHUTDOWN
        sub.release()
        assert hub.connection_count == 0
        await service.stop()  # second stop is harmless

    asyncio.run(body())


def test_scheduler_survives_a_failing_tick():
    async def body():
        control, hub, service, _, _ = await setup(tick_s=0.001)
        boom = {"n": 0}
        # Wait on the failing tick itself, not a fixed sleep, so machine speed does not matter.
        second_failure = asyncio.Event()
        third_failure = asyncio.Event()

        async def failing(limit=64):
            boom["n"] += 1
            if boom["n"] >= 2:
                second_failure.set()
            if boom["n"] >= 3:
                third_failure.set()
            raise RuntimeError("secret detail")

        control.expire_due_confirmations = failing
        service.start()
        # The timeout is a safety bound: a scheduler that stops ticking fails instead of hanging.
        await asyncio.wait_for(second_failure.wait(), timeout=5)
        assert boom["n"] >= 2 and service.running
        # A third failing tick proves the loop kept running beyond a single retry.
        await asyncio.wait_for(third_failure.wait(), timeout=5)
        assert service.running
        await service.stop()

    asyncio.run(body())


def test_service_requires_control_to_capture_into_the_hub():
    async def body():
        control, hub, _, store, _ = await setup()
        with pytest.raises(ValueError):
            RealtimeService(EventHub(), control, store)

    asyncio.run(body())
