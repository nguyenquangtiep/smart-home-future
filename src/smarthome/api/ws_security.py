"""WebSocket authentication and authorization (S2-03, LLD P0-08 §5, ADR 0005/0007).

What this module guarantees, before and during a WebSocket connection:

* **Before accept** (``WsAuthService.authenticate``): no query string, the
  ``smarthome.realtime.v1`` subprotocol, exactly one Origin that exactly matches
  ``SMARTHOME_ALLOWED_ORIGINS`` (HTTPS origin and a WSS connection outside local/test), a valid
  session cookie through the existing ``AuthService`` (or, only in local/test with the flag on,
  the development identity), and a current membership of the requested home through the
  existing ``MembershipSource``. Every refusal is a stable machine code; nothing secret is
  logged.
* **During the connection** (``WsAuthorization``): an authorization *lease* measured on the
  monotonic clock. A successful revalidation extends it to ``started + 30 s`` (started = when
  the check began, never when it finished); a pending check never extends it. The session's
  absolute and idle deadlines are enforced on every ``decision()`` call. Revalidation does not
  touch ``last_seen_at``.
* **Invalidation**: logout, password change, membership removal and role change call the
  registry hooks *after* their transaction committed; changes made outside this process (CLI,
  SQL) are found by the 15 s revalidation.
* **Bounded revalidation** (``RevalidationGate``): at most 4 checks run, at most 64 are
  admitted, at most one per session, each with a 2 s outer deadline and a 1 s PostgreSQL
  ``statement_timeout``. Capacity is released when the worker really finishes, never when an
  awaiting coroutine gives up, because a cancelled ``await`` does not stop a worker thread.

* **Race-safe handshake** (F8, F9): a handshake reserves capacity *before* its awaits
  (``max_authorizations`` counts registered and pending authorizations together) and records,
  in a bounded per-handshake list, every invalidation processed while it runs. Before the new
  authorization is registered (synchronously, without another await) it is matched against
  those invalidations, so a logout, disable, removal or role change committed and processed
  during the handshake can never authorize a snapshot. The awaited lookups run as one job
  with a 5 s deadline; at most 16 jobs exist at once and a job keeps its slot until it really
  finishes (a timed-out or cancelled caller does not stop a worker thread).
* **Late results** (F10): a revalidation result arriving after the lease or the session
  deadline passed is ignored: an expired authorization is never revived. Deadline changes wake
  ``wait_closed`` so it re-arms its timer.

* **Handshake protection** (S2-04): before anything else, at most 20 attempts per minute per
  trusted peer IP, tracking at most 1024 peers with a 120 s TTL.

Decisions are transport-neutral (``CloseDecision``): 4401 when authorization is invalid,
revoked, expired or changed, 1011 when it could not be confirmed (internal failure). The S2-04
transport turns them into close frames; this module never sends frames.
"""

import asyncio
import contextlib
import hashlib
import hmac
import secrets
import time
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, TypeVar
from urllib.parse import urlsplit

from fastapi import WebSocketException
from starlette.websockets import WebSocket

from smarthome.api.security import COOKIE_NAME
from smarthome.auth.service import AuthService, SessionAuthorization
from smarthome.core.config import Settings
from smarthome.core.logging import get_logger
from smarthome.core.retired_homes import RETIRED_HOME_ID
from smarthome.domain.capabilities import Role
from smarthome.domain.models import Member
from smarthome.domain.state import Clock, utc_now
from smarthome.realtime.hub import Attachment, EventHub
from smarthome.realtime.limits import CloseReason
from smarthome.realtime.queue import Subscription

logger = get_logger("api.ws_security")

T = TypeVar("T")

SUBPROTOCOL = "smarthome.realtime.v1"
AUTH_CLOSE_CODE = 4401  # authorization invalid, revoked, expired or changed
INTERNAL_CLOSE_CODE = 1011  # authorization could not be confirmed
POLICY_CLOSE_CODE = 1008  # handshake refused before accept (clients see HTTP 403)
SHUTDOWN_CLOSE_CODE = 1001
OVERLOAD_CLOSE_CODE = 1013

# WebSocket route templates that pass the authentication gate. Every other WebSocket path is
# refused (default deny). Only the approved production stream (S2-04, LLD P0-08 §2).
STREAM_ROUTE = "/api/v1/homes/{home_id}/stream"
AUTHENTICATED_WS_ROUTES: frozenset[str] = frozenset({STREAM_ROUTE})


@dataclass(frozen=True)
class WsAuthLimits:
    """Approved LLD P0-08 values. Every limit is hard; nothing here means "unlimited"."""

    revalidate_s: float = 15.0
    lease_s: float = 30.0
    db_deadline_s: float = 2.0
    statement_timeout_ms: int = 1000
    max_concurrent: int = 4
    max_pending: int = 64
    max_authorizations: int = 64  # same as the hub's global connection limit
    tick_s: float = 1.0
    max_handshakes: int = 16  # handshake lookup jobs alive at once (LLD §6)
    handshake_deadline_s: float = 5.0
    max_handshake_invalidations: int = 32  # per pending handshake; overflow fails closed (F8)
    handshake_rate: int = 20  # attempts per peer IP per window (LLD §6)
    handshake_window_s: float = 60.0
    peer_capacity: int = 1024  # tracked peers at most; full and none expired -> refuse
    peer_ttl_s: float = 120.0

    @classmethod
    def from_settings(cls, settings: Settings) -> "WsAuthLimits":
        return cls(
            revalidate_s=settings.realtime_revalidate_s,
            lease_s=settings.realtime_auth_lease_s,
            max_authorizations=settings.realtime_max_connections,
        )

    def __post_init__(self) -> None:
        for name in (
            "max_concurrent",
            "max_pending",
            "max_authorizations",
            "statement_timeout_ms",
            "max_handshakes",
            "max_handshake_invalidations",
            "handshake_rate",
            "peer_capacity",
        ):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.max_pending < self.max_concurrent:
            raise ValueError("max_pending must be >= max_concurrent")
        if not 0 < self.revalidate_s < self.lease_s <= 60:
            raise ValueError("0 < revalidate_s < lease_s <= 60 required")
        if self.lease_s <= self.revalidate_s + self.db_deadline_s:
            raise ValueError("lease_s must exceed revalidate_s + db_deadline_s")
        if self.statement_timeout_ms / 1000 > self.db_deadline_s:
            raise ValueError("statement timeout must not exceed the outer deadline")
        if self.tick_s <= 0:
            raise ValueError("tick_s must be positive")
        if not 0 < self.handshake_deadline_s <= 30:
            raise ValueError("0 < handshake_deadline_s <= 30 required")
        if not 0 < self.handshake_window_s <= self.peer_ttl_s:
            raise ValueError("0 < handshake_window_s <= peer_ttl_s required")


@dataclass(frozen=True)
class CloseDecision:
    """Why a connection must stop. ``reason`` is a stable machine code, never exception text."""

    code: int
    reason: str

    @property
    def close_reason(self) -> CloseReason:
        """The hub close reason a bound subscription gets for this decision."""
        if self.code == AUTH_CLOSE_CODE:
            return CloseReason.AUTH_REVOKED
        if self.code == SHUTDOWN_CLOSE_CODE:
            return CloseReason.SHUTDOWN
        return CloseReason.AUTH_UNAVAILABLE


def auth_failure(reason: str) -> CloseDecision:
    return CloseDecision(AUTH_CLOSE_CODE, reason)


def internal_failure(reason: str) -> CloseDecision:
    return CloseDecision(INTERNAL_CLOSE_CODE, reason)


class HandshakeDenied(Exception):
    """Refused before accept. ``reason`` is safe to log; ``code`` is the close code used."""

    def __init__(self, reason: str, code: int = POLICY_CLOSE_CODE) -> None:
        super().__init__(reason)
        self.reason = reason
        self.code = code


class AuthorizationClosedError(Exception):
    """Raised by ``WsAuthorization.authorize``: stop delivering and close with ``decision``."""

    def __init__(self, decision: CloseDecision) -> None:
        super().__init__(decision.reason)
        self.decision = decision


# ---- origin and transport -----------------------------------------------------------------


def origin_denial(
    headers: Sequence[tuple[bytes, bytes]], settings: Settings, connection_scheme: str
) -> str | None:
    """Return a denial code, or None when the Origin and transport are acceptable.

    Uses the raw header list so duplicates are visible. Never derives a trusted origin from
    Host or forwarded headers, and never relies on CORS (which does not apply to WebSocket).
    """
    values = [value for name, value in headers if name.lower() == b"origin"]
    if not values:
        return "ORIGIN_MISSING"
    if len(values) > 1:
        return "ORIGIN_DUPLICATE"
    try:
        origin = values[0].decode("ascii")
    except UnicodeDecodeError:
        return "ORIGIN_INVALID"
    if origin == "null":
        return "ORIGIN_NULL"
    if not _well_formed_origin(origin):
        return "ORIGIN_INVALID"
    if not settings.allowed_origins:
        # No Host-derived fallback for WebSocket: local/test must configure the list too.
        return "ORIGIN_NOT_CONFIGURED"
    if origin not in settings.allowed_origins:
        return "ORIGIN_FORBIDDEN"
    if not settings.permissive and (
        not origin.startswith("https://") or connection_scheme != "wss"
    ):
        return "INSECURE_TRANSPORT"
    return None


def _well_formed_origin(origin: str) -> bool:
    """``scheme://host[:port]`` exactly: no path, query, fragment, user info or spaces."""
    if origin != origin.strip() or "," in origin or " " in origin:
        return False
    try:
        parts = urlsplit(origin)
        port = parts.port  # raises ValueError for a malformed port
    except ValueError:
        return False
    del port
    return (
        parts.scheme in {"http", "https"}
        and bool(parts.hostname)
        and parts.path == ""
        and not parts.query
        and not parts.fragment
        and parts.username is None
        and parts.password is None
        and origin == f"{parts.scheme}://{parts.netloc}"
    )


# ---- authenticated context ----------------------------------------------------------------


@dataclass(frozen=True)
class WsSubject:
    """Who is connected. ``session_id`` is internal: never logged, never on the wire."""

    user_id: str
    session_id: str | None = field(default=None, repr=False)
    dev: bool = False


@dataclass(frozen=True)
class WsAuthContext:
    """The authorized context handed to the transport and the Event Hub."""

    home_id: str
    user_id: str
    role: Role
    session_key: str  # opaque quota key for EventHub.attach; reveals no session identifier
    dev: bool = False


class MembershipLookup(Protocol):
    async def get(self, home_id: str, user_id: str) -> Member | None: ...


class AuthorizationReader(Protocol):
    async def __call__(
        self, subject: WsSubject, home_ids: frozenset[str]
    ) -> SessionAuthorization | None: ...


def _mono_deadline(deadline: datetime | None, now_wall: datetime, now_mono: float) -> float:
    if deadline is None:
        return float("inf")
    return now_mono + max(0.0, (deadline - now_wall).total_seconds())


class WsAuthorization:
    """One connection's authorization lease (monotonic) and its close decision."""

    def __init__(
        self,
        owner: "WsAuthService",
        subject: WsSubject,
        context: WsAuthContext,
        *,
        now_mono: float,
        now_wall: datetime,
        absolute_expires_at: datetime | None,
        idle_expires_at: datetime | None,
    ) -> None:
        self._owner = owner
        self.subject = subject
        self.context = context
        limits = owner.limits
        self._lease_until = now_mono + limits.lease_s
        self._next_check = now_mono + limits.revalidate_s
        self._deadline = min(
            _mono_deadline(absolute_expires_at, now_wall, now_mono),
            _mono_deadline(idle_expires_at, now_wall, now_mono),
        )
        self._closed: CloseDecision | None = None
        self._released = False
        self._subscription: Subscription | None = None
        self._signal: asyncio.Event | None = None
        self.created_mono = now_mono
        self.adopted = False  # set when the route takes it; unadopted ones are swept

    # ---- state ---------------------------------------------------------------------------

    @property
    def closed(self) -> CloseDecision | None:
        return self._closed

    @property
    def released(self) -> bool:
        return self._released

    @property
    def lease_until(self) -> float:
        return self._lease_until

    @property
    def next_check(self) -> float:
        return self._next_check

    def decision(self, now_mono: float | None = None) -> CloseDecision | None:
        """The pre-delivery check: invalidated, session deadline or lease expiry. Pure except
        that a reached deadline invalidates at once (no waiting for the next scheduler tick)."""
        if self._closed is not None:
            return self._closed
        now = self._owner.monotonic() if now_mono is None else now_mono
        if now >= self._deadline:
            self.invalidate(auth_failure("SESSION_EXPIRED"))
        elif now >= self._lease_until:
            self.invalidate(internal_failure("AUTH_LEASE_EXPIRED"))
        return self._closed

    def authorize(self) -> None:
        """Raise ``AuthorizationClosedError`` unless delivery is still authorized."""
        decision = self.decision()
        if decision is not None:
            raise AuthorizationClosedError(decision)

    # ---- transitions ---------------------------------------------------------------------

    def invalidate(self, decision: CloseDecision) -> None:
        """Idempotent; the first decision wins. Stops hub routing at once."""
        if self._closed is not None:
            return
        self._closed = decision
        logger.info("WS_AUTHORIZATION_CLOSED code=%d reason=%s", decision.code, decision.reason)
        if self._subscription is not None:
            self._subscription.close(decision.close_reason)
        self._wake()

    def _wake(self) -> None:
        if self._signal is not None:
            self._signal.set()

    def apply(self, state: SessionAuthorization | None, started_mono: float) -> None:
        """Apply a finished revalidation that began at ``started_mono``.

        F10: the known deadlines are checked at the current time *first*. A result that
        arrives after the lease or the session deadline passed (even before any timer ran)
        cannot revive the authorization."""
        if self.decision() is not None:
            return
        if state is None or state.user_id != self.subject.user_id:
            self.invalidate(auth_failure("SESSION_INVALID"))
            return
        role = state.roles.get(self.context.home_id)
        if role is None:
            self.invalidate(auth_failure("MEMBERSHIP_REVOKED"))
            return
        if role is not self.context.role:
            self.invalidate(auth_failure("ROLE_CHANGED"))  # reconnect with the current role
            return
        limits = self._owner.limits
        now_wall, now_mono = self._owner.clock(), self._owner.monotonic()
        self._deadline = min(
            _mono_deadline(state.absolute_expires_at, now_wall, now_mono),
            _mono_deadline(state.idle_expires_at, now_wall, now_mono),
        )
        # Never extend beyond what was proven at the moment the check started.
        self._lease_until = max(self._lease_until, started_mono + limits.lease_s)
        self._next_check = started_mono + limits.revalidate_s
        if self.decision(now_mono) is None:
            self._wake()  # deadlines changed: wait_closed re-arms its timer

    def bind(self, subscription: Subscription) -> None:
        """Tie a hub subscription to this authorization: invalidation closes it."""
        self._subscription = subscription
        if self._closed is not None:
            subscription.close(self._closed.close_reason)

    async def wait_closed(self) -> CloseDecision:
        """Return when this authorization is invalidated (deadline timers included)."""
        while self.decision() is None:
            if self._signal is None:
                self._signal = asyncio.Event()
            self._signal.clear()
            remaining = min(self._deadline, self._lease_until) - self._owner.monotonic()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._signal.wait(), max(0.0, remaining))
        assert self._closed is not None
        return self._closed

    def release(self) -> None:
        """Unregister. Idempotent; the transport calls it from ``finally``."""
        if self._released:
            return
        self._released = True
        if self._closed is None:
            self._closed = CloseDecision(1000, "DETACHED")
        self._owner._unregister(self)


# ---- bounded revalidation -----------------------------------------------------------------


class RevalidationInFlightError(Exception):
    """A previous check for this session is still running; no new query was started."""


class RevalidationOverloadedError(Exception):
    """Too many checks admitted; refused without queueing (fail closed)."""


class RevalidationTimeoutError(Exception):
    """The outer deadline passed. The worker may still be running and keeps its capacity."""


class RevalidationGate:
    """At most ``max_concurrent`` running, ``max_pending`` admitted, one per key.

    ``admitted`` counts every job from admission until its worker *finishes*. A timed-out or
    cancelled caller does not release anything: the job keeps its slot until the underlying
    operation completes (or, if it never started, until it is cancelled safely).
    """

    def __init__(self, max_concurrent: int, max_pending: int, deadline_s: float) -> None:
        self.max_concurrent = max_concurrent
        self.max_pending = max_pending
        self.deadline_s = deadline_s
        self._slots = asyncio.Semaphore(max_concurrent)
        self._inflight: dict[str, asyncio.Task[object]] = {}
        self.running = 0

    @property
    def admitted(self) -> int:
        return len(self._inflight)

    def busy(self, key: str) -> bool:
        return key in self._inflight

    async def run(self, key: str, work: Callable[[], Awaitable[T]]) -> T:
        if key in self._inflight:
            raise RevalidationInFlightError(key)
        if len(self._inflight) >= self.max_pending:
            raise RevalidationOverloadedError(key)
        started = {"value": False}

        async def job() -> T:
            async with self._slots:
                started["value"] = True
                self.running += 1
                try:
                    return await work()
                finally:
                    self.running -= 1

        task: asyncio.Task[T] = asyncio.ensure_future(job())
        self._inflight[key] = task  # type: ignore[assignment]

        def finished(done: "asyncio.Task[T]") -> None:
            if self._inflight.get(key) is done:
                del self._inflight[key]
            if not done.cancelled():
                done.exception()  # retrieved: never "exception was never retrieved"

        task.add_done_callback(finished)
        try:
            done, _ = await asyncio.wait({task}, timeout=self.deadline_s)
        except asyncio.CancelledError:
            if not started["value"]:
                task.cancel()  # still waiting for a slot: no worker exists, safe to drop
            raise
        if not done:
            if not started["value"]:
                task.cancel()
            raise RevalidationTimeoutError(key)
        return task.result()


# ---- handshake rate limit per trusted peer ---------------------------------------------------


class PeerRateLimiter:
    """At most ``rate`` handshake attempts per peer per ``window_s``, tracking at most
    ``capacity`` peers. Entries idle for ``ttl_s`` are evicted when room is needed; if the map
    is full of live peers, new peers are refused (fail closed, never an unbounded map).

    The peer is the ASGI ``client`` address. ``ProxyHeadersMiddleware`` rewrites it only for
    ``SMARTHOME_TRUSTED_PROXY_IPS``; a forwarded header from anyone else is never read here."""

    def __init__(
        self,
        rate: int,
        window_s: float,
        capacity: int,
        ttl_s: float,
        monotonic: Callable[[], float],
    ) -> None:
        self.rate, self.window_s, self.capacity, self.ttl_s = rate, window_s, capacity, ttl_s
        self._monotonic = monotonic
        self._peers: dict[str, list[float]] = {}  # peer -> [window_start, count, last_seen]

    @property
    def tracked(self) -> int:
        return len(self._peers)

    def admit(self, peer: str) -> str | None:
        """Count one attempt. Returns a denial code, or None when admitted."""
        now = self._monotonic()
        entry = self._peers.get(peer)
        if entry is None:
            if len(self._peers) >= self.capacity:
                self._evict(now)
                if len(self._peers) >= self.capacity:
                    return "PEER_TRACKING_FULL"
            entry = self._peers[peer] = [now, 0.0, now]
        if now - entry[0] >= self.window_s:
            entry[0], entry[1] = now, 0.0
        entry[1] += 1
        entry[2] = now
        if entry[1] > self.rate:
            return "HANDSHAKE_RATE_LIMITED"
        return None

    def _evict(self, now: float) -> None:
        for peer in [p for p, e in self._peers.items() if now - e[2] >= self.ttl_s]:
            del self._peers[peer]


def peer_of(scope: dict[str, object]) -> str:
    client = scope.get("client")
    if isinstance(client, tuple | list) and client and isinstance(client[0], str):
        return client[0]
    return "unknown"


# ---- handshake reservations (F8, F9) --------------------------------------------------------


class _PendingHandshake:
    """A handshake between its capacity reservation and its registration.

    Invalidations processed meanwhile are recorded (bounded) and matched against the new
    authorization before it is registered. Discarded when the handshake ends either way."""

    __slots__ = ("events", "overflow", "limit")

    def __init__(self, limit: int) -> None:
        self.events: list[tuple[Callable[[WsAuthorization], bool], str]] = []
        self.overflow = False
        self.limit = limit

    def record(self, match: Callable[[WsAuthorization], bool], reason: str) -> None:
        if len(self.events) >= self.limit:
            self.overflow = True  # too many changes to replay: fail closed
            return
        self.events.append((match, reason))

    def denial(self, authorization: WsAuthorization) -> str | None:
        if self.overflow:
            return "AUTH_CHANGED"
        for match, reason in self.events:
            if match(authorization):
                return reason
        return None


_Identity = tuple[WsSubject, datetime | None, datetime | None, Member | None]


# ---- service ------------------------------------------------------------------------------


class WsAuthService:
    """Handshake authentication, the authorization registry, revalidation and hooks."""

    def __init__(
        self,
        settings: Settings,
        limits: WsAuthLimits | None = None,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Clock = utc_now,
    ) -> None:
        self.settings = settings
        self.limits = limits or WsAuthLimits()
        self.monotonic = monotonic
        self.clock = clock
        self.gate = RevalidationGate(
            self.limits.max_concurrent, self.limits.max_pending, self.limits.db_deadline_s
        )
        self._auth: AuthService | None = None
        self._membership: MembershipLookup | None = None
        self._reader: AuthorizationReader | None = None
        self._key_secret = secrets.token_bytes(32)  # per process: keys are never comparable
        self._all: set[WsAuthorization] = set()
        self._pending: set[_PendingHandshake] = set()
        self.peers = PeerRateLimiter(
            self.limits.handshake_rate,
            self.limits.handshake_window_s,
            self.limits.peer_capacity,
            self.limits.peer_ttl_s,
            lambda: self.monotonic(),
        )
        self._handshake_jobs: set[asyncio.Task[_Identity]] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._loop_task: asyncio.Task[None] | None = None
        self._closed = False

    def bind(
        self,
        auth: AuthService | None,
        membership: MembershipLookup,
        reader: AuthorizationReader | None = None,
    ) -> None:
        """Wire the existing AuthService and MembershipSource (done at startup)."""
        self._auth = auth
        self._membership = membership
        self._reader = reader or self._read
        self._closed = False

    @property
    def active(self) -> int:
        return len(self._all)

    @property
    def pending(self) -> int:
        """Handshakes holding an authorization reservation right now."""
        return len(self._pending)

    @property
    def handshake_jobs(self) -> int:
        """Lookup jobs still alive, including ones whose handshake already gave up."""
        return len(self._handshake_jobs)

    def session_key(self, subject: WsSubject) -> str:
        """Opaque per-process quota key: HMAC of the session (or dev user), not reversible."""
        material = (
            f"s:{subject.session_id}" if subject.session_id else f"d:{subject.user_id}"
        ).encode()
        return "k-" + hmac.new(self._key_secret, material, hashlib.sha256).hexdigest()[:32]

    # ---- handshake -----------------------------------------------------------------------

    async def authenticate(self, websocket: WebSocket, home_id: str) -> WsAuthorization:
        """Authenticate and authorize before accept. Raises HandshakeDenied."""
        if self._closed:
            raise HandshakeDenied("SHUTDOWN", SHUTDOWN_CLOSE_CODE)
        if self._membership is None:
            raise HandshakeDenied("AUTH_NOT_CONFIGURED", INTERNAL_CLOSE_CODE)
        scope = websocket.scope
        # Before any expensive work: bounded per-peer attempt counting (LLD §6).
        limited = self.peers.admit(peer_of(scope))
        if limited is not None:
            raise HandshakeDenied(limited, OVERLOAD_CLOSE_CODE)
        if scope.get("query_string"):
            raise HandshakeDenied("QUERY_NOT_ALLOWED")  # never accept tokens in the URL
        if SUBPROTOCOL not in scope.get("subprotocols", []):
            raise HandshakeDenied("SUBPROTOCOL_REQUIRED")
        denial = origin_denial(scope.get("headers", []), self.settings, scope.get("scheme", ""))
        if denial is not None:
            raise HandshakeDenied(denial)
        if type(home_id) is not str or not 1 <= len(home_id) <= 128:
            raise HandshakeDenied("NOT_FOUND")
        # F9: reserve before any await, so concurrent handshakes cannot overshoot.
        if len(self._all) + len(self._pending) >= self.limits.max_authorizations:
            raise HandshakeDenied("AUTH_CAPACITY", INTERNAL_CLOSE_CODE)
        if len(self._handshake_jobs) >= self.limits.max_handshakes:
            raise HandshakeDenied("HANDSHAKE_BUSY", INTERNAL_CLOSE_CODE)
        pending = _PendingHandshake(self.limits.max_handshake_invalidations)
        self._pending.add(pending)
        try:
            subject, absolute, idle, member = await self._run_lookup(websocket, home_id)
            if member is None:
                raise HandshakeDenied("NOT_FOUND")  # same answer for unknown home and non-member
            if self._closed:
                raise HandshakeDenied("SHUTDOWN", SHUTDOWN_CLOSE_CODE)
            context = WsAuthContext(
                home_id=home_id,
                user_id=subject.user_id,
                role=member.role,
                session_key=self.session_key(subject),
                dev=subject.dev,
            )
            authorization = WsAuthorization(
                self,
                subject,
                context,
                now_mono=self.monotonic(),
                now_wall=self.clock(),
                absolute_expires_at=absolute,
                idle_expires_at=idle,
            )
            if authorization.decision() is not None:
                raise HandshakeDenied("SESSION_EXPIRED")
            # F8: an invalidation processed during the awaits above may target this context.
            revoked = pending.denial(authorization)
            if revoked is not None:
                raise HandshakeDenied(revoked, AUTH_CLOSE_CODE)
            self._all.add(authorization)  # same synchronous step as the check above
            return authorization
        finally:
            self._pending.discard(pending)

    async def _run_lookup(self, websocket: WebSocket, home_id: str) -> _Identity:
        """Run session + membership lookups as one job with the handshake deadline.

        The job keeps its slot in ``_handshake_jobs`` until it really finishes: a deadline or
        a cancelled caller does not stop a database worker thread, so it is never cancelled
        once started and its late result is discarded."""
        job: asyncio.Task[_Identity] = asyncio.ensure_future(self._lookup(websocket, home_id))
        self._handshake_jobs.add(job)

        def finished(done: "asyncio.Task[_Identity]") -> None:
            self._handshake_jobs.discard(done)
            if not done.cancelled():
                done.exception()  # retrieved: never "exception was never retrieved"

        job.add_done_callback(finished)
        done, _ = await asyncio.wait({job}, timeout=self.limits.handshake_deadline_s)
        if not done:
            raise HandshakeDenied("HANDSHAKE_TIMEOUT", INTERNAL_CLOSE_CODE)
        return job.result()

    async def _lookup(self, websocket: WebSocket, home_id: str) -> _Identity:
        assert self._membership is not None
        try:
            subject, absolute, idle = await self._identify(websocket)
            member = await self._membership.get(home_id, subject.user_id)
        except HandshakeDenied:
            raise
        except Exception as exc:
            logger.error("WS_HANDSHAKE_AUTH_FAILED type=%s", type(exc).__name__)
            raise HandshakeDenied("AUTH_UNAVAILABLE", INTERNAL_CLOSE_CODE) from None
        return subject, absolute, idle, member

    async def _identify(
        self, websocket: WebSocket
    ) -> tuple[WsSubject, datetime | None, datetime | None]:
        token = websocket.cookies.get(COOKIE_NAME)
        if self._auth is not None and token:
            session = await self._auth.authenticate_session(token)  # handshake = user activity
            if session is not None:
                principal = session.principal
                assert principal.session_id is not None
                return (
                    WsSubject(principal.user_id, principal.session_id),
                    session.absolute_expires_at,
                    session.idle_expires_at,
                )
        if self.settings.dev_identity_enabled:  # Settings refuses this outside local/test
            dev_user = websocket.headers.get("x-dev-user")
            if dev_user:
                return WsSubject(dev_user, None, dev=True), None, None
        if self._auth is None and not self.settings.dev_identity_enabled:
            raise HandshakeDenied("AUTH_NOT_CONFIGURED")
        raise HandshakeDenied("UNAUTHENTICATED")

    # ---- revalidation --------------------------------------------------------------------

    async def _read(
        self, subject: WsSubject, home_ids: frozenset[str]
    ) -> SessionAuthorization | None:
        if subject.session_id is not None:
            if self._auth is None:
                return None
            return await self._auth.revalidate_session(
                subject.session_id, home_ids, self.limits.statement_timeout_ms
            )
        assert self._membership is not None
        roles: dict[str, Role] = {}
        for home_id in sorted(home_ids):
            member = await self._membership.get(home_id, subject.user_id)
            if member is not None:
                roles[home_id] = member.role
        return SessionAuthorization(subject.user_id, None, None, roles)

    def enforce_deadlines(self) -> int:
        """Invalidate every authorization whose deadline or lease has passed, and release
        authorizations no route adopted within the handshake deadline (the peer went away
        between the gate and the route). Returns the number invalidated."""
        now = self.monotonic()
        count = 0
        for authorization in list(self._all):
            if (
                not authorization.adopted
                and now - authorization.created_mono >= self.limits.handshake_deadline_s
            ):
                authorization.invalidate(internal_failure("NOT_ADOPTED"))
                authorization.release()
                count += 1
            elif authorization.closed is None and authorization.decision(now) is not None:
                count += 1
        return count

    def start_due_revalidations(self) -> list[asyncio.Task[None]]:
        """One scheduler pass: group due authorizations by session (one query per session) and
        start bounded checks. A session whose previous check is still running is skipped: its
        lease is not extended and will expire if the worker stays stuck."""
        now = self.monotonic()
        self.enforce_deadlines()
        groups: dict[str, list[WsAuthorization]] = {}
        for authorization in self._all:
            if authorization.closed is None and now >= authorization.next_check:
                groups.setdefault(authorization.context.session_key, []).append(authorization)
        started = []
        for key, members in groups.items():
            if self.gate.busy(key):
                continue
            task = asyncio.ensure_future(self._revalidate(key, members))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
            started.append(task)
        return started

    async def revalidate_now(self) -> None:
        """Test/ops helper: run one pass and wait for the checks it started."""
        tasks = self.start_due_revalidations()
        if tasks:
            await asyncio.gather(*tasks)

    async def _revalidate(self, key: str, members: list[WsAuthorization]) -> None:
        assert self._reader is not None
        reader = self._reader
        subject = members[0].subject
        homes = frozenset(a.context.home_id for a in members)
        started = self.monotonic()
        try:
            state = await self.gate.run(key, lambda: reader(subject, homes))
        except RevalidationInFlightError:
            return
        except RevalidationOverloadedError:
            failure = internal_failure("AUTH_REVALIDATION_OVERLOADED")
        except RevalidationTimeoutError:
            failure = internal_failure("AUTH_REVALIDATION_TIMEOUT")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("WS_REVALIDATION_FAILED type=%s", type(exc).__name__)
            failure = internal_failure("AUTH_REVALIDATION_FAILED")
        else:
            for authorization in members:
                authorization.apply(state, started)
            return
        for authorization in members:
            authorization.invalidate(failure)

    def start(self) -> None:
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = asyncio.create_task(self._run(), name="ws-auth-revalidation")

    async def stop(self, timeout_s: float = 5.0) -> None:
        """Refuse new handshakes, close every authorization (1001) and stop the scheduler.
        Running revalidation workers are not abandoned silently: they finish on their own and
        release capacity then; their results are ignored."""
        self._closed = True
        for authorization in list(self._all):
            authorization.invalidate(CloseDecision(SHUTDOWN_CLOSE_CODE, "SHUTDOWN"))
        task, self._loop_task = self._loop_task, None
        pending = [t for t in (task, *self._tasks) if t is not None]
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.wait(pending, timeout=timeout_s)

    async def _run(self) -> None:
        while True:
            try:
                self.start_due_revalidations()
            except Exception as exc:
                logger.error("WS_REVALIDATION_TICK_FAILED type=%s", type(exc).__name__)
            await asyncio.sleep(self.limits.tick_s)

    # ---- invalidation hooks (call only after the change committed) -----------------------

    def session_revoked(self, session_id: str | None, reason: str = "SESSION_REVOKED") -> int:
        if not session_id:
            return 0
        return self._invalidate_where(lambda a: a.subject.session_id == session_id, reason)

    def user_sessions_revoked(
        self, user_id: str, keep_session_id: str | None = None, reason: str = "SESSION_REVOKED"
    ) -> int:
        return self._invalidate_where(
            lambda a: (
                a.subject.user_id == user_id
                and (keep_session_id is None or a.subject.session_id != keep_session_id)
            ),
            reason,
        )

    def user_disabled(self, user_id: str) -> int:
        return self.user_sessions_revoked(user_id, reason="USER_DISABLED")

    def membership_changed(self, home_id: str, user_id: str) -> int:
        """Removal or role change: the connection must reconnect with its current role."""
        return self._invalidate_where(
            lambda a: a.context.home_id == home_id and a.subject.user_id == user_id,
            "MEMBERSHIP_CHANGED",
        )

    def _invalidate_where(self, match: Callable[[WsAuthorization], bool], reason: str) -> int:
        for pending in self._pending:  # F8: handshakes still awaiting see it before registering
            pending.record(match, reason)
        hits = [a for a in self._all if a.closed is None and match(a)]
        for authorization in hits:
            authorization.invalidate(auth_failure(reason))
        return len(hits)

    def _unregister(self, authorization: WsAuthorization) -> None:
        self._all.discard(authorization)


# ---- Event Hub boundary (consumed by S2-04) ------------------------------------------------


def attach_authorized(hub: EventHub, authorization: WsAuthorization) -> Attachment:
    """Admit to the hub under the authorized context. Authorization is checked before and
    after the synchronous attach; on failure nothing stays registered in the hub. The caller
    must call ``authorize()`` again after every await and before sending the snapshot."""
    authorization.authorize()
    context = authorization.context
    # Guests get the filtered stream: no household command activity, no private device readings
    # (see hub.restricted_snapshot_data and hub._guest_event_data).
    attachment = hub.attach(
        context.home_id, context.session_key, restricted=context.role is Role.GUEST
    )
    try:
        authorization.authorize()
    except AuthorizationClosedError:
        attachment.subscription.release()
        raise
    authorization.bind(attachment.subscription)
    return attachment


def next_authorized_frame(
    authorization: WsAuthorization, subscription: Subscription
) -> bytes | None:
    """Pre-delivery gate for the S2-04 sender: authorization first, then the hub's own
    generation check inside ``begin_delivery``. Raises AuthorizationClosedError or
    SubscriptionClosedError."""
    authorization.authorize()
    return subscription.begin_delivery()


# ---- FastAPI wiring ---------------------------------------------------------------------------


async def authenticate_websocket(websocket: WebSocket) -> None:
    """WebSocket branch of the application-wide dependency. Runs before the route body, so
    before accept. Unknown routes are refused; the route only reads the stored result."""
    service: WsAuthService | None = getattr(websocket.app.state, "ws_auth", None)
    allowed: Iterable[str] = getattr(websocket.app.state, "ws_routes", AUTHENTICATED_WS_ROUTES)
    route = websocket.scope.get("route")
    path = getattr(route, "path", None)
    try:
        if service is None:
            raise HandshakeDenied("AUTH_NOT_CONFIGURED", INTERNAL_CLOSE_CODE)
        if path is None or path not in allowed:
            raise HandshakeDenied("ROUTE_NOT_ALLOWED")
        home_id = websocket.path_params.get("home_id")
        if not isinstance(home_id, str):
            raise HandshakeDenied("ROUTE_NOT_ALLOWED")
        # A retired home answers like an unknown home, before any membership lookup.
        if home_id == RETIRED_HOME_ID:
            raise HandshakeDenied("NOT_FOUND")
        websocket.state.ws_authorization = await service.authenticate(websocket, home_id)
    except HandshakeDenied as denied:
        logger.info("WS_HANDSHAKE_DENIED reason=%s", denied.reason)
        raise WebSocketException(code=denied.code, reason=denied.reason) from None


def get_ws_authorization(websocket: WebSocket) -> WsAuthorization:
    """The authorization the gate stored. Raises if the gate did not run (programming error)."""
    authorization = getattr(websocket.state, "ws_authorization", None)
    if not isinstance(authorization, WsAuthorization):
        raise RuntimeError("WebSocket route reached without the authentication gate")
    authorization.adopted = True
    return authorization
