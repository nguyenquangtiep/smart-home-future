"""One-click demo sign-in over HTTP: the three synthetic accounts, role switching, guest limits,
the flag, the Origin check, the per-address limit and the home scope (needs Postgres).

The demo accounts are the seeded ``user-owner``, ``user-member`` and ``user-guest`` users; their
passwords come from the settings below, exactly as in a deployment. The tests never reach a
real device: the demo home is simulated.
"""

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any

import pytest
from auth_helpers import ORIGIN, SECOND_HOME, Stack, add_second_home, run, settings_for
from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.api.security import COOKIE_NAME
from smarthome.api.ws_security import SUBPROTOCOL
from smarthome.auth import passwords
from smarthome.auth.store import PostgresAuthStore
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

DEMO_PASSWORDS = {
    "owner": "demo-owner-passphrase-0123",
    "member": "demo-member-passphrase-0123",
    "guest": "demo-guest-passphrase-0123",
}
DEMO_USER_IDS = {"owner": "user-owner", "member": "user-member", "guest": "user-guest"}
DEMO_SETTINGS = {
    "demo_login_enabled": True,
    "demo_owner_password": DEMO_PASSWORDS["owner"],
    "demo_member_password": DEMO_PASSWORDS["member"],
    "demo_guest_password": DEMO_PASSWORDS["guest"],
}
H = f"/api/v1/homes/{HOME_ID}"
LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}


class DemoWorld:
    """The app with the lifespan running, plus helpers for raw HTTP calls with an Origin."""

    def __init__(self, stack: Stack, **overrides: object) -> None:
        self.stack = stack
        self.app = create_app(_settings(stack, **overrides))
        self._lifespan = TestClient(self.app, base_url=ORIGIN)
        self._lifespan.__enter__()

    def stop(self) -> None:
        self._lifespan.__exit__(None, None, None)

    def client(self, cookie: str | None = None) -> TestClient:
        client = TestClient(self.app, base_url=ORIGIN)
        client.portal = self._lifespan.portal  # share the app's event loop
        if cookie is not None:
            client.cookies.set(COOKIE_NAME, cookie)
        return client


def _settings(stack: Stack, **overrides: object) -> Settings:
    values: dict[str, object] = {**DEMO_SETTINGS, **overrides}
    return settings_for(stack.dsn, **values)


def _set_demo_passwords(stack: Stack) -> None:
    async def go() -> None:
        store = await PostgresAuthStore.open(stack.dsn)
        now = stack.clock()
        for role, user_id in DEMO_USER_IDS.items():
            hashed = await passwords.hash_password(DEMO_PASSWORDS[role])
            await store.set_demo_password(user_id, hashed, now)
        await store.close()

    run(go())


@pytest.fixture
def demo_stack(stack: Stack) -> Iterator[Stack]:
    """Demo home seeded (by make_stack) with the three synthetic users and their passwords."""
    _set_demo_passwords(stack)
    yield stack


@pytest.fixture
def demo(demo_stack: Stack) -> Iterator[DemoWorld]:
    world = DemoWorld(demo_stack)
    yield world
    world.stop()


def _login_as(world: DemoWorld, role: str) -> Any:
    return world.client().post(
        "/api/v1/auth/demo-login", json={"role": role}, headers={"Origin": ORIGIN}
    )


# ---- availability ---------------------------------------------------------------------------


def test_demo_login_is_hidden_when_the_flag_is_off(demo_stack: Stack) -> None:
    world = DemoWorld(demo_stack, demo_login_enabled=False)
    try:
        assert world.client().get("/api/v1/auth/demo-options").json() == {"roles": []}
        resp = _login_as(world, "owner")
        assert resp.status_code == 404
    finally:
        world.stop()


def test_options_list_only_role_names(demo: DemoWorld) -> None:
    body = demo.client().get("/api/v1/auth/demo-options").json()
    assert body == {"roles": ["owner", "member", "guest"]}
    assert "password" not in str(body).lower()


# ---- sign-in and session --------------------------------------------------------------------


@pytest.mark.parametrize("role", ["owner", "member", "guest"])
def test_each_demo_role_gets_a_real_session_on_the_demo_home(demo: DemoWorld, role: str) -> None:
    resp = _login_as(demo, role)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["user"]["email"] == f"{DEMO_USER_IDS[role]}@demo.invalid"
    assert [(h["id"], h["role"]) for h in body["homes"]] == [(HOME_ID, role)]
    cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    # The cookie is a normal session: the session endpoint answers with the same identity.
    session = demo.client(cookie=resp.cookies.get(COOKIE_NAME)).get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["csrf_token"] == body["csrf_token"]


def test_wrong_server_side_password_is_reported_as_unavailable_not_as_a_login(
    demo_stack: Stack,
) -> None:
    world = DemoWorld(demo_stack, demo_owner_password="not-the-seeded-password-0123")
    try:
        resp = _login_as(world, "owner")
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "DEMO_UNAVAILABLE"
        assert "set-cookie" not in resp.headers
    finally:
        world.stop()


def test_a_demo_account_with_a_membership_elsewhere_is_refused(demo_stack: Stack) -> None:
    add_second_home(demo_stack.dsn)
    with demo_stack.conn() as conn:
        conn.execute(
            "INSERT INTO memberships (home_id, user_id, role, created_by)"
            " VALUES (%s, 'user-member', 'member', 'test')",
            (SECOND_HOME,),
        )
    world = DemoWorld(demo_stack)
    try:
        resp = _login_as(world, "member")
        assert resp.status_code == 403
        assert resp.json()["detail"]["code"] == "DEMO_ACCOUNT_SCOPE"
        assert "set-cookie" not in resp.headers
    finally:
        world.stop()


# ---- role switching -------------------------------------------------------------------------


def test_switching_role_revokes_the_previous_session_and_needs_csrf(demo: DemoWorld) -> None:
    first = _login_as(demo, "owner")
    old_cookie = first.cookies.get(COOKIE_NAME)
    assert old_cookie is not None
    csrf = first.json()["csrf_token"]
    client = demo.client(cookie=old_cookie)

    # No CSRF token on a switch made with an existing session: refused.
    no_csrf = client.post(
        "/api/v1/auth/demo-login", json={"role": "guest"}, headers={"Origin": ORIGIN}
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["detail"]["code"] == "CSRF_FAILED"

    switched = client.post(
        "/api/v1/auth/demo-login",
        json={"role": "guest"},
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["homes"][0]["role"] == "guest"
    assert switched.json()["csrf_token"] != csrf

    # The previous session is dead on the server, not only in the browser.
    stale = demo.client(cookie=old_cookie).get("/api/v1/auth/session")
    assert stale.status_code == 401


def test_a_guest_demo_session_cannot_control_devices(demo: DemoWorld) -> None:
    resp = _login_as(demo, "guest")
    csrf = resp.json()["csrf_token"]
    client = demo.client(cookie=resp.cookies.get(COOKIE_NAME))
    denied = client.post(
        f"{H}/commands",
        json=LIGHT_ON,
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    # A rejected command is recorded as rejected, never applied; the reason names the role check.
    assert denied.status_code == 403
    assert denied.json()["status"] == "rejected"
    assert denied.json()["reasons"][0]["code"] == "FORBIDDEN_ROLE"


def test_member_demo_session_can_control_low_risk_devices(demo: DemoWorld) -> None:
    resp = _login_as(demo, "member")
    csrf = resp.json()["csrf_token"]
    client = demo.client(cookie=resp.cookies.get(COOKIE_NAME))
    accepted = client.post(
        f"{H}/commands",
        json=LIGHT_ON,
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert accepted.status_code == 202, accepted.text


# ---- request checks -------------------------------------------------------------------------


def test_demo_login_needs_a_good_origin(demo: DemoWorld) -> None:
    resp = demo.client().post("/api/v1/auth/demo-login", json={"role": "owner"})
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "ORIGIN_FORBIDDEN"


def test_unknown_role_is_rejected_before_any_account_is_touched(demo: DemoWorld) -> None:
    resp = demo.client().post(
        "/api/v1/auth/demo-login", json={"role": "admin"}, headers={"Origin": ORIGIN}
    )
    assert resp.status_code == 422
    assert "set-cookie" not in resp.headers


def test_demo_sign_ins_are_rate_limited_per_address(demo_stack: Stack) -> None:
    world = DemoWorld(demo_stack, demo_login_max_per_ip=2, demo_login_window_s=600.0)
    try:
        assert _login_as(world, "owner").status_code == 200
        assert _login_as(world, "member").status_code == 200
        limited = _login_as(world, "guest")
        assert limited.status_code == 429
        assert limited.json()["detail"]["code"] == "DEMO_RATE_LIMITED"
        assert int(limited.headers["retry-after"]) >= 1
    finally:
        world.stop()


def test_role_switch_revokes_the_previous_stream_authorization(demo: DemoWorld) -> None:
    """A switch closes the realtime stream opened with the previous session (4401), and the new
    session can open its own stream."""
    first = _login_as(demo, "owner")
    csrf = first.json()["csrf_token"]
    client = demo.client(cookie=first.cookies.get(COOKIE_NAME))
    stream = f"/api/v1/homes/{HOME_ID}/stream"
    headers = {"origin": ORIGIN}
    with client.websocket_connect(stream, subprotocols=[SUBPROTOCOL], headers=headers) as ws:
        assert _receive_frame(ws, [])["type"] == "snapshot"
        switched = client.post(
            "/api/v1/auth/demo-login",
            json={"role": "guest"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert switched.status_code == 200, switched.text
        assert _closed_with(ws) == (4401, "SESSION_REVOKED")
    new_cookie = switched.cookies.get(COOKIE_NAME)
    fresh = demo.client(cookie=new_cookie)
    with fresh.websocket_connect(stream, subprotocols=[SUBPROTOCOL], headers=headers) as ws2:
        assert _receive_frame(ws2, [])["type"] == "snapshot"


def test_a_demo_owner_can_read_but_not_change_shared_members_simulator_or_password(
    demo: DemoWorld,
) -> None:
    """Demo accounts are shared by every visitor: they read the home but change nothing shared."""
    resp = _login_as(demo, "owner")
    csrf = resp.json()["csrf_token"]
    client = demo.client(cookie=resp.cookies.get(COOKIE_NAME))
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}

    assert client.get(f"{H}/members", headers=headers).status_code == 200
    added = client.post(
        f"{H}/members",
        json={
            "email": "intruder@example.com",
            "display_name": "Người lạ",
            "role": "owner",
            "password": "a-long-enough-password",
        },
        headers=headers,
    )
    assert added.status_code == 403, added.text
    assert added.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"
    removed = client.delete(f"{H}/members/user-guest", headers=headers)
    assert removed.status_code == 403
    assert removed.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"
    behaviour = client.put(
        f"{H}/simulator/devices/dev-living-light/behavior",
        json={"behavior": "silent"},
        headers=headers,
    )
    assert behaviour.status_code == 403
    assert behaviour.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"
    changed = client.post(
        "/api/v1/auth/password",
        json={"current_password": "x" * 12, "new_password": "y" * 16},
        headers=headers,
    )
    assert changed.status_code == 403
    assert changed.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"


FRAME_TIMEOUT_S = 10.0
COMMAND_TIMEOUT_S = 10.0
TERMINAL_STATUSES = {
    "succeeded",
    "failed",
    "timed_out",
    "rejected",
    "cancelled",
    "expired",
    "interrupted",
}


def _bounded_receive(receive: Callable[[], dict], seen: list[str]) -> dict:
    """One WebSocket message with a bounded wait; a hang fails and lists the frames seen."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(receive)
    try:
        return future.result(timeout=FRAME_TIMEOUT_S)
    except FutureTimeout:
        raise AssertionError(
            f"no realtime message within {FRAME_TIMEOUT_S:.0f} s; frame types seen: {seen}"
        ) from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _receive_frame(ws: Any, seen: list[str]) -> dict:
    return _bounded_receive(ws.receive_json, seen)


def _closed_with(ws: Any) -> tuple[int, str]:
    """The close code and reason, read with a bounded wait so a missing close cannot hang."""
    message = _bounded_receive(ws.receive, [])
    assert message["type"] == "websocket.close", message
    return message["code"], message.get("reason", "")


def _wait_command_terminal(client: Any, path: str, headers: dict) -> dict:
    deadline = time.monotonic() + COMMAND_TIMEOUT_S
    body: dict = {}
    while time.monotonic() < deadline:
        body = client.get(path, headers=headers).json()
        if body.get("status") in TERMINAL_STATUSES:
            return body
        time.sleep(0.02)
    raise AssertionError(f"command still not final after {COMMAND_TIMEOUT_S:.0f} s: {body}")


def test_guest_stream_carries_device_states_but_never_command_activity(demo: DemoWorld) -> None:
    """End to end over PostgreSQL: a guest's realtime stream shows the device change an owner
    makes, but none of the command updates that produced it."""
    guest = _login_as(demo, "guest")
    guest_client = demo.client(cookie=guest.cookies.get(COOKIE_NAME))
    owner = _login_as(demo, "owner")
    owner_client = demo.client(cookie=owner.cookies.get(COOKIE_NAME))
    owner_headers = {"Origin": ORIGIN, "X-CSRF-Token": owner.json()["csrf_token"]}
    stream = f"/api/v1/homes/{HOME_ID}/stream"

    devices = owner_client.get(f"{H}/devices", headers=owner_headers).json()
    light = next(d for d in devices if d["id"] == "dev-living-light")
    current = next(c["value"] for c in light["capabilities"] if c["kind"] == "on_off")
    target = not current

    with guest_client.websocket_connect(
        stream, subprotocols=[SUBPROTOCOL], headers={"origin": ORIGIN}
    ) as ws:
        snapshot = _receive_frame(ws, [])
        assert snapshot["type"] == "snapshot"
        assert snapshot["data"]["active_commands"] == []
        resp = owner_client.post(
            f"{H}/commands",
            json={"device_id": "dev-living-light", "capability": "on_off", "value": target},
            headers=owner_headers,
        )
        assert resp.status_code == 202, resp.text
        # Wait for the owner's command to finish first, so the frames below are the outcome of a
        # known final state (not a race with a command that never changed the device).
        final = _wait_command_terminal(
            owner_client, f"{H}/commands/{resp.json()['id']}", owner_headers
        )
        assert final["status"] == "succeeded", final
        seen_types: list[str] = []
        for _ in range(20):
            frame = _receive_frame(ws, seen_types)
            seen_types.append(frame["type"])
            assert frame["type"] != "command.updated", frame
            assert frame.get("data", {}).get("alert", {}).get("command_id") is None, frame
            if (
                frame["type"] == "device.view"
                and frame["data"]["device"]["id"] == "dev-living-light"
            ):
                value = next(
                    c["value"]
                    for c in frame["data"]["device"]["capabilities"]
                    if c["kind"] == "on_off"
                )
                if value is target:
                    break
        else:
            raise AssertionError(
                f"device change to {target} never reached the guest; frame types: {seen_types}"
            )
