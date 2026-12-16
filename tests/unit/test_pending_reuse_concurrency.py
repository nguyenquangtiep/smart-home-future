"""Duplicate approval reuse under concurrency on one active instance (M-02).

A store whose audit write yields to the event loop forces a second submit to run while the first
request is still being recorded. The awaiting request must already be published, so the second
submit reuses it instead of creating a second approval. Simulator devices only.
"""

import asyncio

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.memory import MemoryCommandStore

MEMBER = Actor(user_id="user-member", home_id=HOME_ID, role=Role.MEMBER)
UNLOCK = CommandRequest(
    device_id="dev-front-lock", capability=CapabilityKind.LOCK, value="unlocked"
)


class SlowAuditStore(MemoryCommandStore):
    """Yields to the event loop on every audit write, as a real database round trip would."""

    async def append_audit(self, event):
        await asyncio.sleep(0.01)
        return await super().append_audit(event)


def test_duplicate_submitted_while_the_first_audit_is_pending_reuses_it() -> None:
    async def body() -> None:
        sim = SimulatorGateway(latency_s=0.02)
        home, members, devices = build_demo_home()
        store = SlowAuditStore()
        control = ControlService(
            [home],
            members,
            devices,
            {"simulator": sim},
            store=store,
            verify_timeout_s=0.2,
            dispatch_timeout_s=0.1,
        )
        for device_id, values in INITIAL_STATE.items():
            await sim.report(device_id, values)

        first, second = await asyncio.gather(
            control.submit_command(MEMBER, UNLOCK),
            control.submit_command(MEMBER, UNLOCK),
        )
        assert first.record.id == second.record.id
        assert first.record.status is CommandStatus.AWAITING_CONFIRMATION
        assert sorted([first.reused, second.reused]) == [False, True]
        # One approval exists, durably and in the runtime, and nothing was sent.
        assert [r.id for r in await control.pending_confirmations(HOME_ID)] == [first.record.id]
        stored = await store.get(first.record.id)
        assert stored is not None and stored.status is CommandStatus.AWAITING_CONFIRMATION
        assert sim.sent == []

    asyncio.run(body())
