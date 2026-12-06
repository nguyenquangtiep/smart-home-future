"""S2-03 review follow-up F11: the approver is re-checked after the durable claim.

The owner can be demoted or removed while the confirmation claim is pending in the store (a
worker thread with PostgreSQL). The approval must then fail closed: REJECTED, never dispatched,
never audited as approved. F4's guard, conditional writes and single winner stay intact.
Interleavings are forced with the GatedStore gates, never with sleeps.
"""

import asyncio

import pytest
from tests.unit.test_s2_foundation_followups import (
    HEATER,
    HEATER_ON,
    MEMBER,
    OWNER,
    actions,
    setup,
    until,
)

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import StoreUnavailableError
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role
from smarthome.domain.models import Member


async def _claim_pending(control, store):
    """Submit a heater command, start an owner approval and stop it after the claim commits."""
    record = await control.submit(MEMBER, HEATER_ON)
    assert record.status is CommandStatus.AWAITING_CONFIRMATION
    store.claim_gate = asyncio.Event()
    approval = asyncio.ensure_future(control.confirm(OWNER, record.id, approve=True))
    await store.claim_committed.wait()
    return record, approval


@pytest.mark.parametrize("change", ["demoted", "removed"])
def test_f11_approver_losing_owner_role_during_the_claim_fails_closed(change):
    async def body():
        control, sim, store, _ = await setup()
        record, approval = await _claim_pending(control, store)
        if change == "demoted":
            control.membership.set(
                Member(user_id=OWNER.user_id, home_id=HOME_ID, display_name="O", role=Role.MEMBER)
            )
        else:
            control.membership.remove(HOME_ID, OWNER.user_id)
        store.claim_gate.set()
        result = await approval
        assert result.status is CommandStatus.REJECTED
        assert [r.code for r in result.reasons] == ["APPROVER_NOT_AUTHORIZED"]
        assert not [s for s in sim.sent if s[0] == HEATER]  # no physical side effect
        stored = await store.get(record.id)
        assert stored is not None and stored.status is CommandStatus.REJECTED
        audit = await actions(store, record.id)
        assert "confirmation.forbidden" in audit and "confirmation.approved" not in audit
        assert audit.count("command.rejected") == 1
        assert record.id not in control._deciding

    asyncio.run(body())


def test_f11_approver_still_owner_after_the_claim_dispatches_once():
    async def body():
        control, sim, store, _ = await setup()
        record, approval = await _claim_pending(control, store)
        store.claim_gate.set()
        await approval
        # The simulator answers after a real 10 ms latency: wait on wall time, not loop turns.
        async with asyncio.timeout(5):
            while record.status is not CommandStatus.SUCCEEDED:
                await asyncio.sleep(0.005)
        assert len([s for s in sim.sent if s[0] == HEATER]) == 1
        assert "confirmation.approved" in await actions(store, record.id)

    asyncio.run(body())


def test_f11_rejection_is_not_reauthorized_and_never_dispatches():
    async def body():
        control, sim, store, _ = await setup()
        record = await control.submit(MEMBER, HEATER_ON)
        store.claim_gate = asyncio.Event()
        rejection = asyncio.ensure_future(control.confirm(OWNER, record.id, approve=False))
        await store.claim_committed.wait()
        control.membership.remove(HOME_ID, OWNER.user_id)
        store.claim_gate.set()
        result = await rejection
        assert result.status is CommandStatus.CANCELLED
        assert [r.code for r in result.reasons] == ["REJECTED_BY_OWNER"]
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f11_lookup_failure_after_the_claim_rejects_without_dispatch():
    class Broken:
        def __init__(self, inner):
            self.inner, self.broken = inner, False

        async def get(self, home_id, user_id):
            if self.broken:
                raise OSError("membership database unavailable")
            return await self.inner.get(home_id, user_id)

    async def body():
        control, sim, store, _ = await setup()
        control.membership = Broken(control.membership)
        record, approval = await _claim_pending(control, store)
        control.membership.broken = True
        store.claim_gate.set()
        with pytest.raises(StoreUnavailableError):
            await approval
        assert record.status is CommandStatus.REJECTED
        assert [r.code for r in record.reasons] == ["AUTHORIZATION_UNAVAILABLE"]
        assert not [s for s in sim.sent if s[0] == HEATER]

    asyncio.run(body())


def test_f11_cancellation_during_reauthorization_cancels_without_dispatch():
    class Slow:
        def __init__(self, inner):
            self.inner = inner
            self.gate: asyncio.Event | None = None
            self.entered = asyncio.Event()

        async def get(self, home_id, user_id):
            if self.gate is not None:
                self.entered.set()
                await self.gate.wait()
            return await self.inner.get(home_id, user_id)

    async def body():
        control, sim, store, _ = await setup()
        slow = control.membership = Slow(control.membership)
        record, approval = await _claim_pending(control, store)
        slow.gate = asyncio.Event()
        store.claim_gate.set()
        await slow.entered.wait()
        approval.cancel()
        with pytest.raises(asyncio.CancelledError):
            await approval
        await until(lambda: record.status is CommandStatus.CANCELLED)
        await until(lambda: not control._tasks)
        assert [r.code for r in record.reasons] == ["CONFIRMATION_INTERRUPTED"]
        assert not [s for s in sim.sent if s[0] == HEATER]
        stored = await store.get(record.id)
        assert stored is not None and stored.status is CommandStatus.CANCELLED

    asyncio.run(body())
