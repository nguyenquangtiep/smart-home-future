"""S2-03 with real sessions in PostgreSQL (mandatory in CI, skipped locally without a DSN).

Fixture verification: an isolated test route stays open until its authorization closes and
then closes with the decision's code. That stands in for the S2-04 transport only to observe
decisions; real close timing, ping/pong and the stream are S2-04/S2-11 work.
"""

import asyncio
import threading
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import psycopg
import pytest
from auth_helpers import ORIGIN, SECOND_HOME, Stack, add_second_home, run
from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect
from test_auth_api import PASSWORDS, World, email_of

from smarthome.api.ws_security import (
    SUBPROTOCOL,
    WsAuthContext,
    WsAuthLimits,
    WsAuthorization,
    WsAuthService,
    WsSubject,
    get_ws_authorization,
)
from smarthome.auth.service import token_digest
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role

FIXTURE = "/api/v1/homes/{home_id}/ws-auth-fixture"
H = f"/api/v1/homes/{HOME_ID}"


class Mono:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def install_fixture(app: Any) -> None:
    @app.websocket(FIXTURE)
    async def fixture(websocket: WebSocket, home_id: str) -> None:
        authorization = get_ws_authorization(websocket)
        try:
            await websocket.accept(subprotocol=SUBPROTOCOL)
            await websocket.send_json(
                {"role": authorization.context.role.value, "home": authorization.context.home_id}
            )
            decision = await authorization.wait_closed()
            await websocket.close(code=decision.code, reason=decision.reason)
        finally:
            authorization.release()

    app.state.ws_routes.add(FIXTURE)


@pytest.fixture
def ws_world(stack: Stack) -> Iterator[World]:
    add_second_home(stack.dsn)
    for role in ("owner", "owner2", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role.rstrip("2"))
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    world = World(stack)
    install_fixture(world.app)
    mono = Mono()
    world.app.state.ws_auth.monotonic = mono  # deadlines driven by the test, not wall time
    world.mono = mono  # type: ignore[attr-defined]
    world.start()
    yield world
    world.stop()


def token_of(api: Any) -> str:
    return api.client.cookies.get("smarthome_session")


def open_ws(api: Any, home: str = HOME_ID, origin: str | None = ORIGIN, token: str | None = None):
    headers = {"cookie": f"smarthome_session={token or token_of(api)}"}
    if origin:
        headers["origin"] = origin
    return api.client.websocket_connect(
        f"/api/v1/homes/{home}/ws-auth-fixture", subprotocols=[SUBPROTOCOL], headers=headers
    )


def closed_with(ws: Any) -> tuple[int, str]:
    message = ws.receive()
    assert message["type"] == "websocket.close", message
    return message["code"], message.get("reason", "")


def user_id(world: World, role: str) -> str:
    return world.stack.rows("SELECT id FROM users WHERE email = %s", email_of(role))[0]["id"]


def revalidate(world: World, seconds: float = 15) -> None:
    world.mono.t += seconds  # type: ignore[attr-defined]
    world._lifespan.portal.call(world.app.state.ws_auth.revalidate_now)


# ---- handshake ------------------------------------------------------------------------------


def test_valid_session_cookie_and_roles(ws_world: World) -> None:
    for role in ("owner", "member", "guest"):
        api = ws_world.api(role)
        with open_ws(api) as ws:
            assert ws.receive_json() == {"role": role, "home": HOME_ID}
            api.post("/api/v1/auth/logout")
            assert closed_with(ws) == (4401, "SESSION_REVOKED")


@pytest.mark.parametrize("case", ["cross_home", "no_cookie", "bad_origin", "forged", "revoked"])
def test_handshake_refusals_with_real_sessions(ws_world: World, case: str) -> None:
    api = ws_world.api("member")
    kwargs: dict[str, Any] = {}
    if case == "cross_home":
        kwargs["home"] = SECOND_HOME
    elif case == "no_cookie":
        api.client.cookies.clear()
        kwargs["token"] = "-"
    elif case == "bad_origin":
        kwargs["origin"] = "https://evil.example"
    elif case == "forged":
        kwargs["token"] = "A" * 43
    elif case == "revoked":
        kwargs["token"] = token_of(api)
        api.post("/api/v1/auth/logout")
    with pytest.raises(WebSocketDisconnect), open_ws(api, **kwargs):
        pass
    assert ws_world.app.state.ws_auth.active == 0


# ---- post-commit invalidation hooks ---------------------------------------------------------


def test_password_change_closes_other_sessions_only(ws_world: World) -> None:
    keep, other = ws_world.api("member"), ws_world.api("member")
    with open_ws(keep) as ws_keep, open_ws(other) as ws_other:
        ws_keep.receive_json(), ws_other.receive_json()
        body = {"current_password": PASSWORDS["member"], "new_password": "fresh-member-passphrase"}
        assert keep.post("/api/v1/auth/password", json=body).status_code == 204
        assert closed_with(ws_other) == (4401, "SESSION_REVOKED")
        keep.post("/api/v1/auth/logout")  # proves the kept session's socket was still open
        assert closed_with(ws_keep) == (4401, "SESSION_REVOKED")


def test_membership_removal_and_role_change_close_with_4401(ws_world: World) -> None:
    owner, member, guest = ws_world.api("owner"), ws_world.api("member"), ws_world.api("guest")
    with open_ws(member) as ws_member, open_ws(guest) as ws_guest:
        ws_member.receive_json(), ws_guest.receive_json()
        resp = owner.request("PATCH", f"{H}/members/{user_id(ws_world, 'member')}",
                             json={"role": "guest"})  # fmt: skip
        assert resp.status_code == 200
        assert closed_with(ws_member) == (4401, "MEMBERSHIP_CHANGED")
        assert (
            owner.request("DELETE", f"{H}/members/{user_id(ws_world, 'guest')}").status_code == 204
        )
        assert closed_with(ws_guest) == (4401, "MEMBERSHIP_CHANGED")
    with open_ws(member) as ws:
        assert ws.receive_json()["role"] == "guest"  # reconnect gets the current role
        member.post("/api/v1/auth/logout")
        closed_with(ws)


def test_rolled_back_change_does_not_invalidate(ws_world: World) -> None:
    other = ws_world.api("other")
    path = f"/api/v1/homes/{SECOND_HOME}/members/{user_id(ws_world, 'other')}"
    with open_ws(other, home=SECOND_HOME) as ws:
        ws.receive_json()
        resp = other.request("PATCH", path, json={"role": "member"})
        assert (resp.status_code, resp.json()["detail"]["code"]) == (409, "LAST_OWNER")
        assert ws_world.app.state.ws_auth.active == 1
        other.post("/api/v1/auth/logout")
        assert closed_with(ws) == (4401, "SESSION_REVOKED")  # it was still open


# ---- changes outside this process: periodic revalidation ------------------------------------


def test_cli_disable_and_sql_role_change_are_found_by_revalidation(ws_world: World) -> None:
    member, guest = ws_world.api("member"), ws_world.api("guest")
    with open_ws(member) as ws_member, open_ws(guest) as ws_guest:
        ws_member.receive_json(), ws_guest.receive_json()
        store = ws_world.stack.new_store()
        run(store.disable_user(email_of("member"), ws_world.stack.clock()))
        run(store.close())
        with ws_world.stack.conn() as conn:
            conn.execute("UPDATE memberships SET role = 'member' WHERE user_id = %s",
                         (user_id(ws_world, "guest"),))  # fmt: skip
        revalidate(ws_world)
        assert closed_with(ws_member) == (4401, "SESSION_INVALID")
        assert closed_with(ws_guest) == (4401, "ROLE_CHANGED")


def test_lease_expires_when_revalidation_cannot_run(ws_world: World) -> None:
    api = ws_world.api("member")
    with open_ws(api) as ws:
        ws.receive_json()
        ws_world.mono.t += 30  # type: ignore[attr-defined]
        ws_world._lifespan.portal.call(ws_world.app.state.ws_auth.enforce_deadlines)
        assert closed_with(ws) == (1011, "AUTH_LEASE_EXPIRED")


# ---- no-touch revalidation and expiry -------------------------------------------------------


def _login(stack: Stack, role: str = "owner"):
    service = stack.new_service()
    result = run(service.login(email_of(role), PASSWORDS[role], "198.51.100.7"))
    return service, result


def test_revalidation_never_touches_last_seen_but_observes_http_activity(ws_world: World) -> None:
    stack = ws_world.stack
    service, result = _login(stack)
    sid = result.principal.session_id
    seen = lambda: stack.rows("SELECT last_seen_at FROM sessions WHERE id = %s", sid)[0][  # noqa: E731
        "last_seen_at"
    ]
    before = seen()
    stack.clock.advance(minutes=30)  # far beyond the 5-minute touch granularity
    for _ in range(3):
        state = run(service.revalidate_session(sid, frozenset({HOME_ID})))
        assert state is not None and state.roles == {HOME_ID: Role.OWNER}
    assert seen() == before
    assert state.idle_expires_at == before + timedelta(days=7)
    # Legitimate HTTP activity touches the session; the next revalidation sees it.
    assert run(service.authenticate(result.token)) is not None
    assert seen() == stack.clock()
    later = run(service.revalidate_session(sid, frozenset({HOME_ID})))
    assert later.idle_expires_at == stack.clock() + timedelta(days=7)
    run(service.store.close())


def test_revalidation_enforces_idle_absolute_revocation_and_disable(ws_world: World) -> None:
    stack = ws_world.stack
    service, result = _login(stack)
    sid = result.principal.session_id
    homes = frozenset({HOME_ID, SECOND_HOME})
    assert run(service.revalidate_session(sid, homes)).roles == {HOME_ID: Role.OWNER}
    stack.clock.advance(days=7)
    assert run(service.revalidate_session(sid, homes)) is None  # idle
    service2, result2 = _login(stack)
    with stack.conn() as conn:
        soon = stack.clock() + timedelta(seconds=1)
        sql = "UPDATE sessions SET expires_at = %s WHERE id = %s"
        conn.execute(sql, (soon, result2.principal.session_id))
    stack.clock.advance(seconds=1)
    assert run(service2.revalidate_session(result2.principal.session_id, homes)) is None
    _, result3 = _login(stack)
    run(service2.logout(result3.principal))
    assert run(service2.revalidate_session(result3.principal.session_id, homes)) is None
    assert run(service2.revalidate_session("no-such-session", homes)) is None
    for s in (service, service2):
        run(s.store.close())


# ---- database timeout, worker capacity and fail closed -------------------------------------


def test_statement_timeout_cancels_a_blocked_lookup(ws_world: World) -> None:
    stack = ws_world.stack
    service, result = _login(stack)
    with psycopg.connect(stack.dsn) as blocker:
        blocker.execute("BEGIN")
        blocker.execute("LOCK TABLE sessions IN ACCESS EXCLUSIVE MODE")
        with pytest.raises(psycopg.errors.QueryCanceled):
            run(service.revalidate_session(result.principal.session_id, frozenset({HOME_ID}), 200))
        blocker.execute("ROLLBACK")
    assert run(service.revalidate_session(result.principal.session_id, frozenset({HOME_ID})))
    run(service.store.close())


def test_stuck_worker_fails_closed_and_keeps_capacity_until_it_finishes(ws_world: World) -> None:
    """The revalidation thread waits on the shared PgConnection lock (no statement running,
    so statement_timeout cannot help): the outer deadline closes with 1011 and the slot stays
    taken until the worker really completes."""
    stack = ws_world.stack
    service, result = _login(stack)

    async def body() -> None:
        mono = Mono()
        limits = WsAuthLimits(db_deadline_s=0.3, statement_timeout_ms=200, max_concurrent=1,
                              max_pending=1)  # fmt: skip
        svc = WsAuthService(stack.settings, limits, monotonic=mono, clock=stack.clock)
        svc.bind(service, membership=None)  # type: ignore[arg-type]
        subject = WsSubject(result.principal.user_id, result.principal.session_id)
        ctx = WsAuthContext(HOME_ID, subject.user_id, Role.OWNER, svc.session_key(subject))
        auth = WsAuthorization(svc, subject, ctx, now_mono=mono.t, now_wall=stack.clock(),
                               absolute_expires_at=None, idle_expires_at=None)  # fmt: skip
        auth.adopted = True  # as get_ws_authorization() does
        svc._all.add(auth)
        held, release = threading.Event(), threading.Event()

        def hold_lock() -> None:
            with service.store._pg._lock:
                held.set()
                release.wait(10)

        holder = threading.Thread(target=hold_lock)
        holder.start()
        held.wait(5)
        mono.t += 15
        await svc.revalidate_now()
        assert (auth.closed.code, auth.closed.reason) == (1011, "AUTH_REVALIDATION_TIMEOUT")
        assert svc.gate.admitted == 1  # worker still waiting for the connection
        other = WsAuthorization(svc, WsSubject("u2", "s2"), WsAuthContext(HOME_ID, "u2",
                                Role.MEMBER, "k-2"), now_mono=mono.t, now_wall=stack.clock(),
                                absolute_expires_at=None, idle_expires_at=None)  # fmt: skip
        other.adopted = True
        svc._all.add(other)
        mono.t += 15
        await svc.revalidate_now()
        assert other.closed.reason == "AUTH_REVALIDATION_OVERLOADED"  # no unbounded queue
        release.set()
        holder.join(5)
        for _ in range(500):
            if svc.gate.admitted == 0:
                break
            await asyncio.sleep(0.01)
        assert svc.gate.admitted == 0

    run(body())
    run(service.store.close())


def test_no_raw_secrets_in_logs_or_context(
    ws_world: World, caplog: pytest.LogCaptureFixture
) -> None:
    api = ws_world.api("owner")
    token = token_of(api)
    sid = ws_world.stack.rows("SELECT id FROM sessions WHERE token_hash = %s",
                              token_digest(token))[0]["id"]  # fmt: skip
    with open_ws(api) as ws:
        ws.receive_json()
        (authorization,) = list(ws_world.app.state.ws_auth._all)
        assert sid not in repr(authorization.context) and sid not in repr(authorization.subject)
        assert sid not in authorization.context.session_key
        assert token not in authorization.context.session_key
        api.post("/api/v1/auth/logout")
        closed_with(ws)
    for record in caplog.records:
        message = record.getMessage()
        assert token not in message and sid not in message and api.csrf not in message
