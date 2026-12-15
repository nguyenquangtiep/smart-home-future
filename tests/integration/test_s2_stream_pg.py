"""S2-04 production stream route with real sessions in PostgreSQL (mandatory in CI, skipped
locally without a DSN). Uses the ASGI TestClient against the real route; real-socket close
frames and heartbeat are in test_s2_stream_uvicorn.py."""

from collections.abc import Iterator
from typing import Any

import pytest
from auth_helpers import ORIGIN, SECOND_HOME, Stack, add_second_home, run
from guest_view_helpers import assert_guest_view
from starlette.websockets import WebSocketDisconnect
from test_auth_api import PASSWORDS, World, email_of
from test_s2_ws_auth_pg import Mono, closed_with, revalidate, token_of, user_id

from smarthome.api.ws_security import SUBPROTOCOL
from smarthome.demo_home import HOME_ID

H = f"/api/v1/homes/{HOME_ID}"


@pytest.fixture
def stream_world(stack: Stack) -> Iterator[World]:
    add_second_home(stack.dsn)
    for role in ("owner", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role)
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    world = World(stack)
    mono = Mono()
    world.app.state.ws_auth.monotonic = mono
    world.mono = mono  # type: ignore[attr-defined]
    world.start()
    yield world
    world.stop()


def open_stream(api: Any, home: str = HOME_ID, origin: str = ORIGIN):
    headers = {"cookie": f"smarthome_session={token_of(api)}", "origin": origin}
    return api.client.websocket_connect(
        f"/api/v1/homes/{home}/stream", subprotocols=[SUBPROTOCOL], headers=headers
    )


def test_real_sessions_get_the_expected_snapshot_for_every_role(stream_world: World) -> None:
    devices = {}
    for role in ("owner", "member", "guest"):
        api = stream_world.api(role)
        with open_stream(api) as ws:
            first = ws.receive_json()
            assert first["type"] == "snapshot" and first["home_id"] == HOME_ID
            devices[role] = first["data"]["devices"]
            api.post("/api/v1/auth/logout")
            assert closed_with(ws) == (4401, "SESSION_REVOKED")
    # M-04: owner and member see the same full devices; a guest sees them without the lock and
    # occupancy readings, and the same device identities, room and placement.
    assert devices["owner"] == devices["member"]
    assert_guest_view(devices["guest"], devices["owner"])
    assert stream_world.app.state.hub.connection_count == 0


def test_cross_home_and_bad_origin_are_refused_before_accept(stream_world: World) -> None:
    api = stream_world.api("member")
    for kwargs in ({"home": SECOND_HOME}, {"origin": "https://evil.example"}):
        with pytest.raises(WebSocketDisconnect), open_stream(api, **kwargs):
            pass
    assert stream_world.app.state.ws_auth.active == 0


def test_role_change_and_removal_through_rest_close_the_stream(stream_world: World) -> None:
    owner, member, guest = (stream_world.api(r) for r in ("owner", "member", "guest"))
    with open_stream(member) as ws_member, open_stream(guest) as ws_guest:
        ws_member.receive_json(), ws_guest.receive_json()
        path = f"{H}/members/{user_id(stream_world, 'member')}"
        assert owner.request("PATCH", path, json={"role": "guest"}).status_code == 200
        assert closed_with(ws_member) == (4401, "MEMBERSHIP_CHANGED")
        path = f"{H}/members/{user_id(stream_world, 'guest')}"
        assert owner.request("DELETE", path).status_code == 204
        assert closed_with(ws_guest) == (4401, "MEMBERSHIP_CHANGED")
    assert stream_world.app.state.hub.connection_count == 0


def test_cli_disable_is_found_by_revalidation(stream_world: World) -> None:
    member = stream_world.api("member")
    with open_stream(member) as ws:
        ws.receive_json()
        store = stream_world.stack.new_store()
        run(store.disable_user(email_of("member"), stream_world.stack.clock()))
        run(store.close())
        revalidate(stream_world)
        assert closed_with(ws) == (4401, "SESSION_INVALID")


def test_revalidation_database_error_closes_1011(stream_world: World) -> None:
    member = stream_world.api("member")

    async def failing(subject, homes):
        raise OSError("database unavailable")

    with open_stream(member) as ws:
        ws.receive_json()
        stream_world.app.state.ws_auth._reader = failing
        revalidate(stream_world)
        assert closed_with(ws) == (1011, "AUTH_REVALIDATION_FAILED")


def test_commands_still_go_through_rest_with_csrf_while_streaming(stream_world: World) -> None:
    member = stream_world.api("member")
    with open_stream(member) as ws:
        ws.receive_json()
        body = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
        resp = member.post(f"{H}/commands", json=body)
        assert resp.status_code == 202
        statuses = []
        while "succeeded" not in statuses:
            event = ws.receive_json()
            if event["type"] == "command.updated":
                statuses.append(event["data"]["command"]["status"])
        assert statuses[0] == "requested"
        member.post("/api/v1/auth/logout")
        while (message := ws.receive())["type"] == "websocket.send":
            pass  # later device.view frames may still be queued ahead of the close
        assert (message["type"], message["code"]) == ("websocket.close", 4401)
