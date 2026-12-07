"""S2-09 D: interrupted commands are reconciled once, resumably, and never resent.

A storage failure in the middle of the restart reconciliation must not drop the records that were
not yet written, and a retry must neither repeat an audit effect nor a reason already recorded.
"""

import asyncio
import contextlib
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
            return await original_audit(record, action, **kwargs)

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


class AuditFlakyStore(FlakyStore):
    """Also fails the next audit append on request."""

    def __init__(self) -> None:
        super().__init__()
        self.audit_failures = 0
        self.audited: list[str] = []

    async def append_audit(self, event):
        if event.action == "command.reconciled":
            if self.audit_failures:
                self.audit_failures -= 1
                raise OSError("audit disk unavailable")
            self.audited.append(event.command_id)
        await super().append_audit(event)


def _restart_control(store, gateway=None, retry_base_s: float = 0.01) -> ControlService:
    devices = all_devices()
    return ControlService(
        [home()],
        members(),
        devices,
        {GW: gateway or QuickGateway()},
        store=store,
        dispatch_timeout_s=0.05,
        verify_timeout_s=0.05,
        reliability_profiles=TRUSTED.approved(devices),
        reconcile_retry_base_s=retry_base_s,
    )


async def _finished_commands(control: ControlService, count: int) -> list:
    records = []
    for _ in range(count):
        record = await control.submit(OWNER, ON)
        await control.wait_until_terminal(record.id, 2.0)
        records.append(record)
    return records


def test_reconciliation_decision_is_final_across_a_retry() -> None:
    """A device that changes between attempts must not add a second, contradictory reason."""

    async def body() -> None:
        store = AuditFlakyStore()
        control = _restart_control(store)
        records = await _finished_commands(control, 1)
        control._interrupted = list(records)
        decisions = iter(
            [
                ("STATE_MATCHES_AFTER_RESTART", "first"),
                ("STATE_DIFFERS_AFTER_RESTART", "second"),
            ]
        )
        control._restart_state = lambda record, synced: next(decisions)  # type: ignore[method-assign]
        store.audit_failures = 1  # the audit of the first attempt fails after the write
        await control.reconcile_interrupted(synced_gateways=None)
        assert len(control._interrupted) == 1  # not reported as complete
        await asyncio.sleep(0.1)  # the bounded retry runs
        assert control._interrupted == []
        codes = [r.code for r in records[0].reasons if r.code.endswith("AFTER_RESTART")]
        assert codes == ["STATE_MATCHES_AFTER_RESTART"]  # one decision, the first one
        assert store.audited == [records[0].id]  # audited exactly once

    run(body)


def test_failed_audit_is_retried_and_never_reported_complete() -> None:
    async def body() -> None:
        store = AuditFlakyStore()
        control = _restart_control(store)
        records = await _finished_commands(control, 2)
        control._interrupted = list(records)
        store.audit_failures = 2
        await control.reconcile_interrupted(synced_gateways=None)
        assert len(control._interrupted) == 2
        await asyncio.sleep(0.3)
        assert control._interrupted == []
        assert sorted(store.audited) == sorted(r.id for r in records)

    run(body)


def test_concurrent_reconciliation_attempts_audit_each_record_once() -> None:
    async def body() -> None:
        store = AuditFlakyStore()
        control = _restart_control(store)
        records = await _finished_commands(control, 3)
        control._interrupted = list(records)
        await asyncio.gather(
            control.reconcile_interrupted(synced_gateways=None),
            control.reconcile_interrupted(synced_gateways=None),
        )
        assert control._interrupted == []
        assert sorted(store.audited) == sorted(r.id for r in records)  # no duplicate audit

    run(body)


def test_cancellation_during_the_reconcile_write_keeps_the_record_queued() -> None:
    async def body() -> None:
        store = AuditFlakyStore()
        control = _restart_control(store, retry_base_s=5.0)  # keep the retry out of the way
        records = await _finished_commands(control, 1)
        control._interrupted = list(records)
        gate = asyncio.Event()
        original_save = store.save

        async def blocked_save(record, expected=None):
            await gate.wait()
            await original_save(record, expected)

        store.save = blocked_save  # type: ignore[method-assign]
        task = asyncio.ensure_future(control.reconcile_interrupted(synced_gateways=None))
        await asyncio.sleep(0.01)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        assert len(control._interrupted) == 1  # cancellation never drops the record
        store.save = original_save  # type: ignore[method-assign]
        await control.reconcile_interrupted(synced_gateways=None)
        assert control._interrupted == []
        codes = [r.code for r in records[0].reasons if r.code.endswith("AFTER_RESTART")]
        assert len(codes) == 1

    run(body)
