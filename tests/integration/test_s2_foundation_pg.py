"""F4 and F11 on both stores: conditional durable transitions, the confirm/expiry
interleaving and the approver re-check after the durable claim.

Every test runs on the memory store and on a fresh PostgreSQL database (skipped locally
without SMARTHOME_TEST_DATABASE_URL; mandatory in CI). The PostgreSQL claim runs in a worker
thread, so the gate below pauses the caller after the transaction committed, exactly where
the original race opened.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.domain.models import Member
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.base import StaleRecordError
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.persistence.postgres import PostgresCommandStore

OWNER = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
MEMBER = Actor(user_id="user-member", home_id=HOME_ID, role=Role.MEMBER)
HEATER = "dev-water-heater"
HEATER_ON = CommandRequest(device_id=HEATER, capability=CapabilityKind.ON_OFF, value=True)
T0 = datetime(2026, 12, 5, 8, 0, tzinfo=UTC)


def _gated(base: type) -> type:
    class Gated(base):  # type: ignore[misc, valid-type]
        claim_gate: asyncio.Event | None = None
        claim_committed: asyncio.Event | None = None

        async def claim(self, command_id, expected, new_status, confirmed_by, now):
            ok = await super().claim(command_id, expected, new_status, confirmed_by, now)
            if self.claim_committed is not None:
                self.claim_committed.set()
            if self.claim_gate is not None:
                await self.claim_gate.wait()
            return ok

    return Gated


async def _open(kind: str, dsn: str | None):
    if kind == "memory":
        return _gated(MemoryCommandStore)()
    return await _gated(PostgresCommandStore).open(dsn)


@pytest.fixture(params=["memory", "postgres"])
def store_kind(request: pytest.FixtureRequest) -> tuple[str, str | None]:
    if request.param == "postgres":
        return "postgres", request.getfixturevalue("pg_dsn")
    return "memory", None


def _awaiting(command_id: str = "cmd-1") -> CommandRecord:
    return CommandRecord(
        id=command_id,
        home_id=HOME_ID,
        device_id=HEATER,
        capability=CapabilityKind.ON_OFF,
        value=True,
        actor_id=MEMBER.user_id,
        origin=Origin.UI,
        status=CommandStatus.AWAITING_CONFIRMATION,
        created_at=T0,
        updated_at=T0,
        confirmation_expires_at=T0 + timedelta(seconds=120),
    )


def test_conditional_save_contract(store_kind) -> None:
    async def body() -> None:
        store = await _open(*store_kind)
        try:
            record = _awaiting()
            await store.create(record, None, None, T0)
            expired = record.model_copy(
                update={"status": CommandStatus.EXPIRED, "completed_at": T0}
            )
            await store.save(expired, expected=CommandStatus.AWAITING_CONFIRMATION)
            assert (await store.get(record.id)).status is CommandStatus.EXPIRED
            # An outdated runtime record (still awaiting) never revives the terminal row.
            with pytest.raises(StaleRecordError):
                await store.save(record)
            with pytest.raises(StaleRecordError):
                await store.save(expired, expected=CommandStatus.AWAITING_CONFIRMATION)
            await store.save(expired)  # same terminal status: allowed (reconcile)
            assert (await store.get(record.id)).status is CommandStatus.EXPIRED
            # A won claim is not overwritten by an expiry that expected AWAITING.
            other = _awaiting("cmd-2")
            await store.create(other, None, None, T0)
            assert await store.claim(other.id, CommandStatus.AWAITING_CONFIRMATION,
                                     CommandStatus.REQUESTED, OWNER.user_id, T0)  # fmt: skip
            late = other.model_copy(update={"status": CommandStatus.EXPIRED})
            with pytest.raises(StaleRecordError):
                await store.save(late, expected=CommandStatus.AWAITING_CONFIRMATION)
            assert (await store.get(other.id)).status is CommandStatus.REQUESTED
        finally:
            await store.close()

    asyncio.run(body())


def test_claim_versus_scheduler_expiry_single_winner(store_kind) -> None:
    async def body() -> None:
        store = await _open(*store_kind)
        try:
            now = {"t": T0}
            sim = SimulatorGateway(latency_s=0.01, clock=lambda: now["t"])
            home, members, devices = build_demo_home()
            control = ControlService(
                [home], members, devices, {"simulator": sim}, store=store,
                clock=lambda: now["t"], dispatch_timeout_s=0.2, verify_timeout_s=0.5,
            )  # fmt: skip
            for device_id, values in INITIAL_STATE.items():
                await sim.report(device_id, values)
            now["t"] += timedelta(seconds=1)
            record = await control.submit(MEMBER, HEATER_ON)
            store.claim_gate, store.claim_committed = asyncio.Event(), asyncio.Event()
            confirm = asyncio.create_task(control.confirm(OWNER, record.id, approve=True))
            await store.claim_committed.wait()  # durable REQUESTED, caller still suspended
            now["t"] += timedelta(seconds=121)
            await control.expire_due_confirmations()
            assert (await store.get(record.id)).status is CommandStatus.REQUESTED
            store.claim_gate.set()
            result = await confirm
            await control.wait_until_terminal(result.id, 3)
            assert result.status is CommandStatus.SUCCEEDED
            assert (await store.get(record.id)).status is CommandStatus.SUCCEEDED
            audit = [
                e.action for e in await store.list_audit(HOME_ID, 100) if e.command_id == record.id
            ]
            assert "command.expired" not in audit
            assert [s for s in sim.sent if s[0] == HEATER] == [(HEATER, CapabilityKind.ON_OFF,
                                                                True)]  # fmt: skip
        finally:
            await store.close()

    asyncio.run(body())


def test_expiry_wins_then_claim_is_refused_durably(store_kind) -> None:
    async def body() -> None:
        store = await _open(*store_kind)
        try:
            now = {"t": T0}
            sim = SimulatorGateway(latency_s=0.01, clock=lambda: now["t"])
            home, members, devices = build_demo_home()
            control = ControlService(
                [home], members, devices, {"simulator": sim}, store=store,
                clock=lambda: now["t"],
            )  # fmt: skip
            record = await control.submit(MEMBER, HEATER_ON)
            now["t"] += timedelta(seconds=121)
            await control.expire_due_confirmations()
            assert (await store.get(record.id)).status is CommandStatus.EXPIRED
            claimed = await store.claim(
                record.id, CommandStatus.AWAITING_CONFIRMATION, CommandStatus.REQUESTED,
                OWNER.user_id, now["t"],
            )  # fmt: skip
            assert not claimed
            assert not [s for s in sim.sent if s[0] == HEATER]
        finally:
            await store.close()

    asyncio.run(body())


def test_f11_approver_demoted_while_the_durable_claim_is_pending(store_kind) -> None:
    async def body() -> None:
        store = await _open(*store_kind)
        try:
            now = {"t": T0}
            sim = SimulatorGateway(latency_s=0.01, clock=lambda: now["t"])
            home, members, devices = build_demo_home()
            control = ControlService(
                [home], members, devices, {"simulator": sim}, store=store,
                clock=lambda: now["t"], dispatch_timeout_s=0.2, verify_timeout_s=0.5,
            )  # fmt: skip
            for device_id, values in INITIAL_STATE.items():
                await sim.report(device_id, values)
            now["t"] += timedelta(seconds=1)
            record = await control.submit(MEMBER, HEATER_ON)
            store.claim_gate, store.claim_committed = asyncio.Event(), asyncio.Event()
            confirm = asyncio.create_task(control.confirm(OWNER, record.id, approve=True))
            await store.claim_committed.wait()  # durable REQUESTED, caller still suspended
            control.membership.set(  # type: ignore[attr-defined]
                Member(user_id=OWNER.user_id, home_id=HOME_ID, display_name="O", role=Role.MEMBER)
            )
            store.claim_gate.set()
            result = await confirm
            assert result.status is CommandStatus.REJECTED
            assert [r.code for r in result.reasons] == ["APPROVER_NOT_AUTHORIZED"]
            assert (await store.get(record.id)).status is CommandStatus.REJECTED
            assert not [s for s in sim.sent if s[0] == HEATER]
            audit = [
                e.action for e in await store.list_audit(HOME_ID, 100) if e.command_id == record.id
            ]
            assert "confirmation.approved" not in audit and "confirmation.forbidden" in audit
        finally:
            await store.close()

    asyncio.run(body())
