"""S2-09 D: interrupted commands are reconciled once, resumably, and never resent.

A storage failure in the middle of the restart reconciliation must not drop the records that were
not yet written, and a retry must neither repeat an audit effect nor a reason already recorded.
"""

import asyncio
from collections.abc import Awaitable, Callable

from ha_home import DEVICES, GW, HOME, all_devices, at, home, members, profile, registry

from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import StateReport
from smarthome.gateway.dispatch import mark_dispatched
from smarthome.persistence.memory import MemoryCommandStore

LIGHT = DEVICES["light"]
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
ON = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=True)
TRUSTED = registry(profile(LIGHT))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


class FlakyStore(MemoryCommandStore):
    """Fails the N-th save after ``arm`` is called, then behaves normally."""

    def __init__(self) -> None:
        super().__init__()
        self.fail_after: int | None = None
        self.saves_seen = 0

    def arm(self, fail_after: int) -> None:
        self.fail_after = fail_after
        self.saves_seen = 0

    async def save(self, record, expected=None):
        if self.fail_after is not None:
            self.saves_seen += 1
            if self.saves_seen == self.fail_after:
                raise OSError("disk full")
        await super().save(record, expected)


class QuickGateway:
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
        mark_dispatched(1)
        self.sent.append(value)
        return "ctx-restart"


def test_storage_failure_keeps_unreconciled_records_and_retry_completes_them() -> None:
    async def body() -> None:
        store, gateway = FlakyStore(), QuickGateway()
        devices = all_devices()
        control = ControlService(
            [home()],
            members(),
            devices,
            {GW: gateway},
            store=store,
            dispatch_timeout_s=0.05,
            verify_timeout_s=0.05,
            reliability_profiles=TRUSTED.approved(devices),
        )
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
        records = []
        for _ in range(3):
            record = await control.submit(OWNER, ON)
            await control.wait_until_terminal(record.id, 2.0)  # the device is free again
            records.append(record)
        # Three finished commands, handed to the restart reconciliation as interrupted ones.
        control._interrupted = list(records)
        audited: list[str] = []
        original_audit = control._audit

        async def spy(record, action, **kwargs):
            if action == "command.reconciled":
                audited.append(record.id)
            await original_audit(record, action, **kwargs)

        control._audit = spy  # type: ignore[method-assign]
        store.arm(fail_after=2)  # the second durable write fails
        await control.reconcile_interrupted(synced_gateways=None)
        assert [r.id for r in control._interrupted] == [records[1].id, records[2].id]
        assert audited == [records[0].id]  # the first record is done and audited once
        store.fail_after = None
        await control.reconcile_interrupted(synced_gateways=None)
        assert control._interrupted == []
        assert audited == [records[0].id, records[1].id, records[2].id]  # each exactly once
        for record in records:
            codes = [r.code for r in record.reasons if r.code.endswith("AFTER_RESTART")]
            assert len(codes) == 1  # never a duplicate reconciliation reason
        assert len(gateway.sent) == 3  # reconciliation never transmitted anything

    run(body)
