"""S2-03 review follow-ups F8-F10 on WsAuthService, without a database.

F8:  an invalidation processed while a handshake awaits its session/membership lookups must
     not let the stale handshake result authorize (session revoked, user disabled, membership
     removed, role changed), and cancellation leaves nothing registered.
F9:  authorization capacity is reserved before the awaits; concurrent successful handshakes
     can never exceed ``max_authorizations``; every exit path returns the reservation, while
     a lookup job keeps its handshake slot until it really finishes.
F10: a revalidation result arriving after the lease or the session deadline passed (before
     any timer ran) cannot revive the authorization; deadline changes wake ``wait_closed``.

Interleavings are forced with asyncio events and an injected monotonic clock, never sleeps.
"""

import asyncio
import threading
from datetime import UTC, datetime, timedelta

import pytest

from smarthome.api.ws_security import (
    AUTH_CLOSE_CODE,
    INTERNAL_CLOSE_CODE,
    SUBPROTOCOL,
    HandshakeDenied,
    WsAuthLimits,
    WsAuthService,
)
from smarthome.auth.service import AuthenticatedSession, Principal, SessionAuthorization
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role
from smarthome.domain.models import Member

ORIGIN = "https://home.example"
T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


class Mono:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class FakeWs:
    """The parts of a Starlette WebSocket the gate reads before accept."""

    def __init__(self, token: str = "tok-owner") -> None:
        self.scope = {
            "type": "websocket",
            "query_string": b"",
            "subprotocols": [SUBPROTOCOL],
            "headers": [(b"origin", ORIGIN.encode())],
            "scheme": "ws",
        }
        self.cookies = {"smarthome_session": token}
        self.headers: dict[str, str] = {}


class GatedAuth:
    """AuthService stand-in whose session lookup can be held open by the test."""

    def __init__(self) -> None:
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()
        self.calls = 0

    async def authenticate_session(self, token: str) -> AuthenticatedSession | None:
        self.calls += 1
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        user = token.removeprefix("tok-")
        principal = Principal(user_id=f"user-{user}", email="x@example.test", display_name="X",
                              session_id=f"sess-{user}")  # fmt: skip
        return AuthenticatedSession(principal, T0 + timedelta(days=30), T0 + timedelta(days=7))


class GatedMembership:
    def __init__(self) -> None:
        self.roles = {"user-owner": Role.OWNER, "user-member": Role.MEMBER}
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def get(self, home_id: str, user_id: str) -> Member | None:
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        role = self.roles.get(user_id)
        if home_id != HOME_ID or role is None:
            return None
        return Member(user_id=user_id, home_id=home_id, display_name="X", role=role)


def service(**limits):
    settings = Settings(_env_file=None, environment="test", allowed_origins=(ORIGIN,))
    mono = Mono()
    svc = WsAuthService(settings, WsAuthLimits(**limits), monotonic=mono, clock=lambda: T0)
    auth, membership = GatedAuth(), GatedMembership()
    svc.bind(auth, membership)  # type: ignore[arg-type]
    return svc, auth, membership, mono


async def denied(coro) -> HandshakeDenied:
    with pytest.raises(HandshakeDenied) as err:
        await coro
    return err.value


# ---- F8: invalidation during the handshake --------------------------------------------------


HOOKS = {
    "session_revoked": lambda svc: svc.session_revoked("sess-owner"),
    "user_disabled": lambda svc: svc.user_disabled("user-owner"),
    "membership_removed": lambda svc: svc.membership_changed(HOME_ID, "user-owner"),
    "role_changed": lambda svc: svc.membership_changed(HOME_ID, "user-owner"),
}
REASONS = {
    "session_revoked": "SESSION_REVOKED",
    "user_disabled": "USER_DISABLED",
    "membership_removed": "MEMBERSHIP_CHANGED",
    "role_changed": "MEMBERSHIP_CHANGED",
}


@pytest.mark.parametrize("hook", sorted(HOOKS))
@pytest.mark.parametrize("phase", ["session_lookup", "membership_lookup"])
def test_f8_invalidation_during_the_handshake_refuses_the_stale_result(hook, phase):
    async def body():
        svc, auth, membership, _ = service()
        holder = auth if phase == "session_lookup" else membership
        holder.gate = asyncio.Event()
        handshake = asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID))
        await holder.entered.wait()
        # The change committed and its hook ran while the lookup was in flight. The lookup
        # itself still returns the old answer (it read before the commit).
        assert HOOKS[hook](svc) == 0  # nothing registered yet to close
        holder.gate.set()
        refusal = await denied(handshake)
        assert (refusal.reason, refusal.code) == (REASONS[hook], AUTH_CLOSE_CODE)
        assert svc.active == 0 and svc.pending == 0

    asyncio.run(body())


def test_f8_unrelated_invalidation_during_the_handshake_does_not_refuse():
    async def body():
        svc, auth, _, _ = service()
        auth.gate = asyncio.Event()
        handshake = asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID))
        await auth.entered.wait()
        svc.session_revoked("sess-someone-else")
        svc.membership_changed("home-other", "user-owner")
        svc.user_disabled("user-member")
        auth.gate.set()
        authorization = await handshake
        assert authorization.closed is None and svc.active == 1
        authorization.release()

    asyncio.run(body())


def test_f8_recorded_invalidations_are_bounded_and_overflow_fails_closed():
    async def body():
        svc, auth, _, _ = service(max_handshake_invalidations=3)
        auth.gate = asyncio.Event()
        handshake = asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID))
        await auth.entered.wait()
        for i in range(10):  # unrelated, but more than can be replayed
            svc.session_revoked(f"sess-other-{i}")
        (pending,) = svc._pending
        assert len(pending.events) == 3  # no unbounded revocation history
        auth.gate.set()
        refusal = await denied(handshake)
        assert refusal.reason == "AUTH_CHANGED" and refusal.code == AUTH_CLOSE_CODE
        assert svc.pending == 0

    asyncio.run(body())


def test_f8_cancellation_during_authentication_registers_nothing():
    async def body():
        svc, auth, _, _ = service()
        auth.gate = asyncio.Event()
        handshake = asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID))
        await auth.entered.wait()
        handshake.cancel()
        with pytest.raises(asyncio.CancelledError):
            await handshake
        assert svc.active == 0 and svc.pending == 0
        assert svc.handshake_jobs == 1  # the lookup is still running: its slot is kept
        auth.gate.set()
        for _ in range(5):
            await asyncio.sleep(0)
        assert svc.handshake_jobs == 0 and svc.active == 0  # late result discarded

    asyncio.run(body())


def test_f8_revocation_after_authentication_but_before_the_snapshot_is_seen():
    async def body():
        svc, _, _, _ = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        svc.session_revoked("sess-owner")
        decision = authorization.decision()
        assert decision is not None and (decision.code, decision.reason) == (
            AUTH_CLOSE_CODE,
            "SESSION_REVOKED",
        )
        authorization.release()

    asyncio.run(body())


# ---- F9: concurrent authorization capacity -------------------------------------------------


def test_f9_concurrent_handshakes_cannot_exceed_max_authorizations():
    async def body():
        svc, auth, _, _ = service(max_authorizations=3, max_handshakes=16)
        auth.gate = asyncio.Event()
        handshakes = [asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID)) for _ in range(6)]
        for _ in range(5):
            await asyncio.sleep(0)
        assert svc.pending == 3  # reserved before the awaits
        auth.gate.set()
        results = await asyncio.gather(*handshakes, return_exceptions=True)
        admitted = [r for r in results if not isinstance(r, BaseException)]
        refused = [r for r in results if isinstance(r, HandshakeDenied)]
        assert len(admitted) == 3 and svc.active == 3
        assert {r.reason for r in refused} == {"AUTH_CAPACITY"} and len(refused) == 3
        for authorization in admitted:
            authorization.release()
        assert svc.active == 0 and svc.pending == 0

    asyncio.run(body())


def test_f9_rejection_timeout_and_cancellation_return_the_reservation():
    async def body():
        svc, auth, membership, _ = service(max_authorizations=1, handshake_deadline_s=0.05)
        # Rejection (unknown user): reservation returned.
        refusal = await denied(svc.authenticate(FakeWs("tok-stranger"), HOME_ID))
        assert refusal.reason == "NOT_FOUND" and svc.pending == 0
        # Timeout: reservation returned at once, the job keeps its slot until it finishes.
        membership.gate = asyncio.Event()
        refusal = await denied(svc.authenticate(FakeWs(), HOME_ID))
        assert (refusal.reason, refusal.code) == ("HANDSHAKE_TIMEOUT", INTERNAL_CLOSE_CODE)
        assert svc.pending == 0 and svc.active == 0 and svc.handshake_jobs == 1
        membership.gate.set()
        for _ in range(5):
            await asyncio.sleep(0)
        assert svc.handshake_jobs == 0
        # Capacity is usable again.
        membership.gate = None
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        authorization.release()
        assert svc.active == 0

    asyncio.run(body())


def test_f9_stuck_worker_thread_keeps_its_handshake_slot_and_new_handshakes_fail_closed():
    release = threading.Event()

    class ThreadAuth(GatedAuth):
        async def authenticate_session(self, token):
            await asyncio.to_thread(release.wait, 5)
            return await super().authenticate_session(token)

    async def body():
        svc, _, membership, _ = service(max_handshakes=2, handshake_deadline_s=0.05)
        svc.bind(ThreadAuth(), membership)  # type: ignore[arg-type]
        for _ in range(2):
            refusal = await denied(svc.authenticate(FakeWs(), HOME_ID))
            assert refusal.reason == "HANDSHAKE_TIMEOUT"
        assert svc.handshake_jobs == 2  # threads still running: slots kept
        refusal = await denied(svc.authenticate(FakeWs(), HOME_ID))
        assert refusal.reason == "HANDSHAKE_BUSY"  # bounded admission, no queue
        release.set()
        for _ in range(200):
            if svc.handshake_jobs == 0:
                break
            await asyncio.sleep(0.01)
        assert svc.handshake_jobs == 0 and svc.active == 0 and svc.pending == 0

    asyncio.run(body())


def test_f9_unadopted_authorization_is_swept_after_the_handshake_deadline():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)  # the route never ran
        mono.t += 4.9
        svc.enforce_deadlines()
        assert svc.active == 1
        mono.t += 0.1
        svc.enforce_deadlines()
        assert svc.active == 0 and authorization.released
        assert authorization.closed is not None and authorization.closed.reason == "NOT_ADOPTED"

    asyncio.run(body())


def test_f9_shutdown_during_the_handshake_refuses_and_returns_the_reservation():
    async def body():
        svc, auth, _, _ = service()
        auth.gate = asyncio.Event()
        handshake = asyncio.ensure_future(svc.authenticate(FakeWs(), HOME_ID))
        await auth.entered.wait()
        await svc.stop()
        auth.gate.set()
        refusal = await denied(handshake)
        assert refusal.reason == "SHUTDOWN" and svc.pending == 0 and svc.active == 0

    asyncio.run(body())


# ---- F10: late revalidation and expired leases ---------------------------------------------


def _state(role=Role.OWNER, idle=None):
    return SessionAuthorization("user-owner", None, idle, {HOME_ID: role})


def test_f10_late_result_after_the_lease_expired_cannot_revive():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        started = mono.t + 15  # the check began in time ...
        mono.t += 30.5  # ... but its result arrives after the lease, before any timer ran
        assert authorization.closed is None  # nothing has looked yet
        authorization.apply(_state(), started)
        assert authorization.closed is not None
        assert authorization.closed.reason == "AUTH_LEASE_EXPIRED"
        assert authorization.lease_until == pytest.approx(100 + 30)  # not extended
        authorization.release()

    asyncio.run(body())


def test_f10_late_result_after_the_session_deadline_cannot_revive():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        authorization._deadline = mono.t + 10  # known idle deadline
        mono.t += 10
        authorization.apply(_state(), mono.t - 1)
        assert authorization.closed is not None
        assert authorization.closed.reason == "SESSION_EXPIRED"
        authorization.release()

    asyncio.run(body())


def test_f10_pending_check_never_extends_and_valid_result_extends_from_start():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        mono.t += 15
        started = mono.t
        mono.t += 1.9  # result arrives inside the lease
        authorization.apply(_state(), started)
        assert authorization.closed is None
        assert authorization.lease_until == pytest.approx(started + 30)
        assert authorization.next_check == pytest.approx(started + 15)
        authorization.release()

    asyncio.run(body())


def test_f10_shorter_deadline_wakes_wait_closed_and_closes_on_time():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        waiter = asyncio.ensure_future(authorization.wait_closed())
        await asyncio.sleep(0)
        # A revalidation learns the idle deadline is now: wait_closed must re-arm at once
        # instead of sleeping until the old 30 s lease.
        authorization.apply(_state(idle=T0), mono.t)
        decision = await asyncio.wait_for(waiter, 1)
        assert decision.reason == "SESSION_EXPIRED"
        authorization.release()

    asyncio.run(body())


def test_f10_extended_lease_rearms_wait_closed_without_closing_early():
    async def body():
        svc, _, _, mono = service()
        authorization = await svc.authenticate(FakeWs(), HOME_ID)
        waiter = asyncio.ensure_future(authorization.wait_closed())
        await asyncio.sleep(0)
        mono.t += 15
        authorization.apply(_state(), mono.t)
        for _ in range(5):
            await asyncio.sleep(0)
        assert not waiter.done() and authorization.closed is None
        svc.session_revoked("sess-owner")
        assert (await asyncio.wait_for(waiter, 1)).reason == "SESSION_REVOKED"
        authorization.release()

    asyncio.run(body())
