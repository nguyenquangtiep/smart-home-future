"""Managed gateway lifecycle, factory registry and supervisor (LLD P0-09 §3/§3.2, S2-05).

``DeviceGateway`` (``send``/``subscribe``) is unchanged: ControlService keeps calling only that.
``ManagedGateway`` adds the separate lifecycle ``start()`` / ``wait_ready(timeout)`` / ``stop()``
and a ``GatewayLifecycle`` holding the current ``GatewayState``. The ``GatewaySupervisor`` owns
every gateway instance built from the validated database configuration:

* builds instances through a factory chosen by ``GatewayConnection.kind`` (the database is the
  source of truth; ``Settings.device_gateway`` is a legacy value that never overrides it);
* never builds, resolves secrets for or connects a disabled gateway;
* starts enabled gateways with at most ``start_concurrency`` (4) at once and one shared
  monotonic budget (30 s) for the initial synchronization, not 30 s per gateway;
* turns fatal problems (invalid configuration, missing secret, confirmed authentication failure,
  an adapter that does not exist yet) into ``GatewayFatalError`` so startup fails closed, while an
  ordinary network timeout leaves the gateway not ready (degraded operation, no fallback);
* answers ``available(gateway_id)``: only READY or DEGRADED gateways whose ``commands_enabled``
  is true accept commands, and none after shutdown begins;
* fatal failures (AUTH_FAILED, FAILED) can be entered during startup or at runtime and are never
  retried automatically (F16); start() calls that outlive the startup budget stay owned (F15).
* stops every instance exactly once, joining their tasks within a bounded time.

States are only entered through ``GatewayLifecycle.transition``, which refuses moves the state
machine does not allow, so an adapter cannot report READY without passing synchronization.
"""

import asyncio
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from smarthome.core.logging import get_logger
from smarthome.domain.models import Device, GatewayConnection
from smarthome.domain.state import Clock, utc_now
from smarthome.gateway.base import DeviceGateway

logger = get_logger("gateway.lifecycle")

START_CONCURRENCY = 4
SYNC_BUDGET_S = 30.0
STOP_TIMEOUT_S = 5.0


class GatewayState(StrEnum):
    DISABLED = "disabled"  # configured with enabled=false: no instance, no network, no secret
    INACTIVE = "inactive"  # built, not started
    STARTING = "starting"
    CONNECTING = "connecting"
    AUTHENTICATING = "authenticating"
    SUBSCRIBING = "subscribing"
    SNAPSHOTTING = "snapshotting"  # initial synchronization; commands not yet accepted
    READY = "ready"
    DEGRADED = "degraded"  # alive, some entities unavailable; good entities stay usable
    BACKOFF = "backoff"  # offline, waiting to reconnect
    AUTH_FAILED = "auth_failed"  # credentials or subscription refused: no automatic retry
    FAILED = "failed"  # fatal endpoint/certificate/protocol problem: no automatic retry (F16)
    STOPPING = "stopping"
    STOPPED = "stopped"


class GatewayFailure(StrEnum):
    CONFIG_INVALID = "CONFIG_INVALID"
    GATEWAY_ID_REUSED = "GATEWAY_ID_REUSED"
    SECRET_REF_UNSUPPORTED = "SECRET_REF_UNSUPPORTED"
    SECRET_MISSING = "SECRET_MISSING"
    SECRET_SHARED = "SECRET_SHARED"
    URL_REJECTED = "URL_REJECTED"
    TLS_CONFIG_INVALID = "TLS_CONFIG_INVALID"
    ADAPTER_NOT_IMPLEMENTED = "ADAPTER_NOT_IMPLEMENTED"
    AUTH_INVALID = "AUTH_INVALID"
    SUBSCRIPTION_UNAUTHORIZED = "SUBSCRIPTION_UNAUTHORIZED"
    ENDPOINT_REJECTED = "ENDPOINT_REJECTED"  # resolved address/redirect outside the policy
    TLS_CERT_INVALID = "TLS_CERT_INVALID"  # certificate untrusted or hostname mismatch
    PROTOCOL_INCOMPATIBLE = "PROTOCOL_INCOMPATIBLE"  # malformed protocol, repeatedly
    NETWORK_UNAVAILABLE = "NETWORK_UNAVAILABLE"
    CONNECT_TIMEOUT = "CONNECT_TIMEOUT"
    AUTH_TIMEOUT = "AUTH_TIMEOUT"
    CONNECTION_LOST = "CONNECTION_LOST"
    PONG_TIMEOUT = "PONG_TIMEOUT"
    PROTOCOL_ERROR = "PROTOCOL_ERROR"  # one malformed exchange: reconnect and resynchronize
    BUFFER_OVERFLOW = "BUFFER_OVERFLOW"
    REQUEST_FAILED = "REQUEST_FAILED"
    SYNC_TIMEOUT = "SYNC_TIMEOUT"
    START_FAILED = "START_FAILED"
    STOP_TIMEOUT = "STOP_TIMEOUT"


# Commands are accepted only here; also the states that count as "synchronized".
ACCEPTS_COMMANDS: frozenset[GatewayState] = frozenset({GatewayState.READY, GatewayState.DEGRADED})
FINAL: frozenset[GatewayState] = frozenset({GatewayState.STOPPED, GatewayState.DISABLED})
# Fatal: no automatic retry; an operator fixes the configuration/secret and restarts (F16).
FATAL: frozenset[GatewayState] = frozenset({GatewayState.AUTH_FAILED, GatewayState.FAILED})

_S = GatewayState
_STOPPABLE = frozenset(
    {
        _S.STARTING,
        _S.CONNECTING,
        _S.AUTHENTICATING,
        _S.SUBSCRIBING,
        _S.SNAPSHOTTING,
        _S.READY,
        _S.DEGRADED,
        _S.BACKOFF,
        _S.AUTH_FAILED,
        _S.FAILED,
    }
)
# F16: a fatal endpoint/certificate/protocol failure can be recognized during startup or at
# runtime (a reconnect meets a changed certificate, a redirect, a rebinding DNS answer...).
_FAILABLE = frozenset(
    {
        _S.STARTING,
        _S.CONNECTING,
        _S.AUTHENTICATING,
        _S.SUBSCRIBING,
        _S.SNAPSHOTTING,
        _S.READY,
        _S.DEGRADED,
        _S.BACKOFF,
    }
)
ALLOWED_TRANSITIONS: Mapping[GatewayState, frozenset[GatewayState]] = {
    _S.INACTIVE: frozenset({_S.STARTING, _S.STOPPED}),
    # A gateway without a network stage (the simulator) synchronizes directly.
    _S.STARTING: frozenset({_S.CONNECTING, _S.SNAPSHOTTING, _S.STOPPED}),
    _S.CONNECTING: frozenset({_S.AUTHENTICATING, _S.BACKOFF}),
    _S.AUTHENTICATING: frozenset({_S.SUBSCRIBING, _S.AUTH_FAILED, _S.BACKOFF}),
    _S.SUBSCRIBING: frozenset({_S.SNAPSHOTTING, _S.AUTH_FAILED, _S.BACKOFF}),
    _S.SNAPSHOTTING: frozenset({_S.READY, _S.DEGRADED, _S.BACKOFF}),
    _S.READY: frozenset({_S.DEGRADED, _S.BACKOFF}),
    _S.DEGRADED: frozenset({_S.READY, _S.BACKOFF}),
    _S.BACKOFF: frozenset({_S.CONNECTING}),
    _S.AUTH_FAILED: frozenset(),
    _S.FAILED: frozenset(),
    _S.STOPPING: frozenset({_S.STOPPED}),
    _S.STOPPED: frozenset(),
    _S.DISABLED: frozenset(),
}


_FATAL_MESSAGES: Mapping[GatewayFailure, str] = {
    GatewayFailure.AUTH_INVALID: "authentication was refused",
    GatewayFailure.SUBSCRIPTION_UNAUTHORIZED: "the account may not subscribe to state changes",
    GatewayFailure.ENDPOINT_REJECTED: "the endpoint resolved or redirected outside the policy",
    GatewayFailure.TLS_CERT_INVALID: "the TLS certificate is untrusted or for another host",
    GatewayFailure.PROTOCOL_INCOMPATIBLE: "the gateway protocol is repeatedly malformed",
}


class GatewayFatalError(RuntimeError):
    """The application must not start (or keep using) this gateway. Fixed code, no secrets."""

    def __init__(self, gateway_id: str, failure: GatewayFailure, message: str) -> None:
        self.gateway_id = gateway_id
        self.failure = failure
        super().__init__(f"gateway {gateway_id!r}: {failure.value}: {message}")


class IllegalTransitionError(RuntimeError):
    pass


@dataclass(frozen=True)
class GatewayStatus:
    gateway_id: str
    home_id: str
    kind: str
    state: GatewayState
    failure: GatewayFailure | None
    changed_at: datetime

    @property
    def accepts_commands(self) -> bool:
        return self.state in ACCEPTS_COMMANDS


TransitionListener = Callable[[GatewayState, GatewayFailure | None], None]


class GatewayLifecycle:
    """Current state of one managed gateway plus waiters. Synchronous transitions only."""

    def __init__(self, gateway_id: str) -> None:
        self.gateway_id = gateway_id
        self.state = GatewayState.INACTIVE
        self.failure: GatewayFailure | None = None
        self._changed = asyncio.Event()
        self._listeners: list[TransitionListener] = []

    def watch(self, listener: TransitionListener) -> None:
        self._listeners.append(listener)

    def transition(self, new: GatewayState, failure: GatewayFailure | None = None) -> None:
        current = self.state
        allowed = (
            ALLOWED_TRANSITIONS[current]
            | ({GatewayState.STOPPING} if current in _STOPPABLE else set())
            | ({GatewayState.FAILED} if current in _FAILABLE else set())
        )
        if new not in allowed:
            raise IllegalTransitionError(f"{current.value} -> {new.value}")
        self.state = new
        if failure is not None or new in ACCEPTS_COMMANDS:
            self.failure = failure
        self._changed.set()
        self._changed = asyncio.Event()
        for listener in list(self._listeners):
            try:
                listener(new, self.failure)
            except Exception as exc:  # a listener must not break the adapter
                logger.error("GATEWAY_LISTENER_FAILED type=%s", type(exc).__name__)

    async def wait_settled(self, timeout: float) -> GatewayState:
        """Wait until READY/DEGRADED or a state that ends the startup attempt.

        Returns the state reached (or the current one on timeout). Raises GatewayFatalError on
        AUTH_FAILED or FAILED: invalid credentials, a refused certificate or endpoint, or an
        incompatible protocol at startup stop the application (F16).
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.0, timeout)
        while True:
            state = self.state
            if state in FATAL:
                failure = self.failure or GatewayFailure.AUTH_INVALID
                raise GatewayFatalError(
                    self.gateway_id, failure, _FATAL_MESSAGES.get(failure, "fatal gateway failure")
                )
            if state in ACCEPTS_COMMANDS or state in FINAL or state is GatewayState.STOPPING:
                return state
            remaining = deadline - loop.time()
            if remaining <= 0:
                return state
            changed = self._changed
            try:
                await asyncio.wait_for(changed.wait(), remaining)
            except TimeoutError:
                return self.state


class ManagedGateway(DeviceGateway, Protocol):
    """A ``DeviceGateway`` whose instance the supervisor starts and stops."""

    gateway_id: str
    lifecycle: GatewayLifecycle
    # Separate readiness boundary (S2-06): a synchronized protocol connection does not mean the
    # adapter can control devices. False means every command is refused before dispatch even
    # while READY (the HA adapter until the S2-07/S2-08 mappings exist).
    commands_enabled: bool

    async def start(self) -> None:
        """Begin connecting/synchronizing; return promptly. Raise GatewayFatalError when the
        configuration is unusable. Must not send any device command."""
        ...

    async def wait_ready(self, timeout: float) -> GatewayState:
        """``lifecycle.wait_settled(timeout)``: READY/DEGRADED, or the state at timeout."""
        ...

    async def stop(self) -> None:
        """Idempotent: stop sending and reporting, cancel and join owned tasks. Never sends a
        device command (no "turn everything off")."""
        ...


@dataclass(frozen=True)
class GatewayContext:
    """What a factory may use. ``secrets``/``endpoints`` are only touched for enabled gateways."""

    settings: object
    secrets: object  # SecretResolver
    endpoints: object  # EndpointPolicy
    initial_state: Mapping[str, Mapping[object, object]] = field(default_factory=dict)
    profiles: object = None  # ProfileRegistry (S2-07); None means no trust


GatewayFactory = Callable[[GatewayConnection, Sequence[Device], GatewayContext], ManagedGateway]


class GatewaySupervisor:
    def __init__(
        self,
        connections: Iterable[GatewayConnection],
        devices: Iterable[Device],
        factories: Mapping[str, GatewayFactory],
        context: GatewayContext,
        *,
        start_concurrency: int = START_CONCURRENCY,
        sync_budget_s: float = SYNC_BUDGET_S,
        stop_timeout_s: float = STOP_TIMEOUT_S,
        clock: Clock = utc_now,
        monotonic: Callable[[], float] = time.monotonic,
        on_change: Callable[[GatewayStatus], None] | None = None,
    ) -> None:
        if type(start_concurrency) is not int or not 1 <= start_concurrency <= 16:
            raise ValueError("start_concurrency must be an integer in 1..16")
        if not 0 < sync_budget_s <= 120:
            raise ValueError("sync_budget_s must be in (0, 120]")
        self.connections = tuple(connections)
        self._devices = tuple(devices)
        self.factories = dict(factories)
        self.context = context
        self.start_concurrency = start_concurrency
        self.sync_budget_s = sync_budget_s
        self.stop_timeout_s = stop_timeout_s
        self._clock = clock
        self._mono = monotonic
        self.on_change = on_change
        self.instances: dict[str, ManagedGateway] = {}
        self._status: dict[str, GatewayStatus] = {}
        self._closed = False
        self._built = False
        self._stop_task: asyncio.Task[None] | None = None
        self.started: set[str] = set()
        # F15: start() calls still running when the startup budget ended. Owned here, awaited
        # (bounded) by stop_all after each gateway was told to stop.
        self._pending_starts: set[asyncio.Task[None]] = set()
        self.max_concurrent_starts = 0  # observed, for tests and diagnostics
        self._starting = 0

    # ---- build ---------------------------------------------------------------------------

    def build(self) -> dict[str, DeviceGateway]:
        """Create inactive instances for enabled gateways. Raises GatewayFatalError."""
        if self._built:
            raise RuntimeError("the supervisor was already built")
        self._built = True
        try:
            return self._build()
        except BaseException:
            # F15: a later factory failed. Instances already built are inactive (factories
            # open nothing), but they are discarded explicitly so none outlives the failure.
            for gateway in self.instances.values():
                if gateway.lifecycle.state is GatewayState.INACTIVE:
                    gateway.lifecycle.transition(GatewayState.STOPPED)
            self.instances.clear()
            raise

    def _build(self) -> dict[str, DeviceGateway]:
        seen: set[str] = set()
        for conn in self.connections:
            if conn.id in seen:
                raise GatewayFatalError(
                    conn.id, GatewayFailure.GATEWAY_ID_REUSED, "gateway id used by two homes"
                )
            seen.add(conn.id)
        for device in self._devices:
            owner = next((c for c in self.connections if c.id == device.gateway), None)
            if owner is None or owner.home_id != device.home_id:
                raise GatewayFatalError(
                    device.gateway,
                    GatewayFailure.CONFIG_INVALID,
                    f"device {device.id!r} is not bound to a gateway of its own home",
                )
        bind = getattr(self.context.secrets, "bind", None)
        if bind is not None:
            needs_secret = [c for c in self.connections if c.enabled and c.kind != "simulator"]
            try:
                bind(needs_secret)
            except ValueError as exc:
                code = getattr(exc, "code", "SECRET_REF_UNSUPPORTED")
                failure = GatewayFailure.__members__.get(code, GatewayFailure.CONFIG_INVALID)
                gateway_id = needs_secret[0].id if needs_secret else "?"
                detail = getattr(exc, "detail", "invalid secret reference")
                raise GatewayFatalError(gateway_id, failure, detail) from None
        for conn in self.connections:
            if not conn.enabled:
                self._set(conn, GatewayState.DISABLED, None)
                continue
            factory = self.factories.get(conn.kind)
            if factory is None:
                raise GatewayFatalError(
                    conn.id, GatewayFailure.ADAPTER_NOT_IMPLEMENTED, f"no adapter for {conn.kind!r}"
                )
            devices = [d for d in self._devices if d.gateway == conn.id]
            gateway = factory(conn, devices, self.context)
            if gateway.gateway_id != conn.id:
                raise GatewayFatalError(
                    conn.id, GatewayFailure.CONFIG_INVALID, "factory returned another gateway id"
                )
            self.instances[conn.id] = gateway
            gateway.lifecycle.watch(self._watcher(conn))
            self._set(conn, gateway.lifecycle.state, None)
        return dict(self.instances)

    def _watcher(self, conn: GatewayConnection) -> TransitionListener:
        def changed(state: GatewayState, failure: GatewayFailure | None) -> None:
            self._set(conn, state, failure)

        return changed

    def _set(
        self, conn: GatewayConnection, state: GatewayState, failure: GatewayFailure | None
    ) -> None:
        status = GatewayStatus(conn.id, conn.home_id, conn.kind, state, failure, self._clock())
        self._status[conn.id] = status
        logger.info(
            "GATEWAY_STATE gateway=%s state=%s failure=%s",
            conn.id,
            state.value,
            failure.value if failure else "-",
        )
        if self.on_change is not None:
            try:
                self.on_change(status)
            except Exception as exc:
                logger.error("GATEWAY_STATUS_LISTENER_FAILED type=%s", type(exc).__name__)

    # ---- queries -------------------------------------------------------------------------

    def status(self, gateway_id: str) -> GatewayStatus | None:
        return self._status.get(gateway_id)

    def statuses(self) -> list[GatewayStatus]:
        return [self._status[c.id] for c in self.connections if c.id in self._status]

    def available(self, gateway_id: str) -> bool:
        if self._closed:
            return False
        gateway = self.instances.get(gateway_id)
        return (
            gateway is not None
            and gateway.lifecycle.state in ACCEPTS_COMMANDS
            and getattr(gateway, "commands_enabled", True)
        )

    @property
    def closed(self) -> bool:
        return self._closed

    # ---- start ---------------------------------------------------------------------------

    async def start_all(self) -> frozenset[str]:
        """Start enabled gateways (≤ start_concurrency at once) under one shared deadline.

        Returns the ids synchronized (READY/DEGRADED) when the budget ends. A gateway that is
        still connecting keeps running and may become ready later; it is simply not counted.
        Raises GatewayFatalError for a fatal configuration or authentication problem; the
        caller then stops the supervisor (instances already started are stopped there).
        """
        if self._closed:
            raise RuntimeError("the supervisor is stopping")
        deadline = self._mono() + self.sync_budget_s
        slots = asyncio.Semaphore(self.start_concurrency)

        async def start_one(gateway: ManagedGateway) -> None:
            async with slots:
                self._starting += 1
                self.max_concurrent_starts = max(self.max_concurrent_starts, self._starting)
                try:
                    self.started.add(gateway.gateway_id)
                    await self._bounded(gateway.start(), deadline, gateway, "start")
                    remaining = max(0.0, deadline - self._mono())
                    await gateway.wait_ready(remaining)
                finally:
                    self._starting -= 1

        try:
            async with asyncio.TaskGroup() as group:
                for gateway in self.instances.values():
                    group.create_task(
                        start_one(gateway), name=f"gateway-start-{gateway.gateway_id}"
                    )
        except BaseExceptionGroup as group_error:
            # The first fatal problem names the gateway; anything else is a defect: fail closed.
            errors = list(_leaves(group_error))
            fatal = next((e for e in errors if isinstance(e, GatewayFatalError)), None)
            if fatal is not None:
                raise fatal from None
            first = errors[0]
            if not isinstance(first, Exception):
                raise first from None
            gid = "?"
            raise GatewayFatalError(
                gid, GatewayFailure.START_FAILED, f"unexpected {type(first).__name__}"
            ) from None
        synced = frozenset(
            gid for gid, gw in self.instances.items() if gw.lifecycle.state in ACCEPTS_COMMANDS
        )
        for gid in self.instances.keys() - synced:
            logger.warning("GATEWAY_NOT_SYNCED gateway=%s code=SYNC_TIMEOUT", gid)
        return synced

    async def _bounded(
        self, work: "asyncio.Future[None] | object", deadline: float, gateway: object, what: str
    ) -> None:
        remaining = max(0.0, deadline - self._mono())
        task = asyncio.ensure_future(work)  # type: ignore[arg-type]
        try:
            done, _ = await asyncio.wait({task}, timeout=remaining)
        except asyncio.CancelledError:
            # Startup was cancelled (another gateway failed fatally, or the app is stopping):
            # the start() keeps an owner instead of running on unobserved (F15).
            self._own_pending(task)
            raise
        if not done:
            # The supervisor keeps owning the slow start(): stop_all() stops the gateway first,
            # then awaits (bounded) and finally cancels this task. Never left unowned (F15).
            logger.warning("GATEWAY_START_SLOW gateway=%s", getattr(gateway, "gateway_id", "?"))
            self._own_pending(task)
            return
        task.result()

    def _own_pending(self, task: "asyncio.Future[None]") -> None:
        if task.done():
            return
        self._pending_starts.add(task)  # type: ignore[arg-type]
        task.add_done_callback(self._pending_starts.discard)  # type: ignore[arg-type]
        task.add_done_callback(lambda t: t.cancelled() or t.exception())

    @property
    def pending_starts(self) -> int:
        return len(self._pending_starts)

    # ---- stop ----------------------------------------------------------------------------

    def close_admission(self) -> None:
        """No gateway accepts commands from now on (synchronous, first step of shutdown)."""
        self._closed = True

    async def stop_all(self) -> None:
        """Stop every instance once (concurrently), each within ``stop_timeout_s``. Idempotent:
        a second call waits for the first one."""
        self._closed = True
        if self._stop_task is None:
            self._stop_task = asyncio.ensure_future(self._stop_all())
        await asyncio.shield(self._stop_task)

    async def _stop_all(self) -> None:
        async def stop_one(gateway: ManagedGateway) -> None:
            task = asyncio.ensure_future(gateway.stop())
            done, _ = await asyncio.wait({task}, timeout=self.stop_timeout_s)
            if done:
                exc = task.exception()
                if exc is not None:
                    logger.error(
                        "GATEWAY_STOP_FAILED gateway=%s type=%s",
                        gateway.gateway_id,
                        type(exc).__name__,
                    )
                return
            # Not abandoned silently: the stop keeps running and its result is logged.
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
            logger.error(
                "GATEWAY_STOP_TIMEOUT gateway=%s code=%s",
                gateway.gateway_id,
                GatewayFailure.STOP_TIMEOUT.value,
            )

        await asyncio.gather(*(stop_one(gw) for gw in self.instances.values()))
        pending = list(self._pending_starts)
        if pending:
            _, late = await asyncio.wait(pending, timeout=self.stop_timeout_s)
            for task in late:
                task.cancel()
            if late:
                await asyncio.wait(late, timeout=self.stop_timeout_s)


def _leaves(group: BaseExceptionGroup) -> Iterable[BaseException]:
    for exc in group.exceptions:
        if isinstance(exc, BaseExceptionGroup):
            yield from _leaves(exc)
        else:
            yield exc
