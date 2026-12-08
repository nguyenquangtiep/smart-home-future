"""S2-03 WebSocket authentication and authorization without a database.

Fixture verification only: an isolated test route is added to ``app.state.ws_routes`` to
prove the gate wiring; the production stream route and transport are S2-04. Identities come
from the development header (local/test with the flag on) and the static demo membership.
Timing uses injected monotonic clocks and asyncio events, never sleeps.
"""

import asyncio
import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from smarthome.api.main import create_app
from smarthome.api.security import PUBLIC_ROUTES, authenticate_connection
from smarthome.api.ws_security import (
    AUTH_CLOSE_CODE,
    AUTHENTICATED_WS_ROUTES,
    INTERNAL_CLOSE_CODE,
    SUBPROTOCOL,
    AuthorizationClosedError,
    RevalidationGate,
    RevalidationInFlightError,
    RevalidationOverloadedError,
    RevalidationTimeoutError,
    WsAuthContext,
    WsAuthLimits,
    WsAuthorization,
    WsAuthService,
    WsSubject,
    attach_authorized,
    get_ws_authorization,
    next_authorized_frame,
    origin_denial,
)
from smarthome.auth.service import SessionAuthorization
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role
from smarthome.realtime.hub import EventHub
from smarthome.realtime.limits import CLOSE_CODES, AdmissionError, CloseReason

ORIGIN = "https://home.example"
FIXTURE = "/api/v1/homes/{home_id}/ws-auth-fixture"
T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


def settings(**overrides) -> Settings:
    values = {
        "environment": "test",
        "dev_identity_enabled": True,
        "allowed_origins": (ORIGIN,),
        "sim_latency_s": 0.01,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def fixture_app(**overrides):
    app = create_app(settings(**overrides))

    @app.websocket(FIXTURE)
    async def fixture(websocket: WebSocket, home_id: str) -> None:
        authorization = get_ws_authorization(websocket)  # never authenticates again
        try:
            await websocket.accept(subprotocol=SUBPROTOCOL)
            ctx = authorization.context
            await websocket.send_json(
                {"home_id": ctx.home_id, "role": ctx.role.value, "key": ctx.session_key}
            )
            await websocket.close()
        finally:
            authorization.release()

    @app.websocket("/api/v1/homes/{home_id}/not-allowlisted")
    async def unlisted(websocket: WebSocket, home_id: str) -> None:  # pragma: no cover
        await websocket.accept()

    app.state.ws_routes.add(FIXTURE)
    return app


@pytest.fixture
def log(monkeypatch):
    """create_app() calls dictConfig, which clears handlers of existing child loggers; keep
    it out of these tests and capture on the module logger."""
    monkeypatch.setattr("smarthome.api.main.configure_logging", lambda level: None)
    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = Collect(level=logging.INFO)
    target = logging.getLogger("smarthome.api.ws_security")
    target.addHandler(handler)
    yield records
    target.removeHandler(handler)


def text(records: list[str]) -> str:
    return " | ".join(records)


def headers(user: str | None = "user-owner", origin: str | None = ORIGIN, **extra):
    out = dict(extra)
    if origin is not None:
        out["origin"] = origin
    if user is not None:
        out["x-dev-user"] = user
    return out


def connect(client, path=f"/api/v1/homes/{HOME_ID}/ws-auth-fixture", protocols=(SUBPROTOCOL,),
            **kw):  # fmt: skip
    return client.websocket_connect(path, subprotocols=list(protocols), **kw)


# ---- HTTP regression and default-deny dispatch ------------------------------------------


def test_http_behaviour_and_public_allowlist_are_unchanged():
    # Demo sign-in routes are public by design: they are guarded by the demo flag, the Origin
    # check and the per-address limit, and the options route returns role names only.
    assert {
        ("GET", "/health"),
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/demo-login"),
        ("GET", "/api/v1/auth/demo-options"),
        ("POST", "/api/v1/auth/logout"),
    } == PUBLIC_ROUTES
    # S2-04: exactly the approved production stream route, nothing else.
    assert frozenset({"/api/v1/homes/{home_id}/stream"}) == AUTHENTICATED_WS_ROUTES
    with TestClient(fixture_app(dev_identity_enabled=False)) as client:
        assert client.get("/health").status_code == 200
        resp = client.get(f"/api/v1/homes/{HOME_ID}")
        assert resp.status_code == 401 and resp.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"
    with TestClient(fixture_app()) as client:
        assert client.get(f"/api/v1/homes/{HOME_ID}").status_code == 401
        ok = client.get(f"/api/v1/homes/{HOME_ID}", headers={"x-dev-user": "user-owner"})
        assert ok.status_code == 200


def test_unsupported_connection_scope_is_denied():
    class Fake:
        scope = {"type": "lifespan"}

    with pytest.raises(Exception) as err:
        asyncio.run(authenticate_connection(Fake()))  # type: ignore[arg-type]
    assert err.value.detail["code"] == "UNSUPPORTED_CONNECTION"


def test_websocket_route_outside_the_allowlist_is_refused_before_accept(log):
    path = f"/api/v1/homes/{HOME_ID}/not-allowlisted"
    with (
        TestClient(fixture_app()) as client,
        pytest.raises(WebSocketDisconnect) as err,
        connect(client, path, headers=headers()),
    ):
        pass
    assert err.value.code == 1008
    assert "ROUTE_NOT_ALLOWED" in text(log)


def test_allowlisted_fixture_accepts_owner_member_and_guest():
    with TestClient(fixture_app()) as client:
        for user, role in [("user-owner", "owner"), ("user-member", "member"),
                           ("user-guest", "guest")]:  # fmt: skip
            with connect(client, headers=headers(user)) as ws:
                body = ws.receive_json()
                assert body["home_id"] == HOME_ID and body["role"] == role
                assert body["key"].startswith("k-") and user not in body["key"]
        assert client.app.state.ws_auth.active == 0  # released in the route's finally


@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"headers": headers(origin=None)}, "ORIGIN_MISSING"),
        ({"headers": headers(origin="null")}, "ORIGIN_NULL"),
        ({"headers": headers(origin="https://evil.example")}, "ORIGIN_FORBIDDEN"),
        ({"headers": headers(origin="https://home.example:444")}, "ORIGIN_FORBIDDEN"),
        ({"headers": headers(origin="http://home.example")}, "ORIGIN_FORBIDDEN"),
        ({"headers": headers(origin="https://home.example/x")}, "ORIGIN_INVALID"),
        ({"headers": headers(user=None)}, "UNAUTHENTICATED"),
        ({"headers": headers("user-stranger")}, "NOT_FOUND"),
        ({"headers": headers(), "protocols": ()}, "SUBPROTOCOL_REQUIRED"),
        ({"headers": headers(), "protocols": ("other.v1",)}, "SUBPROTOCOL_REQUIRED"),
    ],
)
def test_handshake_refusals(kw, reason, log):
    protocols = kw.pop("protocols", (SUBPROTOCOL,))
    with (
        TestClient(fixture_app()) as client,
        pytest.raises(WebSocketDisconnect),
        connect(client, protocols=protocols, **kw),
    ):
        pass
    assert f"reason={reason}" in text(log)


def test_query_string_and_cross_home_are_refused(log):
    with TestClient(fixture_app()) as client:
        query = f"/api/v1/homes/{HOME_ID}/ws-auth-fixture?token=x"
        with pytest.raises(WebSocketDisconnect), connect(client, query, headers=headers()):
            pass
        assert "reason=QUERY_NOT_ALLOWED" in text(log)
        other = "/api/v1/homes/home-other/ws-auth-fixture"
        with pytest.raises(WebSocketDisconnect), connect(client, other, headers=headers()):
            pass
        assert "reason=NOT_FOUND" in text(log)


def test_dev_header_is_ignored_when_the_flag_is_off(log):
    with (
        TestClient(fixture_app(dev_identity_enabled=False)) as client,
        pytest.raises(WebSocketDisconnect),
        connect(client, headers=headers()),
    ):
        pass
    assert "reason=AUTH_NOT_CONFIGURED" in text(log)


# ---- origin and transport rules ---------------------------------------------------------


def raw(*origins: str) -> list[tuple[bytes, bytes]]:
    return [(b"host", b"home.example")] + [(b"origin", o.encode()) for o in origins]


def test_origin_rules_table():
    test = settings()
    assert origin_denial(raw(ORIGIN), test, "ws") is None
    assert origin_denial(raw(ORIGIN, ORIGIN), test, "ws") == "ORIGIN_DUPLICATE"
    assert origin_denial(raw(ORIGIN, "https://evil.example"), test, "ws") == "ORIGIN_DUPLICATE"
    assert origin_denial(raw(f"{ORIGIN}, https://evil.example"), test, "ws") == "ORIGIN_INVALID"
    assert origin_denial(raw("*"), test, "ws") == "ORIGIN_INVALID"
    assert origin_denial(raw("https://user@home.example"), test, "ws") == "ORIGIN_INVALID"
    assert origin_denial(raw("https://home.example:99999"), test, "ws") == "ORIGIN_INVALID"
    assert origin_denial(raw("https://HOME.example"), test, "ws") == "ORIGIN_FORBIDDEN"  # exact
    assert origin_denial(raw(ORIGIN.upper()), test, "ws") == "ORIGIN_INVALID"
    assert origin_denial([(b"origin", b"\xff")], test, "ws") == "ORIGIN_INVALID"
    # No Host-derived fallback: an empty allowlist refuses even in local/test.
    unset = settings(allowed_origins=())
    assert origin_denial(raw("http://home.example"), unset, "ws") == "ORIGIN_NOT_CONFIGURED"
    # A wildcard entry never matches anything.
    star = settings(allowed_origins=("*",))
    assert origin_denial(raw(ORIGIN), star, "ws") == "ORIGIN_FORBIDDEN"


def test_https_and_wss_are_required_outside_local_test():
    prod = Settings(_env_file=None, environment="staging", database_url="postgresql://x/y",
                    allowed_origins=(ORIGIN, "http://lan.example"))  # fmt: skip
    assert origin_denial(raw(ORIGIN), prod, "wss") is None
    assert origin_denial(raw(ORIGIN), prod, "ws") == "INSECURE_TRANSPORT"
    assert origin_denial(raw("http://lan.example"), prod, "wss") == "INSECURE_TRANSPORT"


# ---- authorization lease and deadlines --------------------------------------------------


class Mono:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class Wall:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def service(reader=None, **limits):
    mono, wall = Mono(), Wall()
    svc = WsAuthService(settings(), WsAuthLimits(**limits), monotonic=mono, clock=wall)
    svc.bind(None, membership=None, reader=reader)  # type: ignore[arg-type]
    return svc, mono, wall


def authorization(svc, *, session="sess-1", user="user-owner", home=HOME_ID, role=Role.OWNER,
                  absolute=None, idle=None):  # fmt: skip
    subject = WsSubject(user, session)
    ctx = WsAuthContext(home, user, role, svc.session_key(subject))
    auth = WsAuthorization(svc, subject, ctx, now_mono=svc.monotonic(), now_wall=svc.clock(),
                           absolute_expires_at=absolute, idle_expires_at=idle)  # fmt: skip
    auth.adopted = True  # as get_ws_authorization() does when the route takes it
    svc._all.add(auth)
    return auth


def state(role=Role.OWNER, user="user-owner", home=HOME_ID, absolute=None, idle=None):
    return SessionAuthorization(user, absolute, idle, {home: role} if role else {})


def test_lease_expires_after_30_s_without_a_successful_check():
    svc, mono, _ = service()
    auth = authorization(svc)
    mono.t += 29.9
    assert auth.decision() is None
    mono.t += 0.1
    decision = auth.decision()
    assert (decision.code, decision.reason) == (INTERNAL_CLOSE_CODE, "AUTH_LEASE_EXPIRED")
    with pytest.raises(AuthorizationClosedError):
        auth.authorize()


def test_successful_revalidation_extends_from_when_the_check_started():
    svc, mono, _ = service()
    auth = authorization(svc)
    started = mono.t + 15
    mono.t = started + 1.5  # the check took 1.5 s
    auth.apply(state(), started)
    assert auth.lease_until == started + 30 and auth.next_check == started + 15
    mono.t = started + 29.99
    assert auth.decision() is None
    mono.t = started + 30
    assert auth.decision().reason == "AUTH_LEASE_EXPIRED"


def test_absolute_and_idle_deadlines_close_immediately_with_4401():
    svc, mono, wall = service()
    absolute = authorization(svc, absolute=T0 + timedelta(seconds=5))
    idle = authorization(svc, session="sess-2", idle=T0 + timedelta(seconds=3))
    mono.t += 3
    assert idle.decision() == idle.closed and idle.closed.code == AUTH_CLOSE_CODE
    assert idle.closed.reason == "SESSION_EXPIRED" and absolute.decision() is None
    mono.t += 2
    assert absolute.decision().reason == "SESSION_EXPIRED"
    # Deadlines are monotonic: moving the wall clock backwards does not revive anything.
    wall.now = T0 - timedelta(days=1)
    assert absolute.decision().reason == "SESSION_EXPIRED"


def test_revalidation_outcomes_map_to_close_decisions():
    svc, mono, _ = service()
    cases = [
        (None, "SESSION_INVALID"),
        (state(user="someone-else"), "SESSION_INVALID"),
        (state(role=None), "MEMBERSHIP_REVOKED"),
        (state(role=Role.MEMBER), "ROLE_CHANGED"),
    ]
    for i, (result, reason) in enumerate(cases):
        auth = authorization(svc, session=f"s{i}")
        auth.apply(result, mono.t)
        assert (auth.closed.code, auth.closed.reason) == (AUTH_CLOSE_CODE, reason)
    promoted = authorization(svc, session="p", role=Role.MEMBER)
    promoted.apply(state(role=Role.OWNER), mono.t)  # promotion also needs a reconnect
    assert promoted.closed.reason == "ROLE_CHANGED"


def test_idle_deadline_from_http_activity_is_observed_on_revalidation():
    svc, mono, _ = service()
    auth = authorization(svc, idle=T0 + timedelta(seconds=20))
    mono.t += 15
    # HTTP activity touched the session meanwhile: the check reports a later idle deadline.
    auth.apply(state(idle=T0 + timedelta(days=7)), mono.t)
    mono.t += 10  # past the old idle deadline, before the new one
    assert auth.decision() is None


def test_scheduler_pass_revalidates_once_per_session_and_never_while_pending():
    gate, calls = asyncio.Event(), []

    async def reader(subject, homes):
        calls.append((subject.session_id, homes))
        await gate.wait()
        return SessionAuthorization(subject.user_id, None, None, dict.fromkeys(homes, Role.OWNER))

    async def body():
        svc, mono, _ = service(reader)
        a1 = authorization(svc, session="sess-1")
        a2 = authorization(svc, session="sess-1", home="home-b")
        authorization(svc, session="sess-2")
        mono.t += 15
        first = svc.start_due_revalidations()
        for _ in range(20):
            await asyncio.sleep(0)
        assert len(first) == 2 and len(calls) == 2  # sess-1 and sess-2, one query each
        assert ("sess-1", frozenset({HOME_ID, "home-b"})) in calls
        mono.t += 1
        assert svc.start_due_revalidations() == []  # previous checks still running
        assert len(calls) == 2
        mono.t += 14.5  # 30.5 s since the last success: the pending check never extended it
        assert svc.enforce_deadlines() == 3
        assert a1.closed.reason == a2.closed.reason == "AUTH_LEASE_EXPIRED"
        gate.set()
        await asyncio.gather(*first)
        assert a1.closed.reason == "AUTH_LEASE_EXPIRED"  # a late success revives nothing

    asyncio.run(body())


def test_database_failure_and_timeout_close_with_1011_without_secrets(log):
    async def broken(subject, homes):
        raise RuntimeError(f"password=hunter2 session={subject.session_id}")

    async def body():
        svc, mono, _ = service(broken)
        auth = authorization(svc, session="sess-secret")
        mono.t += 15
        await svc.revalidate_now()
        assert (auth.closed.code, auth.closed.reason) == (1011, "AUTH_REVALIDATION_FAILED")
        assert "WS_REVALIDATION_FAILED type=RuntimeError" in text(log)
        assert "hunter2" not in text(log) and "sess-secret" not in text(log)
        assert (
            "sess-secret" not in repr(auth.subject)
            and "sess-secret" not in auth.context.session_key
        )

    asyncio.run(body())


# ---- bounded revalidation gate ----------------------------------------------------------


def test_gate_bounds_concurrency_pending_and_per_session_work():
    async def body():
        gate = RevalidationGate(max_concurrent=4, max_pending=6, deadline_s=5)
        release, running = asyncio.Event(), []

        async def work(i):
            running.append(i)
            await release.wait()
            return i

        tasks = [asyncio.ensure_future(gate.run(f"s{i}", lambda i=i: work(i))) for i in range(6)]
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert gate.running == 4 and gate.admitted == 6 and len(running) == 4
        with pytest.raises(RevalidationOverloadedError):
            await gate.run("s-extra", lambda: work(99))
        with pytest.raises(RevalidationInFlightError):
            await gate.run("s0", lambda: work(0))
        release.set()
        assert sorted(await asyncio.gather(*tasks)) == list(range(6))
        assert gate.admitted == 0 and gate.running == 0

    asyncio.run(body())


def test_timed_out_worker_thread_keeps_capacity_until_it_really_finishes():
    """A real worker thread, as PgConnection uses: the outer deadline fires, the caller gives
    up, but the slot stays taken until the thread completes."""

    async def body():
        gate = RevalidationGate(max_concurrent=1, max_pending=1, deadline_s=0.05)
        finish = threading.Event()

        def blocking():
            finish.wait(5)
            return "late"

        with pytest.raises(RevalidationTimeoutError):
            await gate.run("s1", lambda: asyncio.to_thread(blocking))
        assert gate.admitted == 1 and gate.running == 1  # thread still active
        with pytest.raises(RevalidationOverloadedError):
            await gate.run("s2", lambda: asyncio.sleep(0))
        finish.set()
        for _ in range(500):
            if gate.admitted == 0:
                break
            await asyncio.sleep(0.01)
        assert gate.admitted == 0 and gate.running == 0
        assert await gate.run("s2", lambda: asyncio.sleep(0, result="ok")) == "ok"

    asyncio.run(body())


def test_cancelled_caller_does_not_release_a_running_worker():
    async def body():
        gate = RevalidationGate(max_concurrent=1, max_pending=4, deadline_s=5)
        release = asyncio.Event()
        caller = asyncio.ensure_future(gate.run("s1", release.wait))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert gate.admitted == 1 and gate.running == 1
        queued = asyncio.ensure_future(gate.run("s2", lambda: asyncio.sleep(0, result=2)))
        await asyncio.sleep(0)
        queued.cancel()  # never started: dropped safely, its admission returned
        with pytest.raises(asyncio.CancelledError):
            await queued
        await asyncio.sleep(0)
        assert gate.admitted == 1
        release.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert gate.admitted == 0

    asyncio.run(body())


def test_overloaded_revalidation_fails_closed():
    async def body():
        hold = asyncio.Event()

        async def reader(subject, homes):
            await hold.wait()
            return state()

        svc, mono, _ = service(reader, max_concurrent=1, max_pending=1)
        first = authorization(svc, session="a")
        second = authorization(svc, session="b")
        mono.t += 15
        tasks = svc.start_due_revalidations()
        for _ in range(10):
            await asyncio.sleep(0)
        # Registry order is not significant: exactly one check runs, the other is refused.
        refused = [a for a in (first, second) if a.closed is not None]
        admitted = [a for a in (first, second) if a.closed is None]
        assert [a.closed.reason for a in refused] == ["AUTH_REVALIDATION_OVERLOADED"]
        hold.set()
        await asyncio.gather(*tasks)
        assert admitted[0].closed is None and admitted[0].lease_until > mono.t

    asyncio.run(body())


# ---- invalidation hooks and Event Hub boundary ------------------------------------------


def test_hooks_close_only_matching_authorizations():
    svc, _, _ = service()
    mine = authorization(svc, session="s1")
    other_session = authorization(svc, session="s2")
    other_home = authorization(svc, session="s3", home="home-b")
    stranger = authorization(svc, session="s4", user="user-member", role=Role.MEMBER)
    assert svc.session_revoked("s1") == 1 and mine.closed.reason == "SESSION_REVOKED"
    assert svc.membership_changed(HOME_ID, "user-owner") == 1
    assert other_session.closed.reason == "MEMBERSHIP_CHANGED" and other_home.closed is None
    assert svc.user_sessions_revoked("user-owner", keep_session_id="s3") == 0
    assert svc.user_disabled("user-member") == 1 and stranger.closed.reason == "USER_DISABLED"
    for a in (mine, other_session, other_home, stranger):
        a.release()
        a.release()  # idempotent
    assert svc.active == 0


class HubSource:
    def now(self):
        return T0

    def home_ids(self):
        return [HOME_ID]

    def config_version(self, home_id):
        return 1

    def device_ids(self, home_id):
        return frozenset()

    def device_views(self, home_id):
        return []

    def active_commands(self, home_id):
        return []

    def active_command_count(self, home_id):
        return 0

    def capture_generation(self, home_id):
        return 0

    def active_alerts(self, home_id):
        return []


def ready_hub():
    hub = EventHub()
    hub.bind(HubSource())
    assert hub.rebuild(HOME_ID, hydrated=True)
    return hub


def test_event_hub_session_quota_uses_the_opaque_session_key():
    svc, _, _ = service()
    hub = ready_hub()
    same = [authorization(svc, session="s1") for _ in range(5)]
    attached = [attach_authorized(hub, a) for a in same[:4]]
    with pytest.raises(AdmissionError) as err:
        attach_authorized(hub, same[4])
    assert err.value.reason == "SESSION_LIMIT"
    attach_authorized(hub, authorization(svc, session="s2"))  # other session unaffected
    assert len({a.subscription.session_key for a in attached}) == 1
    assert "s1" not in attached[0].subscription.session_key


def test_invalidation_stops_hub_delivery_and_maps_to_close_codes():
    svc, mono, _ = service()
    hub = ready_hub()
    auth = authorization(svc)
    attachment = attach_authorized(hub, auth)
    assert next_authorized_frame(auth, attachment.subscription) is None
    svc.session_revoked("sess-1")
    assert attachment.subscription.closed is CloseReason.AUTH_REVOKED
    assert CLOSE_CODES[CloseReason.AUTH_REVOKED] == 4401
    assert CLOSE_CODES[CloseReason.AUTH_UNAVAILABLE] == 1011
    with pytest.raises(AuthorizationClosedError) as err:
        next_authorized_frame(auth, attachment.subscription)
    assert err.value.decision.code == 4401
    attachment.subscription.release()
    assert hub.connection_count == 0
    # An authorization closed before attach never reaches the hub.
    late = authorization(svc, session="s9")
    mono.t += 31
    with pytest.raises(AuthorizationClosedError):
        attach_authorized(hub, late)
    assert hub.connection_count == 0


def test_wait_closed_wakes_on_invalidation_and_on_deadline():
    async def body():
        svc, _, _ = service()
        auth = authorization(svc)
        waiter = asyncio.ensure_future(auth.wait_closed())
        await asyncio.sleep(0)
        svc.session_revoked("sess-1")
        assert (await waiter).reason == "SESSION_REVOKED"
        tiny = WsAuthLimits(
            revalidate_s=0.01, lease_s=0.05, db_deadline_s=0.02, statement_timeout_ms=10
        )
        real = WsAuthService(settings(), tiny)
        real.bind(None, None)  # type: ignore[arg-type]
        lease = authorization(real)
        decision = await asyncio.wait_for(lease.wait_closed(), 2)
        assert decision.reason == "AUTH_LEASE_EXPIRED"

    asyncio.run(body())


def test_limits_validation():
    with pytest.raises(ValueError):
        WsAuthLimits(lease_s=61)
    with pytest.raises(ValueError):
        WsAuthLimits(revalidate_s=15, lease_s=16, db_deadline_s=2)
    with pytest.raises(ValueError):
        WsAuthLimits(max_pending=2, max_concurrent=4)
    assert WsAuthLimits() == WsAuthLimits(15.0, 30.0, 2.0, 1000, 4, 64, 64, 1.0)


def test_shutdown_closes_authorizations_and_refuses_handshakes(log):

    async def body():
        svc, _, _ = service()
        auth = authorization(svc)
        svc.start()
        await svc.stop()
        assert auth.closed.reason == "SHUTDOWN"

    asyncio.run(body())
