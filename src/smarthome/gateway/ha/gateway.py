"""Managed Home Assistant gateway: lifecycle, reconnect, synchronization and bounded reports.

``HomeAssistantGateway`` implements ``ManagedGateway`` (S2-05) on top of the S2-06 protocol
client. One background task (``_run``) owns every connection epoch:

``STARTING → CONNECTING → AUTHENTICATING → SUBSCRIBING → SNAPSHOTTING → READY``

* every attempt is a new epoch: new socket, new ``RequestRegistry`` (ids from 1), fresh
  authentication, subscription and snapshot; nothing of an old epoch is reused, and reports of
  an old epoch still queued are dropped;
* ``state_changed`` is subscribed before ``get_states``; events received meanwhile are buffered
  (in receive order) and handed over with the snapshot, then live events go to a bounded report
  queue consumed by a separate worker, so the receive loop never waits for report processing;
* limits (application level): 4 MiB per message, 5 000 snapshot entities, 1 024 queued events,
  one 4 MiB byte budget shared by the synchronization buffer, the snapshot and the report queue
  (bytes stay counted until the sink has processed them). Overflow ends the epoch
  (``BUFFER_OVERFLOW``): nothing is dropped while READY. These bound queued protocol data, not
  the total memory of the process (parsed objects, the library buffers and Python overhead come
  on top);
* HA ping every 20 s, pong within 10 s (transport liveness only);
* retry policy (``ReconnectPolicy``): full-jitter exponential backoff capped at 60 s, at most six
  attempts in any rolling 60 s window, backoff reset only after 60 s of stable READY. Fatal
  failures (``auth_invalid``, refused subscription, certificate, endpoint/redirect, repeatedly
  malformed protocol) enter AUTH_FAILED/FAILED and are never retried automatically (F16);
* ``stop()`` (idempotent) cancels the owner task, which closes the socket, fails pending requests,
  cancels the report worker, and makes ``send``/reports inert. No device command is sent.

Readiness boundary: READY means the protocol connection is synchronized; DEGRADED means it is
synchronized but some configured entities or capabilities are unusable (reported by the mapping
sink). S2-08 enables dispatch (``commands_enabled``): ``send`` runs only after a per-capability
admission check (``admission_block``: trusted, approved profile, unconflicted, online, allowlisted
service) and opens the verification window at the real transmission boundary
(``mark_dispatched``). Readiness alone never authorizes a command, and a command is verified only
by a state that carries its own HA context id (``requires_correlation``).
Raw HA state is ordered in ``HaStateLedger``; the factory installs ``sink.HaMappingSink``, which
maps configured entities and reports through this gateway's scoped listeners (``_emit``).
"""

import asyncio
import contextlib
import random
import ssl
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import SecretStr

from smarthome.core.logging import get_logger
from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.models import Device, GatewayConnection
from smarthome.domain.state import Clock, utc_now
from smarthome.gateway.base import GatewayError, GatewayOutcomeUnknown, ReportListener, StateReport
from smarthome.gateway.dispatch import mark_dispatched, may_transmit
from smarthome.gateway.endpoint import EndpointPolicy, Resolver, ValidatedEndpoint
from smarthome.gateway.ha import protocol
from smarthome.gateway.ha.client import (
    FATAL_AUTH,
    ConnectOptions,
    EpochFailure,
    HaSession,
    TransmissionRefused,
    classify_connect_error,
    open_connection,
    remaining,
)
from smarthome.gateway.ha.mapping import MappingError
from smarthome.gateway.ha.protocol import (
    HaSnapshot,
    HaStateChange,
    ProtocolError,
    Receipt,
    RequestError,
)
from smarthome.gateway.lifecycle import (
    ACCEPTS_COMMANDS,
    GatewayFailure,
    GatewayLifecycle,
    GatewayState,
)

logger = get_logger("gateway.ha")

HEARTBEAT_INTERVAL_S = 20.0
PONG_TIMEOUT_S = 10.0
RECONNECT_BASE_S = 1.0
RECONNECT_MAX_DELAY_S = 60.0
RECONNECT_WINDOW_S = 60.0
RECONNECT_MAX_PER_WINDOW = 6
STABLE_READY_S = 60.0
PROTOCOL_ERRORS_BEFORE_FATAL = 3
# Error results that Home Assistant returns before any service handler runs (S2-09): the
# command was not executed. Every other error result may follow a partial execution, so it is an
# unknown outcome, not a proven refusal. Confirmation on a real Home Assistant is Level B work.
SERVICE_REFUSAL_BEFORE_EXECUTION = frozenset({"invalid_format", "not_found"})

S = GatewayState

# States in which an open epoch can still fail (S2-09 F27): the epoch's failure moves them to
# BACKOFF or FAILED at once. Other states are already past or outside the connection stage.
_EPOCH_OWNED_STATES = frozenset(
    {S.CONNECTING, S.AUTHENTICATING, S.SUBSCRIBING, S.SNAPSHOTTING, S.READY, S.DEGRADED}
)


@dataclass(frozen=True)
class HaTimeouts:
    connect_s: float = 5.0
    auth_step_s: float = 5.0
    sync_s: float = 10.0  # subscription + snapshot of one epoch
    service_s: float = 2.5
    heartbeat_s: float = HEARTBEAT_INTERVAL_S
    pong_s: float = PONG_TIMEOUT_S

    @classmethod
    def from_settings(cls, settings: object) -> "HaTimeouts":
        return cls(
            connect_s=float(getattr(settings, "ha_connect_timeout_s", 5.0)),
            auth_step_s=float(getattr(settings, "ha_auth_timeout_s", 5.0)),
            sync_s=float(getattr(settings, "ha_sync_timeout_s", 10.0)),
            service_s=float(
                getattr(settings, "effective_ha_service_timeout_s", None)
                or getattr(settings, "ha_service_timeout_s", 2.5)
            ),
        )


@dataclass(frozen=True)
class HaLimits:
    max_message_bytes: int = protocol.MAX_MESSAGE_BYTES
    max_snapshot_entities: int = protocol.MAX_SNAPSHOT_ENTITIES
    report_queue_events: int = protocol.REPORT_QUEUE_EVENTS
    buffer_bytes: int = protocol.BUFFER_BYTES
    max_pending_requests: int = protocol.MAX_PENDING_REQUESTS


# ---- retry policy ---------------------------------------------------------------------------


class ReconnectPolicy:
    """Full-jitter backoff ``uniform(0, min(max, base·2^attempt))`` plus a rolling rate cap."""

    def __init__(
        self,
        *,
        max_delay_s: float = RECONNECT_MAX_DELAY_S,
        base_s: float = RECONNECT_BASE_S,
        max_per_window: int = RECONNECT_MAX_PER_WINDOW,
        window_s: float = RECONNECT_WINDOW_S,
        stable_s: float = STABLE_READY_S,
        rng: random.Random | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_delay_s = max_delay_s
        self.base_s = base_s
        self.max_per_window = max_per_window
        self.window_s = window_s
        self.stable_s = stable_s
        self._rng = rng or random.Random()
        self._mono = monotonic
        self.attempt = 0
        self._history: deque[float] = deque(maxlen=max_per_window)
        self._ready_since: float | None = None

    def record_attempt(self) -> None:
        self._history.append(self._mono())

    def ready(self) -> None:
        self._ready_since = self._mono()

    def connection_lost(self) -> None:
        """Reset the backoff only after a stable READY period."""
        if self._ready_since is not None and self._mono() - self._ready_since >= self.stable_s:
            self.attempt = 0
        self._ready_since = None

    def next_delay(self) -> float:
        ceiling = min(self.max_delay_s, self.base_s * (2**self.attempt))
        if ceiling < self.max_delay_s:
            self.attempt += 1  # saturates once the ceiling reached the cap
        delay = self._rng.uniform(0.0, ceiling)
        if len(self._history) >= self.max_per_window:
            # The oldest of the last N attempts must be outside the window before another one.
            earliest = self._history[0] + self.window_s - self._mono()
            delay = max(delay, earliest)
        return max(0.0, delay)


# ---- raw state handoff ----------------------------------------------------------------------


class HaStateSink(Protocol):
    async def apply_snapshot(self, snapshot: HaSnapshot) -> None: ...

    async def apply_change(self, change: HaStateChange) -> None: ...


class LedgerOutcome(StrEnum):
    APPLIED = "applied"  # a newer revision replaced the stored one (or a new entity)
    REMOVED = "removed"  # a tombstone removed the entity and raised its deletion watermark
    DUPLICATE = "duplicate"  # same revision again (or same tombstone): nothing changes
    OLDER = "older"  # older than the stored revision or the deletion watermark: ignored
    CONFLICT = "conflict"  # same last_updated, different content: marked, not chosen


@dataclass(frozen=True)
class LedgerResult:
    outcome: LedgerOutcome
    previous: protocol.HaEntityState | None = None
    current: protocol.HaEntityState | None = None


class HaStateLedger:
    """Latest raw revision per entity of the current epoch, untrusted.

    Ordering per entity (LLD P0-09 §3.1, F17):

    * a revision older than the stored ``last_updated`` is ignored (``OLDER``);
    * the same ``last_updated`` with the same content is a duplicate; with different content it
      is a conflict: the entity is marked (``conflicts``) instead of choosing one revision, and
      the mapping reports its capabilities as unverified until a newer revision arrives or the
      next epoch's snapshot replaces everything;
    * ``new_state: null`` is a tombstone. It raises the entity's *deletion watermark*
      (``removed``) monotonically: an older tombstone never lowers it, and a state whose
      ``last_updated`` is not newer than the watermark never resurrects the entity;
    * entities, tombstones and conflicts are each bounded. A watermark is never evicted to make
      room (that would let stale state resurrect a removed entity): exceeding a bound ends the
      epoch (``BUFFER_OVERFLOW``) and the next epoch resynchronizes from a fresh snapshot;
    * a change of another epoch never writes.
    """

    def __init__(
        self,
        max_entities: int = protocol.MAX_SNAPSHOT_ENTITIES,
        max_tombstones: int | None = None,
    ) -> None:
        self.max_entities = max_entities
        self.max_tombstones = max_entities if max_tombstones is None else max_tombstones
        self.epoch = 0
        self.entities: dict[str, protocol.HaEntityState] = {}
        self.removed: dict[str, datetime] = {}
        self.conflicts: dict[str, datetime] = {}
        self.ignored_older = 0
        self.changes_applied = 0
        self.temperature_unit: str | None = None
        self.ha_version: str | None = None

    async def apply_snapshot(self, snapshot: HaSnapshot) -> None:
        self._reset(snapshot)
        for change in snapshot.buffered:
            self._apply(change)

    def _reset(self, snapshot: HaSnapshot) -> None:
        if len(snapshot.entities) > self.max_entities:
            raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)
        self.epoch = snapshot.epoch
        self.entities = dict(snapshot.entities)
        self.removed = {}
        self.conflicts = {}
        self.temperature_unit = snapshot.temperature_unit
        self.ha_version = snapshot.ha_version

    async def apply_change(self, change: HaStateChange) -> None:
        if change.epoch != self.epoch:
            return  # an old epoch never overwrites the current one
        self._apply(change)

    def _apply(self, change: HaStateChange) -> LedgerResult:
        entity_id = change.entity_id
        current = self.entities.get(entity_id)
        watermark = self.removed.get(entity_id)
        new = change.new_state
        if new is None:
            if watermark is not None and change.time_fired <= watermark:
                if change.time_fired < watermark:
                    self.ignored_older += 1
                    return LedgerResult(LedgerOutcome.OLDER, current, current)
                return LedgerResult(LedgerOutcome.DUPLICATE, current, current)
            if current is not None and change.time_fired < current.last_updated:
                self.ignored_older += 1
                return LedgerResult(LedgerOutcome.OLDER, current, current)
            if watermark is None and len(self.removed) >= self.max_tombstones:
                raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)  # never evict a watermark
            self.entities.pop(entity_id, None)
            self.conflicts.pop(entity_id, None)
            self.removed[entity_id] = change.time_fired
            self.changes_applied += 1
            return LedgerResult(LedgerOutcome.REMOVED, current, None)
        if watermark is not None and new.last_updated <= watermark:
            self.ignored_older += 1  # never resurrect a removed entity with an older state
            return LedgerResult(LedgerOutcome.OLDER, current, current)
        if current is not None:
            if new.last_updated < current.last_updated:
                self.ignored_older += 1
                return LedgerResult(LedgerOutcome.OLDER, current, current)
            if new.last_updated == current.last_updated:
                if _same_revision(new, current):
                    return LedgerResult(LedgerOutcome.DUPLICATE, current, current)
                self.conflicts[entity_id] = new.last_updated  # bounded: subset of entities
                return LedgerResult(LedgerOutcome.CONFLICT, current, current)
        elif len(self.entities) >= self.max_entities:
            raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)
        self.removed.pop(entity_id, None)  # the newer state itself now guards against older
        self.conflicts.pop(entity_id, None)
        self.entities[entity_id] = new
        self.changes_applied += 1
        return LedgerResult(LedgerOutcome.APPLIED, current, new)


def _same_revision(a: protocol.HaEntityState, b: protocol.HaEntityState) -> bool:
    return (a.state, dict(a.attributes), a.context_id) == (
        b.state,
        dict(b.attributes),
        b.context_id,
    )


# ---- gateway --------------------------------------------------------------------------------


class _ByteBudget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0

    def take(self, size: int) -> None:
        if self.used + size > self.limit:
            raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)
        self.used += size

    def give(self, size: int) -> None:
        self.used = max(0, self.used - size)


Connector = Callable[[], Awaitable[Any]]


class HomeAssistantGateway:
    name = "home_assistant"
    # Dispatch is possible, but every command is admitted per capability (admission_block):
    # readiness, a gateway-level flag or a descriptor alone never authorizes one (S2-08).
    commands_enabled = True
    # A command is verified only by a state carrying its own HA context id (S2-08 F24).
    requires_correlation = True

    def __init__(
        self,
        conn: GatewayConnection,
        devices: Sequence[Device],
        *,
        policy: EndpointPolicy,
        endpoint: ValidatedEndpoint,
        token: SecretStr,
        tls: ssl.SSLContext | None,
        timeouts: HaTimeouts | None = None,
        limits: HaLimits | None = None,
        sink: HaStateSink | None = None,
        resolver: Resolver | None = None,
        reconnect: ReconnectPolicy | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Clock = utc_now,
        connector: Callable[[], Awaitable[Any]] | None = None,
    ) -> None:
        self.gateway_id = conn.id
        self.home_id = conn.home_id
        self.devices: Mapping[str, Device] = {d.id: d for d in devices}
        self.lifecycle = GatewayLifecycle(conn.id)
        self._policy = policy
        self._endpoint = endpoint
        self._token = token
        self._tls = tls
        self.timeouts = timeouts or HaTimeouts()
        self.limits = limits or HaLimits()
        self.sink: HaStateSink = (
            sink if sink is not None else HaStateLedger(self.limits.max_snapshot_entities)
        )
        bind = getattr(self.sink, "bind", None)
        if callable(bind):
            bind(self._emit)  # the mapping sink reports through this gateway's listeners
        self._resolver = resolver
        self.reconnect = reconnect or ReconnectPolicy()
        self._sleep = sleep
        self._clock = clock
        self._connector = connector
        self._listeners: list[ReportListener] = []
        self._run_task: asyncio.Task[None] | None = None
        self._stop_task: asyncio.Task[None] | None = None
        self._stopping = False
        # Current epoch state (owned by _run; replaced on every connection).
        self.epoch = 0
        self._session: HaSession | None = None
        self._syncing = False
        self._sync_buffer: list[HaStateChange] = []
        self._queue: deque[HaStateChange] = deque()
        self._queue_ready = asyncio.Event()
        self._worker: asyncio.Task[None] | None = None
        self._budget = _ByteBudget(self.limits.buffer_bytes)
        self._protocol_errors = 0
        self.ha_version: str | None = None
        self.epochs_started = 0
        self.stale_reports_dropped = 0

    # ---- DeviceGateway ---------------------------------------------------------------------

    def subscribe(self, listener: ReportListener) -> None:
        # Registered before start (scoped by the supervisor); the mapping sink reports through
        # ``_emit``. A plain ledger sink emits nothing.
        self._listeners.append(listener)

    async def _emit(self, report: StateReport) -> None:
        if self._stopping:
            return  # no late report after stop
        session = self._session
        if session is not None and session.failure is not None:
            return  # F23: a failed epoch cannot report, even if its queue is still draining
        for listener in list(self._listeners):
            await listener(report)

    def _command_gate(self) -> bool:
        """True only for the synchronized, current, healthy epoch (F23/F24)."""
        session = self._session
        return (
            not self._stopping
            and session is not None
            and session.failure is None
            and not self._syncing
            and self.lifecycle.state in ACCEPTS_COMMANDS
        )

    def _transmission_allowed(
        self, session: HaSession, device: Device, kind: CapabilityKind
    ) -> bool:
        """Re-check at the transmission point (S2-09 F25): the same epoch is still current and
        healthy, the gateway is not shutting down, the capability is still admitted, and the
        pending command still holds its reservation (installed by ControlService)."""
        return (
            self._session is session
            and session.failure is None
            and not self._stopping
            and self.admission_block(device, kind) is None
            and may_transmit()
        )

    def admission_block(self, device: Device, kind: CapabilityKind) -> str | None:
        """Why this capability may not be commanded now, or None (S2-08 F24). Synchronous.

        Gateway-level gates (epoch, synchronization) come first; the capability-level
        qualification (identity, mapping, trust, descriptor, profile) is delegated to the
        mapping sink, which owns the current mappings.
        """
        if not self._command_gate():
            return "GATEWAY_NOT_SYNCHRONIZED"
        check = getattr(self.sink, "admission_block", None)
        if check is None:
            return "NOT_MAPPED"
        return check(device, kind)

    async def send(
        self, device: Device, kind: CapabilityKind, value: CommandValue, correlation_id: str
    ) -> str | None:
        """Dispatch one internal command to exactly one configured Home Assistant entity.

        Order (S2-08): admission and mapping validation (no transmission yet), then the single
        absolute service deadline, then the explicit dispatch boundary immediately before the
        ``call_service`` frame is written. Only allowlisted (domain, service) pairs are built
        from the configured descriptor; ``correlation_id`` is not used as an HA context.

        Returns the HA context id of the acknowledgement (never invented). A refusal before the
        boundary is a ``GatewayError``; once the frame may have left, a missing or broken reply is
        ``GatewayOutcomeUnknown`` and is never resent.
        """
        reason = self.admission_block(device, kind)
        if reason is not None:
            raise GatewayError(reason)
        descriptor = getattr(self.sink, "descriptor", None)
        cap = device.capability(kind)
        session = self._session
        if descriptor is None or cap is None or session is None:
            raise GatewayError("HA_NOT_READY")
        service_descriptor = descriptor(device.id, kind)
        if service_descriptor is None:
            raise GatewayError("HA_MAPPING_REJECTED")
        try:
            call = service_descriptor.call(cap, value)
        except MappingError as exc:
            raise GatewayError("HA_MAPPING_REJECTED") from exc
        if call.entity_id != device.external_ref:
            raise GatewayError("HA_MAPPING_REJECTED")  # one command, one configured entity
        deadline = time.monotonic() + self.timeouts.service_s  # F18: one absolute deadline
        if remaining(deadline) <= 0 or session.registry.outstanding >= session.registry.limit:
            raise GatewayError("HA_NOT_READY")  # refused before any frame: nothing was sent

        def boundary() -> None:
            # Runs inside the session's send lock, immediately before the frame is written
            # (S2-09 F25). Re-checks everything that may have changed while this coroutine waited.
            if not self._transmission_allowed(session, device, kind):
                raise TransmissionRefused("NOT_ELIGIBLE")
            mark_dispatched(session.ingress_seq)

        try:
            context = await session.call_service(
                call.domain,
                call.service,
                call.entity_id,
                dict(call.data),
                timeout=remaining(deadline),
                prepare=boundary,
            )
        except TransmissionRefused:
            raise GatewayError("HA_TRANSMISSION_REFUSED") from None  # nothing was written
        except RequestError as exc:
            if exc.code == "REQUEST_TIMEOUT":
                raise GatewayOutcomeUnknown("HA_ACK_TIMEOUT") from None
            if exc.code not in SERVICE_REFUSAL_BEFORE_EXECUTION:
                # An error result does not prove that nothing ran: the service may have partly
                # executed before it failed. Treat it like any ambiguous reply (no resend).
                raise GatewayOutcomeUnknown("HA_SERVICE_ERROR_UNCERTAIN") from None
            raise GatewayError("HA_SERVICE_REJECTED") from None
        except (EpochFailure, ProtocolError) as exc:
            raise GatewayOutcomeUnknown("HA_OUTCOME_UNKNOWN") from exc
        return context

    # ---- ManagedGateway --------------------------------------------------------------------

    async def start(self) -> None:
        if self.lifecycle.state is not S.INACTIVE:
            return
        self.lifecycle.transition(S.STARTING)
        self._run_task = asyncio.ensure_future(self._run())

    async def wait_ready(self, timeout: float) -> GatewayState:
        return await self.lifecycle.wait_settled(timeout)

    async def stop(self) -> None:
        if self._stop_task is None:
            self._stop_task = asyncio.ensure_future(self._stop())
        await asyncio.shield(self._stop_task)

    async def _stop(self) -> None:
        self._stopping = True
        state = self.lifecycle.state
        if state in (S.STOPPED, S.STOPPING):
            return
        if state is S.INACTIVE:
            self.lifecycle.transition(S.STOPPED)
            return
        self.lifecycle.transition(S.STOPPING)
        task = self._run_task
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._end_epoch()
        self.lifecycle.transition(S.STOPPED)

    @property
    def queued_reports(self) -> int:
        return len(self._queue)

    @property
    def buffered_bytes(self) -> int:
        return self._budget.used

    # ---- owner task ------------------------------------------------------------------------

    def _move(self, state: GatewayState, failure: GatewayFailure | None = None) -> None:
        if not self._stopping:
            self.lifecycle.transition(state, failure)

    def _enter(self, state: GatewayState, failure: GatewayFailure | None = None) -> None:
        """Idempotent transition: the synchronous epoch failure (``_epoch_failed``) may already
        have moved the lifecycle to the state the run loop wants (S2-09 F27)."""
        if self.lifecycle.state is not state:
            self._move(state, failure)

    def _epoch_failed(self, epoch: int, failure: EpochFailure) -> None:
        """Synchronous, called by the session the moment it fails (S2-09 F27). The lifecycle
        transition runs before any other coroutine: supervisors then invalidate this gateway's
        devices, trust, generations and pending candidates, and the command gate is already closed
        by the failed session. Only the current epoch may end the gateway's connection."""
        if self._stopping or epoch != self.epoch:
            return  # a late callback of an older epoch cannot touch the current one
        if self.lifecycle.state not in _EPOCH_OWNED_STATES:
            return
        target = (
            (S.AUTH_FAILED if failure.failure in FATAL_AUTH else S.FAILED)
            if failure.fatal
            else S.BACKOFF
        )
        self._move(target, failure.failure)

    async def _run(self) -> None:
        first = True
        while not self._stopping:
            if not first:
                delay = self.reconnect.next_delay()
                await self._sleep(delay)  # cancelled by stop(): interruptible
                if self._stopping:
                    return
            first = False
            self.reconnect.record_attempt()
            self._move(S.CONNECTING)
            failure: EpochFailure | None = None
            try:
                await self._epoch()
            except EpochFailure as exc:
                failure = exc
            except asyncio.CancelledError:
                await self._end_epoch()
                raise
            except Exception as exc:  # defect: treat as a protocol error, never continue
                logger.error(
                    "HA_EPOCH_DEFECT gateway=%s type=%s", self.gateway_id, type(exc).__name__
                )
                failure = EpochFailure(GatewayFailure.PROTOCOL_ERROR)
            # F23: the lifecycle transition comes BEFORE the epoch cleanup. The supervisor then
            # invalidates every device of this gateway synchronously; the cleanup awaits
            # (worker, socket close) cannot leave the old epoch's trust in place meanwhile.
            if self._stopping:
                await self._end_epoch()
                return
            assert failure is not None
            self.reconnect.connection_lost()
            if failure.failure is GatewayFailure.PROTOCOL_ERROR:
                self._protocol_errors += 1
                if self._protocol_errors >= PROTOCOL_ERRORS_BEFORE_FATAL:
                    failure = EpochFailure(GatewayFailure.PROTOCOL_INCOMPATIBLE, fatal=True)
            logger.warning(
                "HA_EPOCH_ENDED gateway=%s epoch=%d code=%s fatal=%s",
                self.gateway_id,
                self.epoch,
                failure.failure.value,
                failure.fatal,
            )
            if failure.fatal:
                target = S.AUTH_FAILED if failure.failure in FATAL_AUTH else S.FAILED
                self._enter(target, failure.failure)
                await self._end_epoch()
                return  # no automatic retry; operator action and restart
            self._enter(S.BACKOFF, failure.failure)
            await self._end_epoch()

    async def _epoch(self) -> None:
        self.epoch += 1
        self.epochs_started += 1
        epoch = self.epoch
        try:
            if self._connector is not None:
                ws = await asyncio.wait_for(self._connector(), self.timeouts.connect_s)
            else:
                ws = await open_connection(
                    self._policy,
                    self._endpoint,
                    self._tls,
                    ConnectOptions(self.timeouts.connect_s, self.limits.max_message_bytes),
                    resolver=self._resolver,
                )
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            raise classify_connect_error(exc) from None
        session = HaSession(
            ws,
            epoch,
            on_event=self._on_event,
            on_fail=lambda failure: self._epoch_failed(epoch, failure),
            max_pending=self.limits.max_pending_requests,
            clock=self._clock,
        )
        self._session = session
        if self._stopping:
            return  # late connection completion after stop: closed by _end_epoch
        self._move(S.AUTHENTICATING)
        self.ha_version = await session.authenticate(self._token, self.timeouts.auth_step_s)
        self._move(S.SUBSCRIBING)
        # F18: one absolute deadline for the whole synchronization (subscribe, snapshot, unit
        # lookup and handing the snapshot to the sink); each step uses what is left of it.
        sync_deadline = time.monotonic() + self.timeouts.sync_s
        self._syncing = True
        session.start_receiving()
        await self._until_failed(session, session.subscribe_state_changed(deadline=sync_deadline))
        self._move(S.SNAPSHOTTING)
        result, size, receipt = await self._until_failed(
            session, session.get_states(deadline=sync_deadline)
        )
        # F19: the receipt was stamped when the frame arrived, not now: an event received while
        # this coroutine was waiting to run has a higher sequence than the snapshot.
        receipt = receipt or Receipt(0, self._clock(), time.monotonic())
        try:
            snapshot = protocol.parse_snapshot(
                result,
                epoch=epoch,
                received_seq=receipt.seq,
                received_at=receipt.at,
                received_mono=receipt.mono,
                size=size,
                max_entities=self.limits.max_snapshot_entities,
            )
        except ProtocolError as exc:
            if exc.code == "SNAPSHOT_TOO_LARGE":
                raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW) from None
            raise EpochFailure(GatewayFailure.PROTOCOL_ERROR) from None
        self._budget.take(size)  # snapshot + buffered events share one budget
        try:
            unit = await self._until_failed(
                session, session.get_temperature_unit(deadline=sync_deadline)
            )
            # Atomic handoff on this loop: every event received since the subscription goes
            # with the snapshot (the ledger orders them by revision); from now on events go to
            # the live queue, which the worker only drains after the snapshot was applied.
            generation = self._registry_generation()
            kept = tuple(c for c in self._sync_buffer if c.registry_generation == generation)
            self.stale_reports_dropped += len(self._sync_buffer) - len(kept)
            buffered = kept
            self._sync_buffer = []
            self._syncing = False
            snapshot = HaSnapshot(
                snapshot.epoch,
                snapshot.entities,
                snapshot.received_seq,
                snapshot.received_at,
                snapshot.size,
                self.ha_version,
                buffered,
                snapshot.received_mono,
                unit,
            )
            left = remaining(sync_deadline)
            if left <= 0:
                raise EpochFailure(GatewayFailure.SYNC_TIMEOUT)
            try:
                await self._until_failed(
                    session, asyncio.wait_for(self.sink.apply_snapshot(snapshot), left)
                )
            except TimeoutError:
                raise EpochFailure(GatewayFailure.SYNC_TIMEOUT) from None
        finally:
            self._budget.give(size + sum(c.size for c in self._drained(snapshot)))
        if self._stopping or session.failure is not None:
            raise session.failure or EpochFailure(GatewayFailure.CONNECTION_LOST)
        self._worker = asyncio.ensure_future(self._process_reports(epoch))
        self._protocol_errors = 0
        self._move(S.DEGRADED if self._sink_degraded() else S.READY)
        self.reconnect.ready()
        logger.info(
            "HA_SYNCHRONIZED gateway=%s epoch=%d entities=%d buffered=%d ha_version=%s",
            self.gateway_id,
            epoch,
            len(snapshot.entities),
            len(buffered),
            self.ha_version or "-",
        )
        await self._heartbeat(session)

    @staticmethod
    def _drained(snapshot: HaSnapshot | Any) -> tuple[HaStateChange, ...]:
        return snapshot.buffered if isinstance(snapshot, HaSnapshot) else ()

    def _sink_degraded(self) -> bool:
        """DEGRADED: transport synchronized, some configured entities/capabilities unusable."""
        return bool(getattr(self.sink, "degraded", False))

    def _update_health(self) -> None:
        state = self.lifecycle.state
        if state not in (S.READY, S.DEGRADED) or self._stopping:
            return
        target = S.DEGRADED if self._sink_degraded() else S.READY
        if target is not state:
            self.lifecycle.transition(target)

    async def _until_failed(self, session: HaSession, work: Awaitable[Any]) -> Any:
        """Await ``work`` but end as soon as the epoch fails (overflow, lost socket)."""
        task = asyncio.ensure_future(work)
        failed = asyncio.ensure_future(session.failed.wait())
        try:
            done, _ = await asyncio.wait({task, failed}, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            task.cancel()
            failed.cancel()
            await asyncio.gather(task, failed, return_exceptions=True)
            raise
        failed.cancel()
        if task in done:
            return task.result()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        raise session.failure or EpochFailure(GatewayFailure.CONNECTION_LOST)

    async def _heartbeat(self, session: HaSession) -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(session.failed.wait(), self.timeouts.heartbeat_s)
            if session.failure is not None:
                raise session.failure
            await self._until_failed(session, session.ping(self.timeouts.pong_s))

    async def _end_epoch(self) -> None:
        """Close the current epoch completely; idempotent. Old futures fail, queued reports of
        the epoch are dropped (never processed late), the byte budget is released."""
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        session, self._session = self._session, None
        if session is not None:
            await session.close()
        self._syncing = False
        self.stale_reports_dropped += len(self._queue) + len(self._sync_buffer)
        self._queue.clear()
        self._sync_buffer = []
        self._budget = _ByteBudget(self.limits.buffer_bytes)

    # ---- events (called synchronously by the receive loop) ---------------------------------

    def _registry_generation(self) -> int:
        return int(getattr(self.sink, "registry_generation", 0))

    def _on_event(self, message: dict[str, Any], size: int, receipt: Receipt) -> None:
        session = self._session
        if session is None or self._stopping:
            return
        change = protocol.parse_state_changed(
            message,
            epoch=session.epoch,
            received_seq=receipt.seq,
            received_at=receipt.at,
            received_mono=receipt.mono,
            size=size,
        )
        change = replace(change, registry_generation=self._registry_generation())
        if self._syncing:
            if len(self._sync_buffer) >= self.limits.report_queue_events:
                raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)
            self._budget.take(size)
            self._sync_buffer.append(change)
            return
        if len(self._queue) >= self.limits.report_queue_events:
            raise EpochFailure(GatewayFailure.BUFFER_OVERFLOW)
        self._budget.take(size)
        self._queue.append(change)
        self._queue_ready.set()

    async def _process_reports(self, epoch: int) -> None:
        while True:
            while not self._queue:
                self._queue_ready.clear()
                await self._queue_ready.wait()
            change = self._queue.popleft()
            try:
                # S2-09 F27: a report queued before the epoch failed must not reach the sink
                # afterwards: the failed epoch's trust was already withdrawn.
                session = self._session
                if (
                    change.epoch != epoch
                    or change.registry_generation != self._registry_generation()
                    or self._stopping
                    or session is None
                    or session.failure is not None
                ):
                    self.stale_reports_dropped += 1
                    continue
                await self.sink.apply_change(change)
                self._update_health()
            except EpochFailure as exc:
                if self._session is not None:
                    self._session.fail(exc)
                return
            except Exception as exc:
                logger.error(
                    "HA_REPORT_SINK_FAILED gateway=%s type=%s", self.gateway_id, type(exc).__name__
                )
                if self._session is not None:
                    self._session.fail(EpochFailure(GatewayFailure.PROTOCOL_ERROR))
                return
            finally:
                self._budget.give(change.size)
