"""S2-09 cross-home isolation over authenticated network WebSockets (Level A).

Two homes served by one application: ``home-a`` is driven by a real Home Assistant adapter
connected to a loopback mock HA; ``home-b`` is a managed simulator home (its own gateway and
devices). Each owner logs in through the real session cookie and CSRF flow and reads the
production stream endpoint with a network WebSocket client. The test asserts that the events of
one home never reach the other home's stream. No real Home Assistant or device is used.

Limit: the window is the two command lifecycles. No safety alert is raised in this flow, so the
alert boundary is covered by the single-home socket tests, not here.
"""

import asyncio
import json
import re
from collections.abc import Iterator
from typing import Any

import pytest
from auth_helpers import ORIGIN as HOME_ORIGIN
from auth_helpers import (
    OWNER_EMAIL,
    OWNER_PASSWORD,
    FakeClock,
    Stack,
    add_second_home,
    settings_for,
)
from test_s2_09_e2e_ha import (
    ENTITY,
    LIGHT_ID,
    Login,
    _ack,
    _http,
    _is_terminal_for,
    _light_event,
    _profile_file,
    _read_until,
)
from test_s2_stream_uvicorn import LiveServer
from test_startup import _make_home_assistant, mock_ha_thread, seed
from websockets.asyncio.client import connect as ws_connect

from smarthome.api.main import create_app
from smarthome.api.ws_security import SUBPROTOCOL
from smarthome.demo_home import HOME_ID
from smarthome.persistence.postgres import connect

HOME_A = HOME_ID
HOME_B = "home-b"
B_EMAIL = "other@example.com"
B_PASSWORD = "home-b-owner-passphrase"
B_LIGHT_ID = f"{HOME_B}-{LIGHT_ID}"
SENTINEL = "sentinel-ha-token-5a4b3c2d"  # synthetic, from ha_mock


def _login_as(port: int, email: str, password: str) -> Login:
    status, headers, body = _http(
        port, "POST", "/api/v1/auth/login", body={"email": email, "password": password}
    )
    assert status == 200, body
    cookie = re.search(r"smarthome_session=([^;]+)", headers["Set-Cookie"])
    assert cookie is not None
    return Login(port, cookie.group(1), body["csrf_token"])


@pytest.fixture
def two_homes(pg_dsn: str, tmp_path) -> Iterator[tuple[Any, int]]:
    seed(pg_dsn)
    with connect(pg_dsn) as conn:
        conn.execute("UPDATE devices SET external_ref = %s WHERE id = %s", (ENTITY, LIGHT_ID))
    with mock_ha_thread() as mock:
        # Order matters: _make_home_assistant rewrites every stored gateway, so the simulated
        # second home is added only afterwards and keeps its simulator gateway.
        _make_home_assistant(pg_dsn, f"http://127.0.0.1:{mock.port}", "SMARTHOME_HA_TOKEN")
        add_second_home(pg_dsn)
        stack = Stack(pg_dsn, settings_for(pg_dsn), FakeClock())
        stack.create_user(OWNER_EMAIL, OWNER_PASSWORD, "owner")
        stack.create_user(B_EMAIL, B_PASSWORD, "owner", home_id=HOME_B)
        settings = settings_for(
            pg_dsn,
            ha_token=SENTINEL,
            ha_allowed_hosts=(f"127.0.0.1:{mock.port}",),
            ha_allow_insecure_local=True,
            device_gateway="simulator",
            ha_profiles_file=_profile_file(tmp_path),
            verify_timeout_s=0.5,
        )
        with LiveServer(create_app(settings)) as live:
            live.wait(
                lambda: live.app.state.control.state.connectivity(LIGHT_ID).value == "online",
                timeout=10,
            )
            yield mock, live.port


def _connect(port: int, home: str, login: Login):
    url = f"ws://127.0.0.1:{port}/api/v1/homes/{home}/stream"
    headers = [("Origin", HOME_ORIGIN), ("Cookie", f"smarthome_session={login.cookie}")]
    return ws_connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers)


def test_ha_home_and_simulated_home_streams_never_cross(two_homes) -> None:
    mock, port = two_homes
    login_a = _login_as(port, OWNER_EMAIL, OWNER_PASSWORD)
    login_b = _login_as(port, B_EMAIL, B_PASSWORD)

    async def reply(mock_: Any, ws: Any, message: dict[str, Any]) -> None:
        await ws.send(_ack(message, "ctx-cross-a"))
        await mock_.push(_light_event("ctx-cross-a", "off"))

    mock.on["call_service"] = reply

    async def body() -> None:
        async with (
            _connect(port, HOME_A, login_a) as ws_a,
            _connect(port, HOME_B, login_b) as ws_b,
        ):
            snap_a = json.loads(await asyncio.wait_for(ws_a.recv(), 5))
            snap_b = json.loads(await asyncio.wait_for(ws_b.recv(), 5))
            assert snap_a["home_id"] == HOME_A and snap_b["home_id"] == HOME_B

            status, _, body_a = await asyncio.to_thread(
                _http,
                port,
                "POST",
                f"/api/v1/homes/{HOME_A}/commands",
                login_a,
                {"device_id": LIGHT_ID, "capability": "on_off", "value": False},
            )
            assert status == 202, body_a
            status, _, body_b = await asyncio.to_thread(
                _http,
                port,
                "POST",
                f"/api/v1/homes/{HOME_B}/commands",
                login_b,
                {"device_id": B_LIGHT_ID, "capability": "on_off", "value": False},
            )
            assert status == 202, body_b
            id_a, id_b = body_a["id"], body_b["id"]

            msgs_a, msgs_b = await asyncio.gather(
                _read_until(ws_a, _is_terminal_for(id_a)),
                _read_until(ws_b, _is_terminal_for(id_b)),
            )

        assert msgs_a and msgs_b
        # Every envelope carries its own home; no message of one home is in the other stream.
        assert {m["home_id"] for m in msgs_a} == {HOME_A}
        assert {m["home_id"] for m in msgs_b} == {HOME_B}
        dump_a, dump_b = json.dumps(msgs_a), json.dumps(msgs_b)
        assert id_b not in dump_a and HOME_B not in dump_a and B_LIGHT_ID not in dump_a
        assert id_a not in dump_b and HOME_A not in dump_b

    asyncio.run(asyncio.wait_for(body(), 60))
