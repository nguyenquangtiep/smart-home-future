"""S2-02 review follow-ups F4-F6 with the memory store (PostgreSQL twins live in
tests/integration/test_s2_foundation_pg.py).

F4: confirmation versus expiry has one winner, decided under a per-command guard and a
    conditional durable write; interleavings are forced with gates, never with sleeps.
F5: the runtime projection enforces its hard capacity at mutation time and fails closed.
F6: STORAGE_DEGRADED stays active until every unsaved outcome of the home is reconciled.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ConfirmationError, ControlService, StoreUnavailableError
from smarthome.control.policy import Actor, CommandRequest
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.base import StaleRecordError
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.realtime.alerts import SPECIFIC_CAPACITY
from smarthome.realtime.contracts import SnapshotData
from smarthome.realtime.hub import EventHub, HomeState
from smarthome.realtime.limits import (
    PROJECTION_MAX_ACTIVE_COMMANDS,
    PROJECTION_MAX_ALERTS,
    PROJECTION_MAX_DEVICES,
    AdmissionError,
    CloseReason,
    ProjectionCapacityError,
)
from smarthome.realtime.projection import HomeProjection
from smarthome.realtime.service import RealtimeService

HEATER = "dev-water-heater"
LIGHT = "dev-living-light"
MEMBER = Actor(home_id=HOME_ID, user_id="user-member", role=Role.MEMBER)
OWNER = Actor(home_id=HOME_ID, user_id="user-owner", role=Role.OWNER)
HEATER_ON = CommandRequest(device_id=HEATER, capability=K.ON_OFF, value=True)
LIGHT_ON = CommandRequest(device_id=LIGHT, capability=K.ON_OFF, value=True)


def _member(index: int) -> Actor:
    """A distinct member per request. Identical requests from one actor now share one approval
    (M-02), so tests that need N separate pending approvals must use N different requesters."""
    return Actor(home_id=HOME_ID, user_id=f"member-{index}", role=Role.MEMBER)


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def mono(self) -> float:
        return self.t

    def utc(self) -> datetime:
        return datetime(2026, 12, 5, tzinfo=UTC) + timedelta(seconds=self.t)

    def advance(self, seconds: float) -> None:
        self.t += seconds


class GatedStore(MemoryCommandStore):
    """Memory store whose claim / conditional save can pause *after* committing, which is
    where a worker-thread write leaves its caller suspended in the PostgreSQL store."""

    def __init__(self) -> None:
        super().__init__()
        self.claim_gate: asyncio.Event | None = None
        self.claim_committed = asyncio.Event()
        self.claim_error: Exception | None = None
        self.claims = 0
        self.expiry_gate: asyncio.Event | None = None
        self.expiry_committed = asyncio.Event()
        self.fail_saves = False

    async def claim(self, command_id, expected, new_status, confirmed_by, now):
        self.claims += 1
        if self.claim_error is not None:
            raise self.claim_error
        ok = await super().claim(command_id, expected, new_status, confirmed_by, now)
        self.claim_committed.set()
        if self.claim_gate is not None:
            await self.claim_gate.wait()
        return ok

    async def save(self, record, expected=None):
        if self.fail_saves:
            raise OSError("disk unavailable")
        await super().save(record, expected)
        if expected is not None:
            self.expiry_committed.set()
            if self.expiry_gate is not None:
                await self.expiry_gate.wait()


async def setup(store=None, hub=None):
    clock = Clock()
    store = store or GatedStore()
    sim = SimulatorGateway(latency_s=0.01, clock=clock.utc)
    home, members, devices = build_demo_home()
    control = ControlService(
        [home],
        members,
        devices,
        {"simulator": sim},
        store=store,
        clock=clock.utc,
        dispatch_timeout_s=0.1,
        verify_timeout_s=0.3,
        confirmation_ttl_s=120,
        event_sink=hub,
    )
    for device_id, values in INITIAL_STATE.items():
        await sim.report(device_id, values)
    clock.advance(1)
    return control, sim, store, clock


async def actions(store, command_id):
    return [e.action for e in await store.list_audit(HOME_ID, 1000) if e.command_id == command_id]


async def until(predicate, limit=200):
    for _ in range(limit):
        if predicate():
            return
        await asyncio.sleep(0)
    raise AssertionError("condition not reached")


# ---- F4: confirmation versus expiry -----------------------------------------------------


def test_f4_claim_committed_then_scheduler_expiry_cannot_overwrite_or_revive():
    """The reported race: claim commits, the caller is still suspended, the TTL passes and the
    scheduler expires. Before F4 the expiry wrote EXPIRED over the claim and confirm()
    then revived the record and dispatched it (two terminal stories, one device action)."""

    async def body():
        control, sim, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        store.claim_gate = asyncio.Event()
        confirm = asyncio.create_task(control.confirm(OWNER, record.id, approve=True))
        await store.claim_committed.wait()
        clock.advance(121)  # past confirmation_expires_at while the claim is in flight
        await control.expire_due_confirmations()
        assert record.status is CommandStatus.AWAITING_CONFIRMATION  # guard: expiry backed off
        store.claim_gate.set()
        result = await confirm
        await control.wait_until_terminal(result.id, 2)
        assert result.status is CommandStatus.SUCCEEDED
        assert (await store.get(record.id)).status is CommandStatus.SUCCEEDED
        audit = await actions(store, record.id)
        assert "command.expired" not in audit
        assert audit.count("confirmation.approved") == 1
        assert [s for s in sim.sent if s[0] == HEATER] == [(HEATER, K.ON_OFF, True)]
        assert not control._deciding

    asyncio.run(body())


def test_f4_expiry_deciding_first_wins_and_confirmation_never_claims():
    async def body():
        control, sim, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        clock.advance(121)
        store.expiry_gate = asyncio.Event()
        expiry = asyncio.create_task(control.expire_due_confirmations())
        await store.expiry_committed.wait()  # durable EXPIRED, runtime still awaiting
        with pytest.raises(ConfirmationError) as err:
            await control.confirm(OWNER, record.id, approve=True)
        assert err.value.code == "NOT_AWAITING"
        assert store.claims == 0
        store.expiry_gate.set()
        await expiry
        assert record.status is CommandStatus.EXPIRED
        assert (await store.get(record.id)).status is CommandStatus.EXPIRED
        assert (await actions(store, record.id)).count("command.expired") == 1
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f4_confirmation_rechecks_after_membership_await():
    """Expiry completes while confirm() awaits the membership lookup."""

    async def body():
        control, sim, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        gate, entered = asyncio.Event(), asyncio.Event()
        original = control.membership.get

        async def slow_get(home_id, user_id):
            if user_id == OWNER.user_id and not entered.is_set():
                entered.set()
                await gate.wait()
            return await original(home_id, user_id)

        control.membership.get = slow_get
        confirm = asyncio.create_task(control.confirm(OWNER, record.id, approve=True))
        await entered.wait()
        clock.advance(121)
        await control.expire_due_confirmations()
        gate.set()
        with pytest.raises(ConfirmationError):
            await confirm
        assert store.claims == 0 and record.status is CommandStatus.EXPIRED
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f4_lost_conditional_expiry_defers_to_durable_state():
    async def body():
        control, _, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        # Another writer claimed the row durably (e.g. a claim whose caller saw an error).
        store._commands[record.id].status = CommandStatus.REQUESTED
        clock.advance(121)
        await control.expire_due_confirmations()
        assert record.id not in control._active  # runtime stops claiming an outcome
        assert control.event_capture_generation.get(HOME_ID, 0) == 1  # stream reset
        assert (await store.get(record.id)).status is CommandStatus.REQUESTED  # not overwritten
        assert "command.expired" not in await actions(store, record.id)
        assert not control._deciding

    asyncio.run(body())


def test_f4_cancelled_confirmation_after_won_claim_finishes_without_dispatch():
    async def body():
        control, sim, store, _ = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        store.claim_gate = asyncio.Event()
        confirm = asyncio.create_task(control.confirm(OWNER, record.id, approve=True))
        await store.claim_committed.wait()
        confirm.cancel()
        with pytest.raises(asyncio.CancelledError):
            await confirm
        assert record.id in control._deciding  # guard held while the write is unfinished
        store.claim_gate.set()
        await until(lambda: record.status is CommandStatus.CANCELLED and not control._deciding)
        await until(lambda: not control._tasks)
        assert [r.code for r in record.reasons] == ["CONFIRMATION_INTERRUPTED"]
        assert (await store.get(record.id)).status is CommandStatus.CANCELLED
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f4_claim_storage_error_fails_closed_and_expiry_still_decides():
    async def body():
        control, sim, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        store.claim_error = OSError("connection lost")
        with pytest.raises(StoreUnavailableError):
            await control.confirm(OWNER, record.id, approve=True)
        assert record.status is CommandStatus.AWAITING_CONFIRMATION and not control._deciding
        assert not [s for s in sim.sent if s[0] == HEATER]
        clock.advance(121)
        await control.expire_due_confirmations()
        assert (await store.get(record.id)).status is CommandStatus.EXPIRED

    asyncio.run(body())


def test_f4_cancelled_expiry_settles_when_the_write_finishes():
    async def body():
        control, _, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        clock.advance(121)
        store.expiry_gate = asyncio.Event()
        expiry = asyncio.create_task(control.expire_due_confirmations())
        await store.expiry_committed.wait()
        expiry.cancel()
        with pytest.raises(asyncio.CancelledError):
            await expiry
        assert record.id in control._deciding
        store.expiry_gate.set()
        await until(lambda: record.status is CommandStatus.EXPIRED and not control._deciding)
        await until(lambda: not control._tasks)
        assert (await actions(store, record.id)).count("command.expired") == 1

    asyncio.run(body())


def test_f4_expiry_storage_failure_still_blocks_a_later_claim():
    async def body():
        control, sim, store, clock = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        stale_copy = await store.get(record.id)
        clock.advance(121)
        store.fail_saves = True
        await control.expire_due_confirmations()
        store.fail_saves = False
        assert record.status is CommandStatus.EXPIRED and control.unsaved_count(HOME_ID) == 1
        # The durable row still says awaiting, but the claim is conditional on the expiry
        # instant, so a confirmation (here on a stale durable copy) cannot win.
        assert stale_copy.status is CommandStatus.AWAITING_CONFIRMATION
        claimed = await store.claim(
            record.id, CommandStatus.AWAITING_CONFIRMATION, CommandStatus.REQUESTED,
            OWNER.user_id, clock.utc(),
        )  # fmt: skip
        assert not claimed
        assert await control.reconcile_unsaved() == 1
        assert (await store.get(record.id)).status is CommandStatus.EXPIRED
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f4_outdated_record_never_revives_a_terminal_row():
    async def body():
        store = MemoryCommandStore()
        control, _, _, clock = await setup(store)
        record = await control.submit(MEMBER, HEATER_ON)
        outdated = record.model_copy(deep=True)  # still AWAITING_CONFIRMATION
        clock.advance(121)
        await control.expire_due_confirmations()
        with pytest.raises(StaleRecordError):
            await store.save(outdated)
        with pytest.raises(StaleRecordError):
            await store.save(outdated, expected=CommandStatus.AWAITING_CONFIRMATION)
        assert (await store.get(record.id)).status is CommandStatus.EXPIRED
        same = (await store.get(record.id)).model_copy(update={"reasons": []})
        await store.save(same)  # re-saving the same terminal status is allowed (reconcile)

    asyncio.run(body())


def test_f4_requester_reauthorization_still_applies_after_a_won_claim():
    async def body():
        control, sim, store, _ = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        control.membership.remove(HOME_ID, MEMBER.user_id)
        result = await control.confirm(OWNER, record.id, approve=True)
        assert result.status is CommandStatus.REJECTED
        assert [r.code for r in result.reasons] == ["REQUESTER_REMOVED"]
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


# ---- F5: hard projection capacity -------------------------------------------------------


def test_f5_limits_match_the_snapshot_contract():
    fields = SnapshotData.model_fields
    limits = {
        name: next(m.max_length for m in fields[name].metadata if hasattr(m, "max_length"))
        for name in ("devices", "active_commands", "alerts")
    }
    assert limits == {
        "devices": PROJECTION_MAX_DEVICES,
        "active_commands": PROJECTION_MAX_ACTIVE_COMMANDS,
        "alerts": PROJECTION_MAX_ALERTS,
    }
    assert SPECIFIC_CAPACITY + 1 == PROJECTION_MAX_ALERTS  # + ALERT_LIMIT


def _projection(devices):
    return HomeProjection(HOME_ID, 1, UUID(int=1), frozenset(devices))


def test_f5_device_capacity_boundary():
    with pytest.raises(ProjectionCapacityError):
        _projection(f"d{i}" for i in range(PROJECTION_MAX_DEVICES + 1))
    assert len(_projection(f"d{i}" for i in range(PROJECTION_MAX_DEVICES)).device_ids) == 200


def test_f5_active_command_capacity_is_enforced_at_mutation_and_recovers():
    """Real ControlService: the 501st active command fails the projection closed (never a
    truncated snapshot); once the backlog shrinks the home rebuilds and admits again."""

    async def body():
        hub = EventHub(stream_ids=iter(UUID(int=i) for i in range(1, 99)).__next__)
        control, _, store, clock = await setup(MemoryCommandStore(), hub)
        service = RealtimeService(hub, control, store, monotonic=clock.mono)
        assert await service.hydrate(HOME_ID)
        for index in range(PROJECTION_MAX_ACTIVE_COMMANDS):
            await control.submit(_member(index), HEATER_ON)  # each waits for confirmation
        attachment = hub.attach(HOME_ID, "s")
        assert len(attachment.snapshot.data.active_commands) == 500
        extra = await control.submit(MEMBER, HEATER_ON)  # 501st
        assert attachment.subscription.closed is CloseReason.STREAM_RESET
        await asyncio.sleep(0)  # coalesced rebuild attempt
        assert hub.status(HOME_ID).state is HomeState.UNAVAILABLE
        assert hub.status(HOME_ID).reason == "PROJECTION_CAPACITY"
        with pytest.raises(AdmissionError) as err:
            hub.attach(HOME_ID, "s2")
        assert err.value.reason == "PROJECTION_UNAVAILABLE"
        # Repeated checks while over capacity only count; they never build summaries.
        calls = {"n": 0}
        original = control.active_command_summaries

        def counting(home_id):
            calls["n"] += 1
            return original(home_id)

        control.active_command_summaries = counting
        for _ in range(5):
            assert not hub.check(HOME_ID)
        assert calls["n"] == 0
        await control.confirm(OWNER, extra.id, approve=False)  # back to 500
        assert hub.check(HOME_ID)
        assert len(hub.attach(HOME_ID, "s3").snapshot.data.active_commands) == 500

    asyncio.run(body())


# ---- F6: storage health versus unresolved outcomes --------------------------------------


async def _hydrated(store):
    hub = EventHub(stream_ids=iter(UUID(int=i) for i in range(1, 99)).__next__)
    control, sim, store, clock = await setup(store, hub)
    service = RealtimeService(hub, control, store, monotonic=clock.mono, reconcile_s=5)
    assert await service.hydrate(HOME_ID)
    return control, hub, service, store, clock


def test_f6_success_of_b_does_not_resolve_unsaved_a():
    async def body():
        control, hub, _, store, _ = await _hydrated(GatedStore())
        a = await control.submit(MEMBER, HEATER_ON)
        store.fail_saves = True
        await control.confirm(OWNER, a.id, approve=False)  # A's outcome cannot be saved
        store.fail_saves = False
        b = await control.submit(MEMBER, LIGHT_ON)
        await control.wait_until_terminal(b.id, 2)
        assert (await store.get(b.id)).status is CommandStatus.SUCCEEDED
        assert control.storage_alert(HOME_ID) is not None  # A is still unresolved
        assert control.unsaved_count(HOME_ID) == 1
        # Projection rebuild re-derives the alert from runtime state.
        assert hub.rebuild(HOME_ID)
        snap = hub.attach(HOME_ID, "s").snapshot
        assert [a.code for a in snap.data.alerts] == ["STORAGE_DEGRADED"]

    asyncio.run(body())


def test_f6_multiple_unresolved_outcomes_resolve_only_when_all_are_reconciled():
    async def body():
        control, hub, service, store, clock = await _hydrated(GatedStore())
        pending = [await control.submit(_member(index), HEATER_ON) for index in range(3)]
        store.fail_saves = True
        for record in pending:
            await control.confirm(OWNER, record.id, approve=False)
        assert control.unsaved_count(HOME_ID) == 3
        await service.tick()  # starts the back-off; nothing written yet
        clock.advance(5)
        store.fail_saves = True
        await service.tick()  # reconcile attempt fails: still degraded, retried later
        assert control.unsaved_count(HOME_ID) == 3 and control.storage_alert(HOME_ID)
        store.fail_saves = False
        clock.advance(5)
        service.reconcile_batch = 2
        await service.tick()  # partial: two of three
        assert control.unsaved_count(HOME_ID) == 1 and control.storage_alert(HOME_ID)
        clock.advance(5)
        await service.tick()
        assert control.unsaved_count(HOME_ID) == 0 and control.storage_alert(HOME_ID) is None
        assert {(await store.get(r.id)).status for r in pending} == {CommandStatus.CANCELLED}

    asyncio.run(body())


def test_f6_reconcile_never_resends_device_commands():
    async def body():
        control, _, service, store, clock = await _hydrated(GatedStore())
        record = await control.submit(MEMBER, LIGHT_ON)
        store.fail_saves = True
        await control.wait_until_terminal(record.id, 2)
        store.fail_saves = False
        gateway = control.gateways["simulator"]
        sent = list(gateway.sent)
        assert control.unsaved_count(HOME_ID) >= 1
        assert await control.reconcile_unsaved() >= 1
        assert gateway.sent == sent  # durable rewrite only
        assert (await store.get(record.id)).status is CommandStatus.SUCCEEDED

    asyncio.run(body())


def test_f6_tracking_overflow_keeps_the_alert_until_restart(monkeypatch):
    async def body():
        from smarthome.control import execution

        monkeypatch.setattr(execution, "UNSAVED_LIMIT", 1)
        control, _, _, store, _ = await _hydrated(GatedStore())
        pending = [await control.submit(_member(index), HEATER_ON) for index in range(2)]
        store.fail_saves = True
        for record in pending:
            await control.confirm(OWNER, record.id, approve=False)
        store.fail_saves = False
        assert control.durable_state_uncertain(HOME_ID)
        assert await control.reconcile_unsaved() == 1
        assert control.unsaved_count() == 0
        assert control.storage_alert(HOME_ID) is not None  # which outcome is missing is unknown

    asyncio.run(body())
