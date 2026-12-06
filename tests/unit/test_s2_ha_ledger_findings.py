"""S2-07 targeted protocol/ledger findings F17-F20 (no network; fake socket and clocks).

* F17: monotonic deletion watermarks, bounded entities/tombstones/conflicts, no eviction.
* F18: one absolute deadline per request (send + reply wait), nothing sent when exhausted.
* F19: receipt metadata stamped at ingress by the receive loop, not when the caller resumes.
* F20: explicit ``new_state: null`` vs missing/malformed ``new_state``; non-finite JSON numbers.
"""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from smarthome.gateway.ha import protocol
from smarthome.gateway.ha.client import EpochFailure, HaSession
from smarthome.gateway.ha.gateway import HaStateLedger, LedgerOutcome
from smarthome.gateway.ha.protocol import (
    HaEntityState,
    HaSnapshot,
    HaStateChange,
    ProtocolError,
    Receipt,
    RequestError,
)
from smarthome.gateway.lifecycle import GatewayFailure

T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def state(entity: str, value: str, updated: float, epoch: int = 1) -> HaEntityState:
    return HaEntityState(entity, value, {}, at(updated), at(updated), None, epoch, 1, T0)


def change(
    entity: str, new: HaEntityState | None, fired: float, epoch: int = 1, seq: int = 1
) -> HaStateChange:
    return HaStateChange(entity, new, at(fired), epoch, seq, T0)


# ---- F17: tombstones and bounds -------------------------------------------------------------


def test_f17_older_tombstone_never_lowers_the_deletion_watermark() -> None:
    ledger = HaStateLedger()
    ledger.epoch = 1
    assert ledger._apply(change("light.a", None, 20)).outcome is LedgerOutcome.REMOVED
    assert ledger._apply(change("light.a", None, 10)).outcome is LedgerOutcome.OLDER
    assert ledger.removed["light.a"] == at(20)  # old code replaced it with the older 10
    assert ledger._apply(change("light.a", None, 20)).outcome is LedgerOutcome.DUPLICATE
    # A state not newer than the watermark never resurrects the entity.
    assert ledger._apply(change("light.a", state("light.a", "on", 15), 15)).outcome is (
        LedgerOutcome.OLDER
    )
    assert ledger._apply(change("light.a", state("light.a", "on", 20), 20)).outcome is (
        LedgerOutcome.OLDER
    )
    assert "light.a" not in ledger.entities
    # A genuinely newer state re-adds it; the state itself now guards against older data.
    assert ledger._apply(change("light.a", state("light.a", "on", 25), 25)).outcome is (
        LedgerOutcome.APPLIED
    )
    assert "light.a" not in ledger.removed
    assert ledger._apply(change("light.a", state("light.a", "off", 22), 22)).outcome is (
        LedgerOutcome.OLDER
    )


def test_f17_tombstone_older_than_current_state_is_ignored() -> None:
    ledger = HaStateLedger()
    ledger.epoch = 1
    ledger._apply(change("light.a", state("light.a", "on", 30), 30))
    assert ledger._apply(change("light.a", None, 29)).outcome is LedgerOutcome.OLDER
    assert "light.a" in ledger.entities and "light.a" not in ledger.removed


def test_f17_tombstones_are_bounded_and_never_evicted() -> None:
    ledger = HaStateLedger(max_entities=10, max_tombstones=2)
    ledger.epoch = 1
    ledger._apply(change("light.a", None, 1))
    ledger._apply(change("light.b", None, 1))
    ledger._apply(change("light.a", None, 5))  # raising an existing watermark needs no room
    with pytest.raises(EpochFailure) as info:
        ledger._apply(change("light.c", None, 1))
    assert info.value.failure is GatewayFailure.BUFFER_OVERFLOW
    assert ledger.removed == {"light.a": at(5), "light.b": at(1)}  # nothing evicted


def test_f17_entities_are_bounded_and_conflicts_stay_a_subset() -> None:
    ledger = HaStateLedger(max_entities=2)
    ledger.epoch = 1
    ledger._apply(change("light.a", state("light.a", "on", 1), 1))
    ledger._apply(change("light.b", state("light.b", "on", 1), 1))
    with pytest.raises(EpochFailure):
        ledger._apply(change("light.c", state("light.c", "on", 1), 1))
    # Same timestamp, different content: conflict marked, stored revision kept.
    result = ledger._apply(change("light.a", state("light.a", "off", 1), 1))
    assert result.outcome is LedgerOutcome.CONFLICT and ledger.entities["light.a"].state == "on"
    assert set(ledger.conflicts) <= set(ledger.entities)
    # A newer revision clears the conflict; a removal clears it too.
    ledger._apply(change("light.a", state("light.a", "off", 2), 2))
    assert "light.a" not in ledger.conflicts
    ledger._apply(change("light.b", state("light.b", "off", 1), 1))
    ledger._apply(change("light.b", None, 3))
    assert ledger.conflicts == {}


def test_f17_snapshot_larger_than_the_ledger_bound_ends_the_epoch() -> None:
    async def body() -> None:
        ledger = HaStateLedger(max_entities=1)
        entities = {e: state(e, "on", 1) for e in ("light.a", "light.b")}
        with pytest.raises(EpochFailure):
            await ledger.apply_snapshot(HaSnapshot(1, entities, 1, T0, 1))

    run(body)


def test_f17_buffered_events_merge_by_revision_and_old_epochs_never_write() -> None:
    async def body() -> None:
        ledger = HaStateLedger()
        snap = HaSnapshot(
            2,
            {"light.a": state("light.a", "on", 10, 2), "light.b": state("light.b", "on", 10, 2)},
            5,
            T0,
            1,
            buffered=(
                change("light.a", state("light.a", "off", 9, 2), 9, 2, 3),  # older: ignored
                change("light.b", None, 11, 2, 4),  # newer tombstone: removes
                change("light.b", state("light.b", "on", 10, 2), 10, 2, 6),  # stale: no revive
            ),
        )
        await ledger.apply_snapshot(snap)
        assert ledger.entities["light.a"].state == "on"
        assert "light.b" not in ledger.entities and ledger.removed["light.b"] == at(11)
        await ledger.apply_change(change("light.a", state("light.a", "off", 50, 1), 50, 1))
        assert ledger.entities["light.a"].state == "on"  # epoch 1 never writes into epoch 2

    run(body)


# ---- fake socket for F18/F19 ----------------------------------------------------------------


class FakeWs:
    """Scriptable socket: ``send`` can be slow; replies are queued by the test."""

    def __init__(self, send_delay: float = 0.0) -> None:
        self.send_delay = send_delay
        self.sent: list[dict[str, Any]] = []
        self.inbox: asyncio.Queue[str] = asyncio.Queue()

    async def send(self, raw: str) -> None:
        await asyncio.sleep(self.send_delay)
        self.sent.append(json.loads(raw))

    async def recv(self) -> str:
        return await self.inbox.get()

    async def close(self) -> None:
        return None


class StepClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


def session_for(ws: FakeWs, clock: Callable[[], datetime] | None = None) -> HaSession:
    events: list[tuple[dict[str, Any], int, Receipt]] = []
    session = HaSession(
        ws,
        1,
        on_event=lambda m, size, r: events.append((m, size, r)),
        clock=clock or StepClock(),
    )
    session.events = events  # type: ignore[attr-defined]
    return session


# ---- F18: absolute deadlines ----------------------------------------------------------------


def test_f18_slow_send_consumes_the_reply_budget() -> None:
    async def body() -> None:
        ws = FakeWs(send_delay=0.3)
        session = session_for(ws)
        session.start_receiving()

        async def reply_late() -> None:
            while not ws.sent:
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.3)  # 0.3 send + 0.3 reply > 0.5 total
            await ws.inbox.put(json.dumps({"id": 1, "type": "result", "success": True}))

        replier = asyncio.ensure_future(reply_late())
        with pytest.raises(RequestError, match="REQUEST_TIMEOUT"):
            await session.request({"type": "get_states"}, expect="result", timeout=0.5)
        await replier
        assert len(ws.sent) == 1  # never resent
        assert session.registry.outstanding == 0
        await session.close()

    run(body)


def test_f18_delayed_reply_within_the_shared_budget_succeeds() -> None:
    async def body() -> None:
        ws = FakeWs(send_delay=0.05)
        session = session_for(ws)
        session.start_receiving()

        async def reply() -> None:
            while not ws.sent:
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.1)
            await ws.inbox.put(json.dumps({"id": 1, "type": "result", "success": True}))

        replier = asyncio.ensure_future(reply())
        result = await session.request({"type": "get_states"}, expect="result", timeout=1.0)
        await replier
        assert result is not None and result.message["success"] is True
        await session.close()

    run(body)


def test_f18_exhausted_deadline_sends_nothing() -> None:
    async def body() -> None:
        ws = FakeWs()
        session = session_for(ws)
        session.start_receiving()
        with pytest.raises(RequestError, match="REQUEST_TIMEOUT"):
            await session.request({"type": "ping"}, expect="pong", deadline=time.monotonic() - 0.01)
        with pytest.raises(EpochFailure) as info:
            await session.subscribe_state_changed(deadline=time.monotonic() - 0.01)
        assert info.value.failure is GatewayFailure.SYNC_TIMEOUT
        assert ws.sent == [] and session.registry.outstanding == 0
        await session.close()

    run(body)


def test_f18_cancellation_cleans_up_without_resend() -> None:
    async def body() -> None:
        ws = FakeWs()
        session = session_for(ws)
        session.start_receiving()
        task = asyncio.ensure_future(
            session.request({"type": "get_states"}, expect="result", timeout=5)
        )
        while not ws.sent:
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert session.registry.outstanding == 0 and len(ws.sent) == 1
        # The late reply is ignored and counted, never routed to another request.
        await ws.inbox.put(json.dumps({"id": 1, "type": "result", "success": True}))
        await asyncio.sleep(0.05)
        assert session.registry.ignored == 1
        await session.close()

    run(body)


# ---- F19: receipt at ingress ----------------------------------------------------------------


def test_f19_result_keeps_its_ingress_receipt_while_later_events_arrive() -> None:
    async def body() -> None:
        ws = FakeWs()
        clock = StepClock()
        session = session_for(ws, clock)
        session.subscription_id = 7
        session.start_receiving()
        task = asyncio.ensure_future(
            session.request({"type": "get_states"}, expect="result", timeout=5)
        )
        while not ws.sent:
            await asyncio.sleep(0)
        # The result and two events arrive back to back, before the caller resumes.
        await ws.inbox.put(json.dumps({"id": 1, "type": "result", "success": True, "result": []}))
        for n in range(2):
            await ws.inbox.put(json.dumps({"id": 7, "type": "event", "event": {"n": n}}))
        await asyncio.sleep(0.05)
        reply = await task
        assert reply is not None and reply.receipt is not None
        events = session.events  # type: ignore[attr-defined]
        assert [r.seq for _, _, r in events] == [2, 3]
        assert reply.receipt.seq == 1  # stamped when the frame arrived, not when read
        assert reply.receipt.at < events[0][2].at < clock.now
        assert reply.receipt.mono <= events[0][2].mono
        await session.close()

    run(body)


def test_f19_parsed_state_keeps_the_receipt_not_processing_time() -> None:
    receipt = Receipt(4, at(100), 12.5)
    message = {
        "type": "event",
        "event": {
            "event_type": "state_changed",
            "time_fired": at(1).isoformat(),
            "data": {
                "entity_id": "light.a",
                "new_state": {
                    "entity_id": "light.a",
                    "state": "on",
                    "attributes": {},
                    "last_updated": at(1).isoformat(),
                    "last_changed": at(1).isoformat(),
                },
            },
        },
    }
    parsed = protocol.parse_state_changed(
        message,
        epoch=1,
        received_seq=receipt.seq,
        received_at=receipt.at,
        received_mono=receipt.mono,
        size=10,
    )
    assert parsed.new_state is not None
    assert (parsed.received_seq, parsed.received_at, parsed.received_mono) == (4, at(100), 12.5)
    # The entity revision time stays the HA time, independent of the backend receipt.
    assert parsed.new_state.last_updated == at(1) and parsed.new_state.received_mono == 12.5


# ---- F20: explicit null vs missing/malformed ------------------------------------------------


def _event(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "event",
        "event": {"event_type": "state_changed", "time_fired": at(1).isoformat(), "data": data},
    }


def test_f20_explicit_null_is_a_tombstone_but_missing_is_a_protocol_error() -> None:
    kwargs: dict[str, Any] = {"epoch": 1, "received_seq": 1, "received_at": T0, "size": 1}
    tomb = protocol.parse_state_changed(
        _event({"entity_id": "light.a", "new_state": None}), **kwargs
    )
    assert tomb.new_state is None
    with pytest.raises(ProtocolError, match="INVALID_EVENT"):
        protocol.parse_state_changed(_event({"entity_id": "light.a"}), **kwargs)
    for malformed in ("on", 1, [], {"entity_id": "light.a", "state": "on"}):
        with pytest.raises(ProtocolError):
            protocol.parse_state_changed(
                _event({"entity_id": "light.a", "new_state": malformed}), **kwargs
            )


@pytest.mark.parametrize(
    "raw",
    [
        '{"type": "event", "value": NaN}',
        '{"type": "event", "value": Infinity}',
        '{"type": "event", "value": -Infinity}',
        '{"type": "event", "value": 1e999}',
    ],
)
def test_f20_non_finite_json_numbers_are_refused_at_the_protocol_boundary(raw: str) -> None:
    with pytest.raises(ProtocolError, match="MALFORMED_JSON"):
        protocol.parse_message(raw)
    assert protocol.parse_message('{"type": "event", "value": 1.5e3}')["value"] == 1500.0
