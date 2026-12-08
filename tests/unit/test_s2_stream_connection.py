"""S2-04 connection lifecycle with a deterministic fake WebSocket and the real hub/ControlService.

The fake socket can hold a send open (``send_gate``), the way a slow peer blocks Uvicorn's
``send`` on a full transport buffer, and it asserts that ``close`` never overlaps a ``send``.
Real-socket behaviour (close frames, ping/pong, 1009 from the protocol layer) is covered in
tests/integration/test_s2_stream_uvicorn.py.
"""

import asyncio
import json
import time
from datetime import timedelta

import pytest
from starlette.websockets import WebSocketState
from tests.unit.test_s2_realtime_service import LIGHT, MEMBER, setup

from smarthome.api.routes.stream import StreamConnection, StreamRegistry
from smarthome.api.ws_security import (
    SUBPROTOCOL,
    WsAuthContext,
    WsAuthLimits,
    WsAuthorization,
    WsAuthService,
    WsSubject,
)
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.realtime.hub import EventHub
from smarthome.realtime.limits import RealtimeLimits

ORIGIN = "https://home.example"


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed: tuple[int, str] | None = None
        self.accepted: str | None = None
        self.inbound: asyncio.Queue[dict] = asyncio.Queue()
        self.send_gate: asyncio.Event | None = None
        self.sending = asyncio.Event()
        self.in_send = False
        self.client_state = WebSocketState.CONNECTING

    async def accept(self, subprotocol: str | None = None) -> None:
        self.accepted = subprotocol
        self.client_state = WebSocketState.CONNECTED

    async def send_text(self, text: str) -> None:
        assert self.closed is None, "send after close"
        self.in_send = True
        self.sending.set()
        try:
            if self.send_gate is not None:
                await self.send_gate.wait()  # cancelled here = nothing written (like Uvicorn)
            self.sent.append(text)
        finally:
            self.in_send = False
            self.sending.clear()

    async def receive(self) -> dict:
        return await self.inbound.get()

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        assert not self.in_send, "close raced a send"
        self.closed = (code, reason or "")
        self.client_state = WebSocketState.DISCONNECTED

    def messages(self) -> list[dict]:
        return [json.loads(text) for text in self.sent]


def auth_service(**limits) -> WsAuthService:
    settings = Settings(_env_file=None, environment="test", allowed_origins=(ORIGIN,))
    svc = WsAuthService(settings, WsAuthLimits(**limits))
    svc.bind(None, membership=None)  # type: ignore[arg-type]
    return svc


def authorize(svc: WsAuthService, session: str = "sess-1", idle=None) -> WsAuthorization:
    subject = WsSubject("user-member", session)
    context = WsAuthContext(HOME_ID, "user-member", Role.MEMBER, svc.session_key(subject))
    auth = WsAuthorization(svc, subject, context, now_mono=svc.monotonic(), now_wall=svc.clock(),
                           absolute_expires_at=None, idle_expires_at=idle)  # fmt: skip
    auth.adopted = True
    svc._all.add(auth)
    return auth


async def until(predicate, limit: int = 2000) -> None:
    for _ in range(limit):
        if predicate():
            return
        await asyncio.sleep(0)
    raise AssertionError("condition not reached")


async def start(hub: EventHub, svc: WsAuthService, send_timeout_s: float = 2.0, **kw):
    ws = FakeWebSocket()
    auth = authorize(svc, **kw)
    connection = StreamConnection(ws, auth, hub, send_timeout_s)  # type: ignore[arg-type]
    task = asyncio.ensure_future(connection.run())
    return ws, auth, connection, task


async def light_on(control) -> None:
    from smarthome.control.policy import CommandRequest

    await control.submit(MEMBER, CommandRequest(device_id=LIGHT, capability=K.ON_OFF, value=True))


# ---- snapshot and ordered delivery ---------------------------------------------------------


def test_snapshot_first_then_fifo_events_as_text_frames():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws, auth, conn, task = await start(hub, svc)
        await until(lambda: len(ws.sent) == 1)
        assert ws.accepted == SUBPROTOCOL
        snapshot = ws.messages()[0]
        assert snapshot["type"] == "snapshot" and snapshot["home_id"] == HOME_ID
        await light_on(control)
        await until(lambda: any(m.get("data", {}).get("command", {}).get("status") == "succeeded"
                                for m in ws.messages()), limit=20000)  # fmt: skip
        events = ws.messages()[1:]
        assert [e["seq"] for e in events] == list(
            range(snapshot["seq"] + 1, snapshot["seq"] + 1 + len(events))
        )
        assert {e["stream_id"] for e in events} == {snapshot["stream_id"]}
        assert all(isinstance(text, str) for text in ws.sent)  # text frames, never binary
        ws.inbound.put_nowait({"type": "websocket.disconnect", "code": 1000})
        await task
        assert ws.closed is None  # the peer left: no close frame
        assert hub.connection_count == 0 and auth.released and svc.active == 0

    asyncio.run(body())


def test_events_during_snapshot_transmission_follow_it_without_a_gap():
    async def body():
        control, hub, _, _, clock = await setup()
        svc = auth_service()
        ws, _, conn, task = await start(hub, svc)
        ws.send_gate = asyncio.Event()
        await ws.sending.wait()  # the snapshot is in flight
        snapshot_seq = hub.status(HOME_ID).seq
        await light_on(control)  # events are captured while the snapshot is being written
        await until(lambda: hub.status(HOME_ID).seq >= snapshot_seq + 2, limit=20000)
        ws.send_gate.set()
        ws.send_gate = None
        await until(lambda: len(ws.sent) >= 3, limit=20000)
        messages = ws.messages()
        assert messages[0]["type"] == "snapshot" and messages[0]["seq"] == snapshot_seq
        assert [m["seq"] for m in messages[1:3]] == [snapshot_seq + 1, snapshot_seq + 2]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert hub.connection_count == 0

    asyncio.run(body())


def test_overflow_during_snapshot_send_cancels_it_and_closes_1013():
    async def body():
        hub_limits = RealtimeLimits(queue_events=2)
        control, _, _, _, clock = await setup()
        hub = EventHub(hub_limits)
        hub.bind(control_source(control))
        control.events = hub  # route captures to the small-queue hub
        assert hub.rebuild(HOME_ID, hydrated=True)
        svc = auth_service()
        ws, _, _, task = await start(hub, svc)
        ws.send_gate = asyncio.Event()
        await ws.sending.wait()
        await light_on(control)  # more than 2 events while the snapshot is stuck
        await task
        assert ws.closed == (1013, "RESYNC_REQUIRED")
        assert ws.sent == []  # the in-flight snapshot was cancelled, nothing partial
        assert hub.connection_count == 0

    asyncio.run(body())


def control_source(control):
    from smarthome.realtime.service import ControlProjectionSource

    return ControlProjectionSource(control, {HOME_ID: 7})


def test_snapshot_invalidated_before_transmission_is_never_sent():
    async def body():
        control, hub, _, _, _ = await setup()
        original = hub.attach

        def attach_then_lose_capture(home_id, session_key, *, restricted=False):
            attachment = original(home_id, session_key, restricted=restricted)
            control.event_capture_generation[home_id] = (
                control.event_capture_generation.get(home_id, 0) + 1
            )
            return attachment

        hub.attach = attach_then_lose_capture  # type: ignore[method-assign]
        svc = auth_service()
        ws, _, _, task = await start(hub, svc)
        await task
        assert ws.closed == (1012, "STREAM_RESET") and ws.sent == []
        assert hub.connection_count == 0

    asyncio.run(body())


# ---- F7: invalidation, in-flight sends, timeouts -------------------------------------------


def test_revocation_during_an_in_flight_send_cancels_it_and_sends_nothing_more():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws, auth, conn, task = await start(hub, svc)
        await until(lambda: len(ws.sent) == 1)
        ws.send_gate = asyncio.Event()
        await light_on(control)
        await ws.sending.wait()  # an event frame is being written
        assert conn.subscription is not None and conn.subscription.queued_events >= 1
        assert hub.connection_count == 1  # quota still held during the in-flight send
        svc.session_revoked("sess-1")
        await task
        assert ws.closed == (4401, "SESSION_REVOKED")
        assert len(ws.sent) == 1  # only the snapshot; the in-flight frame never completed
        assert hub.connection_count == 0 and auth.released and svc.active == 0

    asyncio.run(body())


def test_send_timeout_closes_1013_and_releases_after_the_sender_is_joined():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws, auth, _, task = await start(hub, svc, send_timeout_s=0.05)
        ws.send_gate = asyncio.Event()  # the peer stopped reading: snapshot never drains
        await task
        assert ws.closed == (1013, "SEND_TIMEOUT") and ws.sent == []
        assert hub.connection_count == 0 and auth.released

    asyncio.run(body())


def test_lease_expiry_closes_1011_even_without_events():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service(revalidate_s=0.05, lease_s=0.2, db_deadline_s=0.1,
                           statement_timeout_ms=50)  # fmt: skip
        ws, _, _, task = await start(hub, svc)  # no scheduler: nothing renews the lease
        started = time.monotonic()
        await asyncio.wait_for(task, 2)
        assert ws.closed == (1011, "AUTH_LEASE_EXPIRED")
        assert time.monotonic() - started >= 0.15
        assert len(ws.sent) == 1

    asyncio.run(body())


def test_idle_session_deadline_closes_4401_without_events():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        idle = svc.clock() + timedelta(seconds=0.1)
        ws, _, _, task = await start(hub, svc, idle=idle)
        await asyncio.wait_for(task, 2)
        assert ws.closed == (4401, "SESSION_EXPIRED")

    asyncio.run(body())


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ({"type": "websocket.receive", "text": '{"command":"on"}'}, (1008, "INBOUND_NOT_ALLOWED")),
        ({"type": "websocket.receive", "bytes": b"\x00\x01"}, (1008, "INBOUND_NOT_ALLOWED")),
        ({"type": "websocket.receive", "text": "x" * 4097}, (1009, "MESSAGE_TOO_BIG")),
        ({"type": "websocket.receive", "bytes": b"x" * 4097}, (1009, "MESSAGE_TOO_BIG")),
    ],
)
def test_inbound_application_messages_are_refused(message, expected):
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws, _, _, task = await start(hub, svc)
        await until(lambda: len(ws.sent) == 1)
        ws.inbound.put_nowait(message)
        await task
        assert ws.closed == expected and hub.connection_count == 0

    asyncio.run(body())


def test_stream_reset_while_idle_closes_1012():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws, _, _, task = await start(hub, svc)
        await until(lambda: len(ws.sent) == 1)
        hub.mark_unavailable(HOME_ID, "TEST_RESET")
        await task
        assert ws.closed == (1012, "STREAM_RESET")

    asyncio.run(body())


def test_shutdown_closes_1001_and_drain_joins_every_connection():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        registry = StreamRegistry()
        sockets = []
        for i in range(3):
            ws, _, _, task = await start(hub, svc, session=f"s{i}")
            registry.add(task)
            task.add_done_callback(registry.discard)
            sockets.append(ws)
        await until(lambda: all(len(ws.sent) == 1 for ws in sockets))
        await svc.stop()
        await registry.drain(1.0)
        assert all(ws.closed == (1001, "SHUTDOWN") for ws in sockets)
        assert registry.active == 0 and hub.connection_count == 0 and svc.active == 0

    asyncio.run(body())


def test_drain_cancels_a_connection_that_does_not_finish_and_still_releases():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        registry = StreamRegistry()
        ws, auth, _, task = await start(hub, svc)
        ws.send_gate = asyncio.Event()  # stuck forever in the snapshot send
        registry.add(task)
        task.add_done_callback(registry.discard)
        await ws.sending.wait()
        await registry.drain(0.05)
        assert task.done() and registry.active == 0
        assert hub.connection_count == 0 and auth.released

    asyncio.run(body())


def test_session_quota_refuses_the_fifth_connection_with_1013():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        opened = [await start(hub, svc, session="same") for _ in range(4)]
        await until(lambda: all(len(ws.sent) == 1 for ws, *_ in opened))
        ws, auth, _, task = await start(hub, svc, session="same")
        await task
        assert ws.closed == (1013, "CAPACITY") and ws.sent == [] and auth.released
        assert hub.connection_count == 4
        for _, _, _, t in opened:
            t.cancel()
        await asyncio.gather(*(t for *_, t in opened), return_exceptions=True)
        assert hub.connection_count == 0

    asyncio.run(body())


def test_authorization_lost_after_accept_closes_before_attach():
    async def body():
        control, hub, _, _, _ = await setup()
        svc = auth_service()
        ws = FakeWebSocket()
        auth = authorize(svc)
        original = ws.accept

        async def accept_then_revoke(subprotocol=None):
            await original(subprotocol)
            svc.membership_changed(HOME_ID, "user-member")  # committed during the accept

        ws.accept = accept_then_revoke  # type: ignore[method-assign]
        await StreamConnection(ws, auth, hub, 2.0).run()  # type: ignore[arg-type]
        assert ws.closed == (4401, "MEMBERSHIP_CHANGED") and ws.sent == []
        assert hub.connection_count == 0

    asyncio.run(body())
