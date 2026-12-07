"""S2-09 F25: the transmission boundary sits in the controlled send path.

``HaSession._transmit`` takes the per-epoch send lock and only then runs the gate (``prepare``)
immediately before the frame is written. These tests use a fake WebSocket that records every
frame written; a true HA server is not needed to prove *local* ordering. A written frame is not
proof that Home Assistant received or executed the command.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from smarthome.gateway.ha.client import EpochFailure, HaSession, TransmissionRefused
from smarthome.gateway.ha.protocol import RequestError
from smarthome.gateway.lifecycle import GatewayFailure


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


class FakeWs:
    """Records each frame at the moment the write completes. ``gate`` (optional) delays a write
    so a test can interleave another coroutine before the frame leaves."""

    def __init__(self) -> None:
        self.frames: list[str] = []
        self.gate: asyncio.Event | None = None
        self.writes_started = asyncio.Event()
        self.transport = None

    async def send(self, frame: str) -> None:
        self.writes_started.set()
        if self.gate is not None:
            await self.gate.wait()
        self.frames.append(frame)

    async def recv(self):  # the receive loop is not started in these tests
        await asyncio.Event().wait()

    async def close(self) -> None:
        return None


def session(ws: FakeWs) -> HaSession:
    return HaSession(ws, 1, on_event=lambda *a: None)


def test_gate_refusal_writes_no_frame_and_is_definite() -> None:
    async def body() -> None:
        ws = FakeWs()
        ha = session(ws)

        def refuse() -> None:
            raise TransmissionRefused("NOT_ELIGIBLE")

        with pytest.raises(TransmissionRefused):
            await ha.request({"type": "call_service"}, expect="result", timeout=1, prepare=refuse)
        assert ws.frames == []
        assert ha.registry.outstanding == 0  # the reply slot is released

    run(body)


def test_gate_runs_after_the_lock_and_immediately_before_the_write() -> None:
    async def body() -> None:
        ws = FakeWs()
        ha = session(ws)
        order: list[str] = []
        ws.gate = asyncio.Event()

        def gate_for(name: str) -> Callable[[], None]:
            def gate() -> None:
                order.append(f"gate:{name}")

            return gate

        first = asyncio.ensure_future(
            ha.request({"type": "a"}, expect="result", timeout=2, prepare=gate_for("first"))
        )
        await ws.writes_started.wait()  # the first write holds the lock
        second = asyncio.ensure_future(
            ha.request({"type": "b"}, expect="result", timeout=2, prepare=gate_for("second"))
        )
        await asyncio.sleep(0.02)
        # The second gate has not run: it cannot open while another write holds the lock.
        assert order == ["gate:first"]
        ws.gate.set()  # the first write completes; the second may now take the lock
        await asyncio.sleep(0.02)
        assert order == ["gate:first", "gate:second"]  # second gate ran only after the first write
        assert len(ws.frames) == 2  # each frame was written exactly once, in order
        first.cancel()  # the fake never replies: stop waiting for the replies
        second.cancel()
        await asyncio.gather(first, second, return_exceptions=True)

    run(body)


def test_session_failure_while_waiting_for_the_lock_refuses_the_queued_write() -> None:
    async def body() -> None:
        ws = FakeWs()
        ha = session(ws)
        ws.gate = asyncio.Event()
        gate_ran: list[str] = []
        holder = asyncio.ensure_future(ha.request({"type": "a"}, expect="result", timeout=2))
        await ws.writes_started.wait()
        queued = asyncio.ensure_future(
            ha.request(
                {"type": "b"},
                expect="result",
                timeout=2,
                prepare=lambda: gate_ran.append("b"),
            )
        )
        await asyncio.sleep(0.02)  # queued behind the lock
        ha.fail(EpochFailure(GatewayFailure.CONNECTION_LOST))  # the epoch dies before the write
        ws.gate.set()
        results = await asyncio.gather(holder, queued, return_exceptions=True)
        assert gate_ran == []  # the boundary never opened for the dead epoch
        assert any(isinstance(r, EpochFailure | RequestError) for r in results)
        assert all(frame != '{"type": "b"}' for frame in ws.frames)

    run(body)


def test_cancelled_before_the_write_never_transmits_later() -> None:
    async def body() -> None:
        ws = FakeWs()
        ha = session(ws)
        ws.gate = asyncio.Event()
        holder = asyncio.ensure_future(ha.request({"type": "a"}, expect="result", timeout=2))
        await ws.writes_started.wait()
        queued = asyncio.ensure_future(
            ha.request({"type": "b"}, expect="result", timeout=2, prepare=lambda: None)
        )
        await asyncio.sleep(0.02)
        queued.cancel()  # the caller goes away while the frame still waits for the lock
        with pytest.raises(asyncio.CancelledError):
            await queued
        ws.gate.set()
        holder.cancel()
        await asyncio.gather(holder, return_exceptions=True)
        await asyncio.sleep(0.02)
        assert all("b" not in frame for frame in ws.frames)  # no late transmission

    run(body)


def test_write_delayed_past_the_deadline_is_a_timeout_not_a_refusal() -> None:
    async def body() -> None:
        ws = FakeWs()
        ws.gate = asyncio.Event()  # never released: the write hangs
        ha = session(ws)
        opened: list[str] = []
        with pytest.raises(RequestError) as info:
            await ha.request(
                {"type": "x"},
                expect="result",
                timeout=0.05,
                prepare=lambda: opened.append("gate"),
            )
        assert info.value.code == "REQUEST_TIMEOUT"
        # The gate opened before the write hung: the caller must treat the outcome as unknown
        # (the gateway maps this to GatewayOutcomeUnknown), never as a refusal.
        assert opened == ["gate"]
        assert ws.frames == []

    run(body)
