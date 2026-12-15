"""S2-04 production stream over real sockets: Uvicorn with the production server configuration
(``smarthome.api.server.server_config``: websockets-sansio, ping 20/10 s, no compression,
4 KiB inbound limit, 5 s graceful shutdown) and a real WebSocket client.

Development identity and the in-memory store (no database): real sessions are covered in
tests/integration/test_s2_stream_pg.py. This is local transport verification on one machine;
it is not an M-08 latency, LAN or target-hardware measurement.
"""

import asyncio
import base64
import json
import os
import socket
import struct
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import uvicorn
from guest_view_helpers import assert_guest_view
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from smarthome.api.main import create_app
from smarthome.api.server import (
    GRACEFUL_SHUTDOWN_S,
    WS_IMPLEMENTATION,
    WS_MAX_MESSAGE_BYTES,
    WS_PING_INTERVAL_S,
    WS_PING_TIMEOUT_S,
    server_config,
)
from smarthome.api.ws_security import SUBPROTOCOL
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind
from smarthome.realtime.client import Applied, StreamCache
from smarthome.realtime.contracts import SafetyEvent

ORIGIN = "https://home.example"
LIGHT = "dev-living-light"
STREAM = f"/api/v1/homes/{HOME_ID}/stream"


class LiveServer:
    """Uvicorn in a thread; ``call`` runs a function on the server's event loop."""

    def __init__(self, app: Any | None = None, **overrides: Any) -> None:
        # The default app is the development-identity, in-memory stack; S2-09 passes its own.
        self.app = app or create_app(
            Settings(
                _env_file=None,
                environment="test",
                dev_identity_enabled=True,
                allowed_origins=(ORIGIN,),
                sim_latency_s=0.01,
            )  # fmt: skip
        )
        overrides.setdefault("log_level", "warning")
        self.server = uvicorn.Server(server_config(self.app, port=0, lifespan="on", **overrides))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> "LiveServer":
        self.thread.start()
        for _ in range(1000):
            if self.server.started:
                break
            time.sleep(0.01)
        assert self.server.started, "uvicorn did not start"
        listener = self.server.servers[0]
        self.port = listener.sockets[0].getsockname()[1]
        self.loop = listener.get_loop()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(15)

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}{STREAM}"

    def call(self, fn: Callable[[], Any]) -> Any:
        async def run() -> Any:
            result = fn()
            if asyncio.iscoroutine(result):
                result = await result
            return result

        return asyncio.run_coroutine_threadsafe(run(), self.loop).result(10)

    def wait(self, predicate: Callable[[], bool], timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.call(predicate):
                return
            time.sleep(0.02)
        raise AssertionError("condition not reached on the server")

    def rest(self, method: str, path: str, body: dict | None = None, user: str = "user-owner"):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"X-Dev-User": user, "Origin": ORIGIN, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read() or b"null")


@pytest.fixture
def live() -> Iterator[LiveServer]:
    with LiveServer() as server:
        yield server


pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def client(url: str, user: str = "user-owner", origins: list[str] | None = None, **kw: Any):
    headers = [("X-Dev-User", user)]
    headers += [("Origin", o) for o in (origins if origins is not None else [ORIGIN])]
    return connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers, open_timeout=5,
                   **kw)  # fmt: skip


def run(coro: Any) -> Any:
    return asyncio.run(coro)


async def close_of(ws: Any, timeout: float = 5.0) -> tuple[int | None, str]:
    try:
        while True:
            await asyncio.wait_for(ws.recv(), timeout)
    except ConnectionClosed as exc:
        rcvd = exc.rcvd
        return (rcvd.code, rcvd.reason) if rcvd else (None, "")


# ---- configuration and handshake ------------------------------------------------------------


def test_production_server_configuration_is_what_the_lld_approved():
    config = server_config()
    assert (config.ws, WS_IMPLEMENTATION) == ("websockets-sansio", "websockets-sansio")
    assert (config.ws_ping_interval, config.ws_ping_timeout) == (20.0, 10.0)
    assert (WS_PING_INTERVAL_S, WS_PING_TIMEOUT_S) == (20.0, 10.0)
    assert config.ws_per_message_deflate is False
    assert config.ws_max_size == WS_MAX_MESSAGE_BYTES == 4096
    assert config.timeout_graceful_shutdown == GRACEFUL_SHUTDOWN_S == 5
    assert config.proxy_headers is False  # forwarded headers only via the app's trusted proxies


def test_handshake_negotiates_subprotocol_without_compression_and_snapshot_comes_first(live):
    async def body():
        snapshots = {}
        for user in ("user-owner", "user-member", "user-guest"):
            async with client(live.url, user) as ws:  # the client offers permessage-deflate
                assert ws.subprotocol == SUBPROTOCOL
                assert ws.response.headers.get("Sec-WebSocket-Extensions") is None
                first = json.loads(await ws.recv())
                assert first["type"] == "snapshot" and first["home_id"] == HOME_ID
                snapshots[user] = first["data"]["devices"]
        # Members and owners get the same full read DTOs; a guest gets the same devices without the
        # private door-lock and occupancy readings (M-04).
        assert snapshots["user-owner"] == snapshots["user-member"]
        assert_guest_view(snapshots["user-guest"], snapshots["user-owner"])
        dumped = json.dumps(snapshots)
        for secret in ("session", "csrf", "password", "actor_id", "idempotency"):
            assert secret not in dumped

    run(body())


@pytest.mark.parametrize(
    ("kw", "path"),
    [
        ({"origins": []}, STREAM),
        ({"origins": ["https://evil.example"]}, STREAM),
        ({"origins": ["null"]}, STREAM),
        ({"origins": [ORIGIN, ORIGIN]}, STREAM),
        ({"user": "user-stranger"}, STREAM),
        ({}, "/api/v1/homes/home-unknown/stream"),
        ({}, f"{STREAM}?token=abc"),
    ],
)
def test_handshake_refusals_happen_before_accept(live, kw, path):
    async def body():
        url = f"ws://127.0.0.1:{live.port}{path}"
        with pytest.raises(InvalidStatus) as err:
            async with client(url, **kw):
                pass
        duplicate = len(kw.get("origins", [])) > 1
        # Refused before accept: the client sees an HTTP status, never a close frame.
        assert err.value.response.status_code == (400 if duplicate else 403)

    run(body())
    assert live.call(lambda: live.app.state.ws_auth.active) == 0


def test_unknown_home_and_foreign_home_look_the_same(live):
    async def status(path: str, user: str) -> tuple[int, bytes]:
        try:
            async with client(f"ws://127.0.0.1:{live.port}{path}", user):
                return 101, b""
        except InvalidStatus as exc:
            return exc.response.status_code, exc.response.body

    async def body():
        unknown = await status("/api/v1/homes/home-nowhere/stream", "user-owner")
        foreign = await status(STREAM, "user-stranger")
        assert unknown == foreign and unknown[0] == 403

    run(body())


# ---- close codes on real sockets ------------------------------------------------------------


@pytest.mark.parametrize(
    ("send", "expected"),
    [
        ("text", (1008, "INBOUND_NOT_ALLOWED")),
        ("binary", (1008, "INBOUND_NOT_ALLOWED")),
        ("oversized", (1009, "")),
    ],
)
def test_prohibited_and_oversized_inbound_messages(live, send, expected):
    async def body():
        async with client(live.url) as ws:
            await ws.recv()
            if send == "text":
                await ws.send('{"type":"command","value":true}')
            elif send == "binary":
                await ws.send(b"\x01\x02")
            else:
                await ws.send("x" * (WS_MAX_MESSAGE_BYTES + 1))  # refused by the protocol layer
            code, reason = await close_of(ws)
            assert code == expected[0]
            if expected[1]:
                assert reason == expected[1]

    run(body())
    live.wait(lambda: live.app.state.hub.connection_count == 0)


def test_revocation_closes_4401(live):
    async def body():
        async with client(live.url, "user-member") as ws:
            await ws.recv()
            live_hits = await asyncio.to_thread(
                live.call,
                lambda: live.app.state.ws_auth.membership_changed(HOME_ID, "user-member"),
            )
            assert live_hits == 1
            assert await close_of(ws) == (4401, "MEMBERSHIP_CHANGED")

    run(body())
    live.wait(lambda: live.app.state.hub.connection_count == 0)


def test_revalidation_database_error_closes_1011(live):
    async def failing_reader(subject, homes):
        raise OSError("database unavailable")

    def make_due_and_fail():
        ws_auth = live.app.state.ws_auth
        ws_auth._reader = failing_reader
        real = ws_auth.monotonic
        ws_auth.monotonic = lambda: real() + 16  # every check is due, the lease is still valid
        return ws_auth.revalidate_now()

    async def body():
        async with client(live.url) as ws:
            await ws.recv()
            await asyncio.to_thread(live.call, make_due_and_fail)
            assert await close_of(ws) == (1011, "AUTH_REVALIDATION_FAILED")

    run(body())


def test_stream_reset_closes_1012_and_reconnect_gets_a_fresh_snapshot(live):
    async def body():
        cache = StreamCache(HOME_ID)
        async with client(live.url) as ws:
            cache.connection_opened()
            assert cache.apply(json.loads(await ws.recv())) is Applied.SNAPSHOT
            first_stream = cache.stream_id
            await asyncio.to_thread(
                live.call, lambda: live.app.state.hub.mark_unavailable(HOME_ID, "TEST_RESET")
            )
            assert await close_of(ws) == (1012, "STREAM_RESET")
        cache.connection_lost()
        assert cache.state == "offline" and cache.devices  # last data kept, not "device offline"
        # The scheduler rebuilds the projection; reconnecting yields a new stream.
        live.wait(lambda: live.app.state.hub.status(HOME_ID).state.value == "ready")
        async with client(live.url) as ws:
            cache.connection_opened()
            assert cache.apply(json.loads(await ws.recv())) is Applied.SNAPSHOT
            assert cache.stream_id != first_stream and cache.live

    run(body())


def test_slow_client_is_cut_with_1013(live):
    def flood():
        sim = live.app.state.control.gateways["simulator"]

        async def go():
            for i in range(1500):
                await sim.report(LIGHT, {CapabilityKind.BRIGHTNESS: i % 100})

        return go()

    async def body():
        # A tiny receive queue: the client stops reading, TCP backpressure reaches the server.
        async with client(live.url, max_queue=1) as ws:
            await asyncio.to_thread(live.call, flood)
            code, reason = await close_of(ws, timeout=10)
            # The actual close code and reason are part of the failure message (S2-09 diagnostics).
            allowed = {(1013, "RESYNC_REQUIRED"), (1013, "SEND_TIMEOUT")}
            assert (code, reason) in allowed, (code, reason)

    run(body())
    live.wait(lambda: live.app.state.hub.connection_count == 0)


def test_fifo_events_reach_the_harness_and_commands_reconcile_through_rest(live):
    async def body():
        cache = StreamCache(HOME_ID)
        async with client(live.url, "user-member") as ws:
            cache.connection_opened()
            assert cache.apply(json.loads(await ws.recv())) is Applied.SNAPSHOT
            status, command = await asyncio.to_thread(
                live.rest, "POST", f"/api/v1/homes/{HOME_ID}/commands",
                {"device_id": LIGHT, "capability": "on_off", "value": True}, "user-member",
            )  # fmt: skip
            assert status == 202
            while cache.command_status.get(command["id"]) != "succeeded":
                result = cache.apply(json.loads(await asyncio.wait_for(ws.recv(), 5)))
                assert result in (Applied.APPLIED, Applied.DUPLICATE), cache.reason
            assert cache.devices[LIGHT]["capabilities"]
        cache.connection_lost()
        async with client(live.url, "user-member") as ws:
            cache.connection_opened()
            cache.apply(json.loads(await ws.recv()))
            missing = cache.commands_to_reconcile({command["id"]})
            assert missing == {command["id"]}  # finished: no longer in the active snapshot
            _, stored = await asyncio.to_thread(
                live.rest, "GET", f"/api/v1/homes/{HOME_ID}/commands/{command['id']}",
                None, "user-member",
            )  # fmt: skip
            assert stored["status"] == "succeeded"

    run(body())


def test_clean_client_disconnect_releases_everything(live):
    async def body():
        async with client(live.url) as ws:
            await ws.recv()
            live.wait(lambda: live.app.state.hub.connection_count == 1)

    run(body())
    live.wait(lambda: live.app.state.hub.connection_count == 0)
    live.wait(lambda: live.app.state.streams.active == 0 and live.app.state.ws_auth.active == 0)


def test_handshake_rate_limit_per_peer():
    with LiveServer() as server:

        async def body():
            statuses = []
            for _ in range(21):
                try:
                    async with client(f"ws://127.0.0.1:{server.port}{STREAM}", "user-stranger"):
                        statuses.append(101)
                except InvalidStatus as exc:
                    statuses.append(exc.response.status_code)
            return statuses

        assert run(body()) == [403] * 21  # every attempt refused; the last by the limiter
        assert server.call(lambda: server.app.state.ws_auth.peers.tracked) == 1

        async def limited():
            with pytest.raises(InvalidStatus):
                async with client(f"ws://127.0.0.1:{server.port}{STREAM}"):
                    pass  # a valid member is refused too while the peer is limited

        run(limited())


# ---- heartbeat and shutdown -----------------------------------------------------------------


def _raw_handshake(port: int) -> socket.socket:
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(
        (
            f"GET {STREAM} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
            f"Sec-WebSocket-Protocol: {SUBPROTOCOL}\r\nOrigin: {ORIGIN}\r\n"
            "X-Dev-User: user-owner\r\n\r\n"
        ).encode()
    )
    head = b""
    while b"\r\n\r\n" not in head:
        head += sock.recv(1)
    assert head.startswith(b"HTTP/1.1 101"), head
    return sock


def _read_exact(sock: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("closed")
        data += chunk
    return data


def _read_frame(sock: socket.socket) -> tuple[int, bytes]:
    b0, b1 = _read_exact(sock, 2)
    length = b1 & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", _read_exact(sock, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _read_exact(sock, 8))
    return b0 & 0x0F, _read_exact(sock, length)


def test_ping_without_pong_closes_the_dead_peer_with_1011():
    with LiveServer(ws_ping_interval=0.2, ws_ping_timeout=0.3) as server:
        sock = _raw_handshake(server.port)  # a peer that never answers pings
        opcodes = []
        try:
            while True:
                opcode, payload = _read_frame(sock)
                opcodes.append(opcode)
                if opcode == 0x8:
                    (code,) = struct.unpack("!H", payload[:2])
                    break
        finally:
            sock.close()
        assert opcodes[0] == 0x1  # the snapshot, as a text frame
        assert 0x9 in opcodes  # the server pinged
        assert code == 1011  # keepalive ping timeout
        server.wait(lambda: server.app.state.hub.connection_count == 0)


def test_answered_pings_keep_an_idle_stream_open():
    with LiveServer(ws_ping_interval=0.1, ws_ping_timeout=0.2) as server:

        async def body():
            async with client(f"ws://127.0.0.1:{server.port}{STREAM}") as ws:  # auto-pong
                await ws.recv()
                await asyncio.sleep(1.0)  # ~10 ping intervals with no application frame
                await ws.ping()
                assert server.call(lambda: server.app.state.hub.connection_count) == 1

        run(body())


def test_graceful_shutdown_closes_streams_and_cleans_up():
    server = LiveServer()
    with server:

        async def body():
            async with client(f"ws://127.0.0.1:{server.port}{STREAM}") as ws:
                await ws.recv()
                await asyncio.to_thread(server.stop)
                return await close_of(ws)

        started = time.monotonic()
        code, _ = run(body())
        stopped_in = time.monotonic() - started
    # Uvicorn closes open WebSockets with 1012 (service restart) before lifespan shutdown.
    assert code == 1012
    assert stopped_in < GRACEFUL_SHUTDOWN_S  # within the 5 s shutdown grace
    state = server.app.state
    assert state.streams.active == 0
    assert state.hub.connection_count == 0
    assert state.ws_auth.active == 0


# ---- AC-08-1 safety.alert and AC-08-10 connection churn ------------------------------------


def test_storage_alert_reaches_the_client_as_a_valid_safety_alert(live):
    control = live.app.state.control
    real_save = control.store.save

    async def save_failing_outcomes(record, expected=None):
        if record.status.value == "succeeded":  # best-effort outcome save, after the device acted
            raise OSError("disk unavailable")
        await real_save(record, expected)

    async def body():
        async with client(live.url, "user-member") as ws:
            await ws.recv()
            live.call(lambda: setattr(control.store, "save", save_failing_outcomes))
            status, _ = await asyncio.to_thread(
                live.rest, "POST", f"/api/v1/homes/{HOME_ID}/commands",
                {"device_id": LIGHT, "capability": "on_off", "value": True}, "user-member",
            )  # fmt: skip
            assert status == 202
            while True:
                raw = await asyncio.wait_for(ws.recv(), 5)
                if json.loads(raw)["type"] == "safety.alert":
                    break
            event = SafetyEvent.model_validate_json(raw)  # the public v1 contract
            alert = event.data.alert
            assert (alert.code, alert.state) == ("STORAGE_DEGRADED", "active")
            for secret in ("session", "csrf", "actor", "idempotency", "disk unavailable"):
                assert secret not in raw

    run(body())


def test_ten_connect_disconnect_cycles_return_to_the_baseline_task_count(live):
    def task_count() -> int:
        return len(asyncio.all_tasks())

    async def cycle():
        async with client(live.url) as ws:
            await ws.recv()

    run(cycle())  # warm up lazily created server tasks
    live.wait(lambda: live.app.state.hub.connection_count == 0)
    baseline = live.call(task_count)
    for _ in range(10):
        run(cycle())
    live.wait(lambda: live.app.state.streams.active == 0 and live.app.state.ws_auth.active == 0)
    live.wait(lambda: task_count() <= baseline)
    state = live.app.state
    assert (state.hub.connection_count, state.streams.active, state.ws_auth.active) == (0, 0, 0)
