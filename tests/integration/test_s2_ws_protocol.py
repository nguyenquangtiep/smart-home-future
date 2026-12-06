"""S2-03 gate over a real WebSocket handshake: uvicorn on a loopback port + websockets client.

Fixture verification of the authentication gate only (isolated test route, development
identity, no database). It proves the gate runs before accept on a real socket, negotiates
the subprotocol and refuses duplicate Origin headers that the ASGI TestClient cannot send.
It is not S2-04 transport verification (no stream, no close codes after accept, no ping).
"""

import asyncio
import contextlib
import threading
from collections.abc import Iterator

import pytest
import uvicorn
from fastapi import WebSocket
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from smarthome.api.main import create_app
from smarthome.api.ws_security import SUBPROTOCOL, get_ws_authorization
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
FIXTURE = "/api/v1/homes/{home_id}/ws-auth-fixture"


def _app():
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            dev_identity_enabled=True,
            allowed_origins=(ORIGIN,),
            sim_latency_s=0.01,
        )  # fmt: skip
    )

    @app.websocket(FIXTURE)
    async def fixture(websocket: WebSocket, home_id: str) -> None:
        authorization = get_ws_authorization(websocket)
        try:
            await websocket.accept(subprotocol=SUBPROTOCOL)
            await websocket.send_text(authorization.context.role.value)
            await websocket.close()
        finally:
            authorization.release()

    @app.websocket("/api/v1/homes/{home_id}/unlisted")
    async def unlisted(websocket: WebSocket, home_id: str) -> None:  # pragma: no cover
        await websocket.accept()

    app.state.ws_routes.add(FIXTURE)
    return app


pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

# "websockets" (legacy) hands duplicate headers to the app, so only our gate can refuse them;
# "websockets-sansio" already answers 400 for a duplicate Origin. Both must refuse.
IMPLEMENTATIONS = ["websockets", "websockets-sansio"]


@pytest.fixture(scope="module", params=IMPLEMENTATIONS)
def server(request: pytest.FixtureRequest) -> Iterator[tuple[str, str]]:
    config = uvicorn.Config(_app(), host="127.0.0.1", port=0, log_level="warning",
                            ws=request.param, lifespan="on")  # fmt: skip
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(500):
        if server.started:
            break
        threading.Event().wait(0.01)
    assert server.started, "uvicorn did not start"
    port = server.servers[0].sockets[0].getsockname()[1]
    yield request.param, f"ws://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(10)


async def _open(url: str, *, origin_headers: list[str] | None = None, protocols=(SUBPROTOCOL,),
                user: str = "user-owner"):  # fmt: skip
    headers = [("X-Dev-User", user)]
    headers += [("Origin", o) for o in (origin_headers if origin_headers is not None else [ORIGIN])]
    return connect(url, subprotocols=list(protocols) or None, additional_headers=headers,
                   open_timeout=5)  # fmt: skip


def _status(url: str, **kw) -> int:
    async def go() -> int:
        try:
            async with await _open(url, **kw):
                return 101
        except InvalidStatus as exc:
            return exc.response.status_code

    return asyncio.run(go())


def test_real_handshake_accepts_and_negotiates_the_subprotocol(server) -> None:
    _, base_url = server

    async def go() -> tuple[str | None, str]:
        async with await _open(f"{base_url}/api/v1/homes/{HOME_ID}/ws-auth-fixture") as ws:
            role = await ws.recv()
            with contextlib.suppress(Exception):
                await ws.recv()
            return ws.subprotocol, role

    assert asyncio.run(go()) == (SUBPROTOCOL, "owner")


@pytest.mark.parametrize(
    "kw",
    [
        {"origin_headers": [ORIGIN, ORIGIN]},  # duplicate, even if identical
        {"origin_headers": [ORIGIN, "https://evil.example"]},
        {"origin_headers": []},
        {"origin_headers": ["https://evil.example"]},
        {"protocols": ()},
        {"user": "user-stranger"},
    ],
)
def test_real_handshake_refusals_happen_before_accept(server, kw) -> None:
    implementation, base_url = server
    status = _status(f"{base_url}/api/v1/homes/{HOME_ID}/ws-auth-fixture", **kw)
    duplicate = len(kw.get("origin_headers", [])) > 1
    if duplicate and implementation == "websockets-sansio":
        assert status == 400  # refused by the protocol layer, never reaches the app
    else:
        assert status == 403  # refused by the S2-03 gate before accept


def test_real_socket_unlisted_route_is_refused(server) -> None:
    _, base_url = server
    assert _status(f"{base_url}/api/v1/homes/{HOME_ID}/unlisted") == 403
