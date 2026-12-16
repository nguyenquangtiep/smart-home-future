"""Execution engine: the single path from a command request to a verified device state.

Lifecycle (``CommandStatus``)::

    REQUESTED -> policy deny                     -> REJECTED
    REQUESTED -> policy needs confirmation       -> AWAITING_CONFIRMATION
        AWAITING_CONFIRMATION -> owner rejects   -> CANCELLED
        AWAITING_CONFIRMATION -> TTL passes      -> EXPIRED
        AWAITING_CONFIRMATION -> owner approves  -> REQUESTED (atomic claim) -> policy re-run
    REQUESTED -> policy allow                    -> DISPATCHING (persisted before the gateway call)
    DISPATCHING -> device busy                   -> REJECTED
    DISPATCHING -> gateway error / timeout       -> FAILED
    DISPATCHING -> gateway accepted              -> DISPATCHED
    DISPATCHED  -> report passes verification    -> SUCCEEDED
    DISPATCHED  -> no verifying report in time   -> TIMED_OUT
    REQUESTED | DISPATCHING | DISPATCHED -> backend restart -> INTERRUPTED (never resent)

Verification policy (a report verifies a pending command only if all hold):

1. the state store accepted the value (it is not older than what is already known);
2. the value matches the commanded value;
3. if the report carries a correlation id, it must be one of this command's ids
   (``Verification.CORRELATED``); a foreign correlation id never verifies;
4. without correlation, the report must not be observed before the dispatch started
   (minus a small clock-skew allowance) (``Verification.STATE_MATCH``). The timestamp is a
   staleness filter only, not proof of causation, hence the weaker label. Gateways that
   declare ``requires_correlation`` (Home Assistant, S2-08) never verify by rule 4: the
   correlation must match.

S2-08 additions (Home Assistant dispatch):

* admission before reservation, after the durable write, and again at the transmission
  boundary (``_admission``; the gateway adds ``admission_block``);
* the verification window opens at the explicit boundary ``mark_dispatched(ingress_seq)``,
  which captures the dispatch baseline (epoch, ingress sequence, capability generation and
  approved profile revision); a report counts only when its ingress stamp is newer than that
  baseline and inside the absolute deadline;
* a send that outlives the caller is shielded and settled in the background (``_settle_late``);
  its late acknowledgement is adopted or, for a definite refusal, finished as FAILED; nothing is
  ever resent.

TIMED_OUT and INTERRUPTED mean "unverified", not "failed": the device may or may not have changed.
A gateway that does not acknowledge in time is treated the same way (the command may have been
delivered): the engine keeps waiting for evidence instead of declaring FAILED. FAILED is only
used when the gateway explicitly refused the command.

Persistence rule: writes that precede a side effect (key reservation, the DISPATCHING row,
the approval claim) must succeed or nothing is sent. Writes after the gateway accepted a
command are best effort: a storage error is logged and never blocks verification, timeouts
or later commands. A row left at DISPATCHING becomes INTERRUPTED at the next start.

Confirmation versus expiry (F4): both decide an AWAITING_CONFIRMATION command, so each one
first takes a per-command runtime guard (``_deciding``) and then writes conditionally: the
approval claim only from AWAITING_CONFIRMATION before ``confirmation_expires_at``, the expiry
only from AWAITING_CONFIRMATION (``save(..., expected=...)``). Whoever holds the guard decides;
the other path backs off. A cancelled caller never abandons a durable write that may still
commit: the outcome is settled when the write finishes, and a claimed approval whose caller
was cancelled is finished as CANCELLED without dispatch.

Approver after the claim (F11): the approver is checked before the claim (to refuse early) and
again after the durable claim, because the owner may be demoted or removed while the claim is
pending. A claimed approval whose approver is no longer allowed to confirm is finished as
REJECTED (``APPROVER_NOT_AUTHORIZED``) without dispatch, and is not audited as approved. The
requester is then re-checked against the policy as before. If the post-claim lookups fail the
command is finished as REJECTED (``AUTHORIZATION_UNAVAILABLE``); if they are cancelled it is
finished as CANCELLED (``CONFIRMATION_INTERRUPTED``). A rejection is not re-checked: it has no
device side effect.

Storage health (F6): STORAGE_DEGRADED stays active while any outcome of the home is still
unsaved. A later successful write for another command does not resolve it; only reconciling
every unsaved outcome does (``reconcile_unsaved``, which rewrites the runtime outcome and
never resends a device command). After the bounded tracking overflowed the alert stays until
restart, because which outcomes are missing is no longer known.

Gateway lifecycle (S2-05): with ``gateway_available`` (the supervisor) a command is dispatched
only to a READY/DEGRADED gateway; otherwise it is REJECTED with ``GATEWAY_UNAVAILABLE`` before
the in-flight row is written, so nothing is sent. ``gateway_status_changed`` marks the devices
of an unavailable gateway OFFLINE (backend time) and keeps one GATEWAY_OFFLINE alert per
gateway. Shutdown: ``close_admission`` refuses new commands (``SERVICE_STOPPING``);
``shutdown`` then ignores further reports and cancels and joins the verification and
settlement tasks; a command still in flight stays DISPATCHING/DISPATCHED in the store and the
next start marks it INTERRUPTED. Nothing is resent and no command is sent during shutdown.
"""

import asyncio
import contextlib
import functools
import json
import math
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from smarthome.control import policy
from smarthome.control.audit import AuditEvent, AuditEventIn
from smarthome.control.commands import (
    IN_FLIGHT,
    TERMINAL,
    CommandRecord,
    CommandStatus,
    Verification,
    request_fingerprint,
)
from smarthome.control.events import CapturedEvent, EventSink, NullEventSink
from smarthome.control.history import CommandHistoryPage, CommandHistoryQuery
from smarthome.control.membership import MembershipSource, StaticMembershipSource
from smarthome.control.policy import Actor, CommandRequest, Outcome, Reason, binding_of
from smarthome.core.logging import get_logger
from smarthome.core.retired_homes import RETIRED_HOME_ID
from smarthome.domain.capabilities import Capability, CapabilityKind, CommandValue
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.models import Device, Home, Member
from smarthome.domain.state import (
    Clock,
    Connectivity,
    DeviceView,
    DisplayStatus,
    PendingCommand,
    Source,
    StateStore,
    utc_now,
)
from smarthome.gateway.base import DeviceGateway, GatewayError, GatewayOutcomeUnknown, StateReport
from smarthome.gateway.dispatch import dispatch_boundary, transmission_gate
from smarthome.persistence.base import CommandStore, StaleRecordError, StoreConflictError
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.realtime.alerts import make_alert
from smarthome.realtime.contracts import (
    AlertData,
    AlertSummary,
    CommandData,
    CommandSummary,
    DeviceData,
)
from smarthome.realtime.contracts import DeviceView as PublicDeviceView

__all__ = [
    "TERMINAL",
    "CommandRecord",
    "CommandStatus",
    "ConfirmationError",
    "ControlService",
    "IdempotencyConflictError",
    "NotFoundError",
    "StoreUnavailableError",
    "SubmitResult",
]

logger = get_logger("control.execution")

# Commands whose newest runtime state could not be persisted are remembered (bounded) so a
# durable read taken later can never revive their older stored status.
UNSAVED_LIMIT = 1024


class NotFoundError(Exception):
    pass


class ConfirmationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class CommandPreconditionError(Exception):
    """A caller's precondition failed inside the submit critical section: nothing was created."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class StoreUnavailableError(Exception):
    """The durable store could not record the command before dispatch: nothing was sent."""

    code = "STORE_UNAVAILABLE"


class ServiceStoppingError(StoreUnavailableError):
    """The service is shutting down and accepts no new command or approval: nothing was sent."""

    code = "SERVICE_STOPPING"


class IdempotencyConflictError(Exception):
    """The idempotency key was already used for a different request."""

    code = "IDEMPOTENCY_KEY_REUSED"


class SubmitResult(BaseModel):
    record: CommandRecord
    replayed: bool = False  # True when an earlier command was returned for the same key
    # True when a live awaiting request of the same action was returned instead of a new one (M-02).
    reused: bool = False


@dataclass(frozen=True)
class Candidate:
    report: StateReport
    receipt: float  # ingress monotonic time (F22), or the processing time for simulator reports
    revision: int
    epoch: int
    generation: int
    capability_generation: int = 0


# Generic public quality reasons a gateway may attach to a capability (realtime contract).
QUALITY_REASONS = frozenset(
    {"UNTRUSTED_REPORT", "ASSUMED_REPORT", "INVALID_REPORT", "UNSUPPORTED_MAPPING"}
)


class ControlService:
    """Owns command lifecycle, pending state and verification for one or more homes."""

    def __init__(
        self,
        homes: Iterable[Home],
        members: Iterable[Member],
        devices: Iterable[Device],
        gateways: Mapping[str, DeviceGateway],
        state: StateStore | None = None,
        store: CommandStore | None = None,
        verify_timeout_s: float = 5.0,
        dispatch_timeout_s: float = 3.0,
        confirmation_ttl_s: float = 120.0,
        idempotency_ttl_s: float = 86_400.0,
        clock_skew_s: float = 1.0,
        clock: Clock = utc_now,
        reconcile_retry_base_s: float = 1.0,
        membership: MembershipSource | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        event_sink: EventSink | None = None,
        reliability_profiles: Mapping[tuple[str, CapabilityKind], str] | None = None,
        gateway_available: Callable[[str], bool] | None = None,
    ) -> None:
        self.homes = {h.id: h for h in homes}
        # ``members`` seeds the static source; pass ``membership`` to use a live one instead.
        self.membership: MembershipSource = membership or StaticMembershipSource(members)
        self.devices = {d.id: d for d in devices}
        self.gateways = dict(gateways)
        self.state = state or StateStore()
        self.store: CommandStore = store or MemoryCommandStore()
        self.verify_timeout_s = verify_timeout_s
        self.dispatch_timeout_s = dispatch_timeout_s
        self.confirmation_ttl = timedelta(seconds=confirmation_ttl_s)
        self.idempotency_ttl = timedelta(seconds=idempotency_ttl_s)
        self.clock_skew = timedelta(seconds=clock_skew_s)
        self._clock = clock
        # Last creation time issued for a command; see _command_time.
        self._last_command_time: datetime | None = None
        self._mono = monotonic
        self.events = event_sink or NullEventSink()
        self.event_capture_generation: dict[str, int] = {}
        self._command_revisions: dict[str, int] = {}
        # Command id -> the runtime record whose newest state could not be persisted.
        self._unsaved: dict[str, CommandRecord] = {}
        # Awaiting commands a confirmation claim or an expiry is deciding right now (F4).
        self._deciding: set[str] = set()
        self._unsaved_overflow: set[str] = set()
        self._storage_degraded: dict[str, datetime] = {}  # home id -> degraded since
        self.reliability_profiles = dict(reliability_profiles or {})
        self._revision = 0
        self._epochs: dict[str, int] = {}
        self._generations: dict[str, int] = {}
        # Capability-scoped invalidation generation (F21): bumped whenever the trust of one
        # capability is lost, so a pending command never reuses evidence across that boundary.
        self._cap_generations: dict[tuple[str, CapabilityKind], int] = {}
        self._candidates: dict[tuple[str, CapabilityKind], Candidate] = {}
        self._watermarks: dict[tuple[str, CapabilityKind], datetime] = {}
        self._invalidated_at: dict[str, datetime] = {}
        self._profiles: dict[tuple[str, CapabilityKind], str | None] = {}
        # Records being worked on in this process. Same objects the caller got back.
        self._active: dict[str, CommandRecord] = {}
        self._pending: dict[tuple[str, CapabilityKind], PendingCommand] = {}
        self._verified: dict[str, asyncio.Event] = {}
        # Commands whose caller was cancelled before the transmission boundary (S2-09 F25).
        self._abandoned: set[str] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._submit_lock = asyncio.Lock()
        self._interrupted: list[CommandRecord] = []
        # S2-09 D: one final reconciliation decision per interrupted command, kept across retries.
        self._reconcile_decisions: dict[str, tuple[str, str]] = {}
        self._reconcile_lock = asyncio.Lock()
        self.reconcile_retry_base_s = reconcile_retry_base_s
        # S2-05: None = every configured gateway may dispatch (direct use in unit tests).
        self._gateway_available = gateway_available
        self._accepting = True
        self._closed = False
        self._gateway_offline: dict[str, tuple[str, datetime]] = {}  # gateway -> (home, since)
        self._gateway_unavailable: set[str] = set()
        for gateway_id, gw in self.gateways.items():

            async def listener(report: StateReport, scope: str = gateway_id) -> None:
                await self.on_report(report, gateway_id=scope)

            gw.subscribe(listener)

    # ---- queries -------------------------------------------------------------------------

    async def member(self, home_id: str, user_id: str) -> Member | None:
        """The user's current membership (looked up every call, never cached). A retired home has
        no active membership, whatever a stored row says."""
        if home_id == RETIRED_HOME_ID:
            return None
        return await self.membership.get(home_id, user_id)

    def home(self, home_id: str) -> Home:
        try:
            return self.homes[home_id]
        except KeyError:
            raise NotFoundError(f"home {home_id}") from None

    def home_devices(self, home_id: str) -> list[Device]:
        return [d for d in self.devices.values() if d.home_id == home_id]

    def home_is_simulator_only(self, home_id: str) -> bool:
        """True only when the home is flagged simulated AND it has devices AND every device is
        served by a running simulator adapter. The flag alone is not trusted: a home that merely
        carries the demo identifier, or a device behind a real gateway, does not qualify."""
        home = self.homes.get(home_id)
        devices = self.home_devices(home_id)
        if home is None or not home.simulated or not devices:
            return False
        return all(self._is_simulated(gateway_id) for gateway_id in {d.gateway for d in devices})

    def device_in_home(self, home_id: str, device_id: str) -> Device:
        device = self.devices.get(device_id)
        # Same error for "missing" and "other home" so IDs of other homes are not revealed.
        if device is None or device.home_id != home_id:
            raise NotFoundError(f"device {device_id}")
        return device

    def view(self, device: Device) -> DeviceView:
        pending = {kind: p for (dev_id, kind), p in self._pending.items() if dev_id == device.id}
        return self.state.view(device, self._clock(), pending)

    def now(self) -> datetime:
        """The clock StateStore freshness is computed with."""
        return self._clock()

    def _command_time(self) -> datetime:
        """Creation time of a new command, strictly later than the previous one in this process.

        History is ordered by (created_at, id). The id is random, so two commands created in the
        same clock tick would come back in random order. Issuing strictly increasing times keeps
        the submission order. Across processes the clock still decides, as before.
        """
        issued = self._clock()
        last = self._last_command_time
        if last is not None and issued <= last:
            issued = last + timedelta(microseconds=1)
        self._last_command_time = issued
        return issued

    def public_device_view(self, device: Device) -> PublicDeviceView:
        """Immutable public view; raises ValueError/TypeError if it cannot be represented."""
        return PublicDeviceView.model_validate_json(_public_json(self.view(device).model_dump()))

    def public_command(self, record: CommandRecord) -> CommandSummary:
        fields = set(CommandSummary.model_fields)
        data = record.model_dump(include=fields)
        data["reasons"] = [r.code for r in record.reasons]
        return CommandSummary.model_validate_json(_public_json(data))

    def active_command_summaries(self, home_id: str) -> list[CommandSummary]:
        """Runtime-owned non-terminal commands of one home, oldest first."""
        records = [
            r for r in self._active.values() if r.home_id == home_id and r.status not in TERMINAL
        ]
        records.sort(key=lambda r: (r.created_at, r.id))
        return [self.public_command(r) for r in records]

    def command_revision(self, home_id: str) -> int:
        """Increases on every command mutation of the home (captured or not)."""
        return self._command_revisions.get(home_id, 0)

    def durable_state_uncertain(self, home_id: str) -> bool:
        """True when too many unsaved outcomes were seen to trust a durable read."""
        return home_id in self._unsaved_overflow

    def active_command_count(self, home_id: str) -> int:
        """Cheap count of runtime non-terminal commands (projection capacity check, F5)."""
        return sum(1 for r in self._active.values() if r.home_id == home_id)

    def unsaved_count(self, home_id: str | None = None) -> int:
        """Outcomes whose newest runtime state is not yet persisted (F6)."""
        if home_id is None:
            return len(self._unsaved)
        return sum(1 for r in self._unsaved.values() if r.home_id == home_id)

    async def reconcile_unsaved(self, limit: int = 16) -> int:
        """Retry persisting remembered runtime outcomes, oldest first. Returns how many were
        reconciled. Writes the outcome already produced; never resends a device command.
        Stops at the first failure so a broken database is not hammered."""
        reconciled = 0
        for command_id, record in list(self._unsaved.items())[:limit]:
            try:
                await self.store.save(record)
            except StaleRecordError:
                # The durable row is terminal with another status: it is authoritative.
                logger.error("COMMAND_RECONCILE_REFUSED_STALE command=%s", command_id)
            except Exception:
                return reconciled
            else:
                reconciled += 1
            if self._unsaved.get(command_id) is record:
                del self._unsaved[command_id]
            self._refresh_storage_health(record.home_id)
        return reconciled

    def adopt_awaiting(self, home_id: str, records: Iterable[CommandRecord]) -> int:
        """Take runtime ownership of preloaded commands awaiting confirmation.

        Synchronous. Only AWAITING_CONFIRMATION rows of this home's devices are adopted; a row
        the runtime already holds or whose newer runtime state failed to persist is skipped, so
        a stale durable record never overwrites a runtime outcome.
        """
        adopted = 0
        for record in records:
            device = self.devices.get(record.device_id)
            if (
                record.home_id != home_id
                or record.status is not CommandStatus.AWAITING_CONFIRMATION
                or device is None
                or device.home_id != home_id
                or record.id in self._active
                or record.id in self._unsaved
            ):
                continue
            self._active[record.id] = record
            adopted += 1
        return adopted

    async def expire_due_confirmations(self, limit: int = 64) -> int:
        """Expire due approvals through the normal transition (scheduler entry point)."""
        now = self._clock()
        due = sorted(
            (
                r
                for r in self._active.values()
                if r.status is CommandStatus.AWAITING_CONFIRMATION
                and r.confirmation_expires_at is not None
                and now >= r.confirmation_expires_at
            ),
            key=lambda r: (r.confirmation_expires_at, r.id),
        )[:limit]
        for record in due:
            await self._expire_if_due(record)
        return len(due)

    async def get_command(self, home_id: str, command_id: str) -> CommandRecord:
        record = self._active.get(command_id) or await self.store.get(command_id)
        if record is None or record.home_id != home_id:
            raise NotFoundError(f"command {command_id}")
        await self._expire_if_due(record)
        return record

    async def command_history(
        self, home_id: str, query: CommandHistoryQuery, timezone: str
    ) -> CommandHistoryPage:
        """One filtered page of the persisted history. Every row is already written when its
        transition is acknowledged (store.save is awaited), so the store is the single source."""
        items, total = await self.store.query_for_home(home_id, query)
        total_pages = max(1, -(-total // query.page_size))
        return CommandHistoryPage(
            items=items,
            total=total,
            page=query.page,
            page_size=query.page_size,
            total_pages=total_pages,
            timezone=timezone,
        )

    async def list_commands(self, home_id: str, limit: int) -> list[CommandRecord]:
        """Persisted history of one home. Records still in memory are newer than the stored copy,
        so they replace it; the result is newest first."""
        merged = {r.id: r for r in await self.store.list_for_home(home_id, limit)}
        for record in self._active.values():
            if record.home_id == home_id:
                merged[record.id] = record
        ordered = sorted(merged.values(), key=lambda r: (r.created_at, r.id), reverse=True)
        return ordered[:limit]

    async def pending_confirmations(self, home_id: str) -> list[CommandRecord]:
        """Commands of one home that an owner can still decide, oldest first (V5.0.3).

        Due requests are expired through the normal transition first, so an expired command is
        never offered; one being decided right now is left out too. Every command awaiting
        confirmation is held in runtime state (``submit_command`` or ``adopt_awaiting`` at start),
        so the runtime map is the complete list."""
        candidates = [
            record
            for record in self._active.values()
            if record.home_id == home_id and record.status is CommandStatus.AWAITING_CONFIRMATION
        ]
        for record in candidates:
            await self._expire_if_due(record)
        actionable = [
            record
            for record in candidates
            if record.status is CommandStatus.AWAITING_CONFIRMATION
            and record.id not in self._deciding
        ]
        return sorted(actionable, key=lambda r: (r.created_at, r.id))

    async def list_audit(self, home_id: str, limit: int = 100) -> list[AuditEvent]:
        return await self.store.list_audit(home_id, limit)

    # ---- commands ------------------------------------------------------------------------

    async def submit(
        self, actor: Actor, request: CommandRequest, idempotency_key: str | None = None
    ) -> CommandRecord:
        return (await self.submit_command(actor, request, idempotency_key)).record

    async def submit_command(
        self,
        actor: Actor,
        request: CommandRequest,
        idempotency_key: str | None = None,
        precondition: Callable[[], str | None] | None = None,
        reuse_pending: bool = True,
    ) -> SubmitResult:
        """Create a command, or answer with an existing one (see ``SubmitResult``).

        ``reuse_pending`` (M-02): a request that needs confirmation is answered with the live
        awaiting request of the same actor, home, visitor, device, capability, value and origin,
        instead of a second approval card. Plan and scene steps pass False: each step is a
        separately scheduled action with its own record.
        """
        self._check_accepting()
        device = self.device_in_home(actor.home_id, request.device_id)
        fingerprint = request_fingerprint(actor, request) if idempotency_key else None
        # Reserve the key and create the record as one step: concurrent retries see either
        # nothing or the finished reservation, never a half-created command.
        async with self._submit_lock:
            if precondition is not None:
                # Checked in the same critical section that creates the command, so a check
                # against the live reading cannot be separated from the creation by another submit.
                # This does not cover the gap between creation and the gateway's acceptance.
                failed = precondition()
                if failed is not None:
                    raise CommandPreconditionError(failed)
            # Pure and synchronous: deciding before the record exists lets a duplicate request
            # be answered without writing a second command.
            decision = policy.evaluate(actor, device, request, self.view(device))
            if reuse_pending and decision.outcome is Outcome.REQUIRE_CONFIRMATION:
                twin = await self._pending_twin(actor, request)
                if twin is not None:
                    return await self._reuse_pending(
                        actor, device, twin, idempotency_key, fingerprint
                    )
            now = self._command_time()
            # An awaiting request is written and published in its final state inside this critical
            # section. A concurrent duplicate can then always see it (M-02): there is no window in
            # which the record exists only as REQUESTED.
            awaiting = decision.outcome is Outcome.REQUIRE_CONFIRMATION
            record = CommandRecord(
                id=str(uuid.uuid4()),
                home_id=actor.home_id,
                device_id=device.id,
                capability=request.capability,
                value=request.value,
                actor_id=actor.user_id,
                origin=actor.origin,
                status=CommandStatus.AWAITING_CONFIRMATION if awaiting else CommandStatus.REQUESTED,
                reasons=list(decision.reasons) if awaiting else [],
                idempotency_key=idempotency_key,
                created_at=now,
                updated_at=now,
                confirmation_expires_at=now + self.confirmation_ttl if awaiting else None,
                session_binding=binding_of(actor),
            )
            hit = await self.store.create(
                record,
                fingerprint,
                now + self.idempotency_ttl if idempotency_key else None,
                now,
            )
            if hit is not None:
                if hit.fingerprint != fingerprint:
                    await self._audit_raw(
                        actor, "idempotency.conflict", device.id, hit.record.id, {}
                    )
                    raise IdempotencyConflictError(
                        "Idempotency-Key đã được dùng cho một yêu cầu khác."
                    )
                existing = self._active.get(hit.record.id, hit.record)
                await self._expire_if_due(existing)
                return SubmitResult(record=existing, replayed=True)
            self._active[record.id] = record
            self._capture_command(record)

        await self._audit(record, "command.requested", value=request.value)
        if decision.outcome is Outcome.DENY:
            await self._finish(record, CommandStatus.REJECTED, reasons=decision.reasons)
        elif awaiting:
            # Already written and published as awaiting inside the critical section above.
            await self._audit(record, "command.awaiting_confirmation")
        else:
            await self._dispatch(record, device)
        return SubmitResult(record=record)

    async def _pending_twin(self, actor: Actor, request: CommandRequest) -> CommandRecord | None:
        """The oldest live awaiting request that is the same action for the same actor (M-02).

        Same home, actor, visitor binding, origin, device, capability and value (type included, so
        ``true`` and ``1`` never match). Due requests are expired first, and one being decided right
        now is skipped. Other actors, other values and other devices never match.
        """
        twins = sorted(
            (
                r
                for r in self._active.values()
                if r.status is CommandStatus.AWAITING_CONFIRMATION
                and r.home_id == actor.home_id
                and r.actor_id == actor.user_id
                and r.session_binding == binding_of(actor)
                and r.origin == actor.origin
                and r.device_id == request.device_id
                and r.capability == request.capability
                and type(r.value) is type(request.value)
                and r.value == request.value
            ),
            key=lambda r: (r.created_at, r.id),
        )
        for record in twins:
            await self._expire_if_due(record)
            if (
                record.status is CommandStatus.AWAITING_CONFIRMATION
                and record.id not in self._deciding
            ):
                return record
        return None

    async def _reuse_pending(
        self,
        actor: Actor,
        device: Device,
        twin: CommandRecord,
        idempotency_key: str | None,
        fingerprint: str | None,
    ) -> SubmitResult:
        """Answer a duplicate request with ``twin``. The twin keeps its own actor, creation time,
        expiry and audit trail; the duplicate is recorded as an audit event linked to it. An
        idempotency key is bound to the twin, so a retry replays it like any other command."""
        if idempotency_key is not None:
            now = self._clock()
            hit = await self.store.bind_key(
                actor.home_id,
                actor.user_id,
                idempotency_key,
                fingerprint or "",
                twin.id,
                now + self.idempotency_ttl,
                now,
            )
            if hit is not None:
                # The key was already used. Same request: replay it. Another request: refuse.
                if hit.fingerprint != fingerprint:
                    await self._audit_raw(
                        actor, "idempotency.conflict", device.id, hit.record.id, {}
                    )
                    raise IdempotencyConflictError(
                        "Idempotency-Key đã được dùng cho một yêu cầu khác."
                    )
                existing = self._active.get(hit.record.id, hit.record)
                await self._expire_if_due(existing)
                return SubmitResult(record=existing, replayed=True)
        await self._audit_raw(
            actor, "command.duplicate_reused", device.id, twin.id, {"origin": actor.origin.value}
        )
        return SubmitResult(record=twin, reused=True)

    async def confirm(self, approver: Actor, command_id: str, approve: bool) -> CommandRecord:
        self._check_accepting()
        record = await self.get_command(approver.home_id, command_id)
        if record.session_binding != binding_of(approver):
            # Another visitor's request: refused as absent, so it cannot even be probed.
            raise NotFoundError(f"command {command_id}")
        device = self.device_in_home(record.home_id, record.device_id)
        if record.status is not CommandStatus.AWAITING_CONFIRMATION:
            raise ConfirmationError("NOT_AWAITING", f"Lệnh đang ở trạng thái {record.status}.")
        # Re-resolve the approver: a demoted or removed owner must not approve with the role
        # the request was authenticated with a moment ago.
        live = await self.member(approver.home_id, approver.user_id)
        if live is not None:
            approver = approver.model_copy(update={"role": live.role})
        if live is None or not policy.may_confirm(approver, device):
            await self._audit(record, "confirmation.forbidden", actor_id=approver.user_id)
            raise ConfirmationError("FORBIDDEN_ROLE", "Chỉ chủ nhà mới xác nhận được thao tác này.")

        # Atomic, single-use claim bound to this command id: a concurrent or replayed
        # confirmation, or one after expiry, finds the status already changed and fails.
        new_status = CommandStatus.REQUESTED if approve else CommandStatus.CANCELLED
        if not await self._claim(record, new_status, approver.user_id):
            raise ConfirmationError("NOT_AWAITING", "Yêu cầu xác nhận không còn hiệu lực.")

        if not approve:
            await self._finish(
                record,
                CommandStatus.CANCELLED,
                reasons=[Reason(code="REJECTED_BY_OWNER", message="Chủ nhà đã từ chối.")],
            )
            return record

        # F11: the claim awaited the store; re-resolve both people before anything is sent.
        try:
            live = await self.member(record.home_id, approver.user_id)
            requester = await self.member(record.home_id, record.actor_id)
        except asyncio.CancelledError:
            self._track(
                asyncio.ensure_future(
                    self._finish(
                        record,
                        CommandStatus.CANCELLED,
                        reasons=[
                            Reason(
                                code="CONFIRMATION_INTERRUPTED",
                                message="Xác nhận bị gián đoạn; lệnh chưa được gửi.",
                            )
                        ],
                    )
                )
            )
            raise
        except Exception as exc:
            logger.error("CONFIRMATION_REAUTHORIZATION_FAILED command=%s", record.id)
            await self._finish(
                record,
                CommandStatus.REJECTED,
                reasons=[
                    Reason(
                        code="AUTHORIZATION_UNAVAILABLE",
                        message="Không kiểm tra lại được quyền; lệnh chưa được gửi.",
                    )
                ],
            )
            raise StoreUnavailableError("authorization could not be re-checked") from exc
        approver_now = approver.model_copy(update={"role": live.role}) if live else None
        if approver_now is None or not policy.may_confirm(approver_now, device):
            await self._audit(record, "confirmation.forbidden", actor_id=approver.user_id)
            await self._finish(
                record,
                CommandStatus.REJECTED,
                reasons=[
                    Reason(
                        code="APPROVER_NOT_AUTHORIZED",
                        message="Người duyệt không còn quyền xác nhận; lệnh chưa được gửi.",
                    )
                ],
            )
            return record

        await self._audit(record, "confirmation.approved", actor_id=approver.user_id)
        # Approval is not authorization: re-run the policy with the requester's own role
        # and the current device state.
        if requester is None:
            await self._finish(
                record,
                CommandStatus.REJECTED,
                reasons=[
                    Reason(code="REQUESTER_REMOVED", message="Người yêu cầu không còn quyền.")
                ],
            )
            return record
        actor = Actor(
            user_id=requester.user_id,
            home_id=record.home_id,
            role=requester.role,
            origin=record.origin,
            demo_session=record.session_binding is not None,
            demo_binding=record.session_binding,
        )
        request = CommandRequest(
            device_id=record.device_id, capability=record.capability, value=record.value
        )
        decision = policy.evaluate(actor, device, request, self.view(device))
        if decision.outcome is Outcome.DENY:
            await self._finish(record, CommandStatus.REJECTED, reasons=decision.reasons)
            return record
        await self._dispatch(record, device)
        return record

    async def _claim(
        self, record: CommandRecord, new_status: CommandStatus, approver_id: str
    ) -> bool:
        """Take the decision guard, claim durably, mirror a won claim in runtime state.

        Checked again after every await before the guard: an expiry that decided meanwhile, or
        is deciding now, wins and the confirmation fails without writing anything.
        """
        if record.status is not CommandStatus.AWAITING_CONFIRMATION or record.id in self._deciding:
            return False
        self._deciding.add(record.id)
        now = self._clock()
        try:
            write = asyncio.ensure_future(
                self.store.claim(
                    record.id, CommandStatus.AWAITING_CONFIRMATION, new_status, approver_id, now
                )
            )
        except BaseException:
            self._deciding.discard(record.id)
            raise
        try:
            claimed = await asyncio.shield(write)
        except asyncio.CancelledError:
            # The claim may still commit in its worker: keep the guard until it finishes.
            write.add_done_callback(
                functools.partial(self._settle_cancelled_claim, record, new_status, approver_id)
            )
            raise
        except Exception as exc:
            self._deciding.discard(record.id)
            # Outcome unknown (the commit may have happened): fail closed, send nothing. An
            # expiry later finds the row claimed and defers to the durable state.
            logger.error("CONFIRMATION_CLAIM_FAILED command=%s", record.id)
            raise StoreUnavailableError("approval claim could not be recorded") from exc
        if claimed:
            self._mirror_claim(record, new_status, approver_id, now)
        self._deciding.discard(record.id)
        return claimed

    def _mirror_claim(
        self, record: CommandRecord, new_status: CommandStatus, approver_id: str, now: datetime
    ) -> None:
        record.status = new_status
        record.confirmed_by = approver_id
        record.updated_at = now
        self._active[record.id] = record
        self._capture_command(record)

    def _settle_cancelled_claim(
        self,
        record: CommandRecord,
        new_status: CommandStatus,
        approver_id: str,
        write: "asyncio.Future[bool]",
    ) -> None:
        """Done-callback of a claim whose caller was cancelled. A won claim is finished as
        CANCELLED without dispatch; the guard is released only after that."""
        if write.cancelled() or write.exception() is not None or not write.result():
            self._deciding.discard(record.id)
            return
        self._mirror_claim(record, new_status, approver_id, self._clock())
        code, message = (
            ("REJECTED_BY_OWNER", "Chủ nhà đã từ chối.")
            if new_status is CommandStatus.CANCELLED
            else ("CONFIRMATION_INTERRUPTED", "Xác nhận bị gián đoạn; lệnh chưa được gửi.")
        )

        async def finish() -> None:
            try:
                await self._finish(
                    record, CommandStatus.CANCELLED, reasons=[Reason(code=code, message=message)]
                )
            finally:
                self._deciding.discard(record.id)

        self._track(asyncio.ensure_future(finish()))

    def _track(self, task: "asyncio.Future[None]") -> None:
        self._tasks.add(task)  # type: ignore[arg-type]
        task.add_done_callback(self._tasks.discard)  # type: ignore[arg-type]

    # ---- startup recovery ----------------------------------------------------------------

    async def recover(self) -> list[CommandRecord]:
        """Mark commands left unfinished by a previous process as INTERRUPTED. Never resend."""
        recovered = []
        for record in await self.store.list_unfinished():
            await self._finish(
                record,
                CommandStatus.INTERRUPTED,
                reasons=[
                    Reason(
                        code="SERVER_RESTARTED",
                        message="Máy chủ khởi động lại khi lệnh đang xử lý; kết quả chưa xác định.",
                    )
                ],
            )
            recovered.append(record)
        self._interrupted.extend(recovered)
        return recovered

    async def reconcile_interrupted(self, synced_gateways: Iterable[str] | None = None) -> None:
        """After the initial gateway synchronization, record whether each interrupted command's
        target value is what the device now reports. Informational only: the status stays
        INTERRUPTED and a match is not proof that the old command caused it.

        ``synced_gateways`` (S2-05): only devices of these gateways may be compared; any other
        record gets STATE_UNKNOWN_AFTER_RESTART. None keeps the historical behaviour (every
        gateway counts as synchronized). The value must be trusted and current: the device view
        status SIMULATED or CONFIRMED (not unknown, untrusted, stale, offline or pending).

        S2-09 D: the decision of each record is computed once and then kept. A retry after a
        storage or audit failure writes the same decision, never a second, contradictory one.
        A record leaves the backlog only after its durable write and its audit both succeeded.
        A failed attempt is retried by the control service with bounded backoff.
        """
        synced = None if synced_gateways is None else frozenset(synced_gateways)
        async with self._reconcile_lock:  # concurrent attempts run one after another
            deferred = await self._reconcile_pending(synced)
        if deferred and not self._closed:
            self._schedule_reconcile_retry(synced, attempt=1)

    async def _reconcile_pending(self, synced: frozenset[str] | None) -> bool:
        """Returns True when a record was deferred (storage or audit failure)."""
        while self._interrupted:
            record = self._interrupted[0]
            decision = self._reconcile_decisions.get(record.id)
            if decision is None:
                decision = self._restart_state(record, synced)
                self._reconcile_decisions[record.id] = decision
            code, msg = decision
            if not any(reason.code == code for reason in record.reasons):
                record.reasons = [*record.reasons, Reason(code=code, message=msg)]
            record.updated_at = self._clock()
            self._capture_command(record)
            try:
                await self.store.save(record)
            except Exception:
                logger.error("RECONCILE_DEFERRED command=%s", record.id)
                return True
            audited = await self._audit(record, "command.reconciled", state=code)
            if not audited:
                logger.error("RECONCILE_AUDIT_DEFERRED command=%s", record.id)
                return True
            self._interrupted.pop(0)
            self._reconcile_decisions.pop(record.id, None)
        return False

    def _schedule_reconcile_retry(self, synced: frozenset[str] | None, attempt: int) -> None:
        if attempt > MAX_RECONCILE_ATTEMPTS:
            logger.error("RECONCILE_GAVE_UP remaining=%d", len(self._interrupted))
            return
        delay = min(30.0, self.reconcile_retry_base_s * (2 ** (attempt - 1)))

        async def retry() -> None:
            await asyncio.sleep(delay)
            if self._closed:
                return
            async with self._reconcile_lock:
                deferred = await self._reconcile_pending(synced)
            if deferred:
                self._schedule_reconcile_retry(synced, attempt + 1)

        task = asyncio.ensure_future(retry())
        self._track(task)

    def _restart_state(
        self, record: CommandRecord, synced: frozenset[str] | None
    ) -> tuple[str, str]:
        unknown = ("STATE_UNKNOWN_AFTER_RESTART", "Chưa biết trạng thái thiết bị.")
        device = self.devices.get(record.device_id)
        cap = device.capability(record.capability) if device else None
        if device is None or cap is None or (synced is not None and device.gateway not in synced):
            return unknown
        obs = self.state.observation(record.device_id, record.capability)
        if obs is None or self.state.connectivity(record.device_id) is not Connectivity.ONLINE:
            return unknown
        current = next(
            (c for c in self.view(device).capabilities if c.kind is record.capability), None
        )
        if current is None or current.status not in _TRUSTED_CURRENT:
            return unknown
        if cap.matches(record.value, obs.value):
            return "STATE_MATCHES_AFTER_RESTART", "Thiết bị hiện có giá trị của lệnh."
        return "STATE_DIFFERS_AFTER_RESTART", "Thiết bị hiện khác giá trị của lệnh."

    # ---- gateway lifecycle and shutdown (S2-05) ------------------------------------------

    def _check_accepting(self) -> None:
        if not self._accepting:
            raise ServiceStoppingError("the service is shutting down")

    def _unavailable_reason(self, device: Device) -> Reason | None:
        if not self._accepting:
            return Reason(
                code="SERVICE_STOPPING", message="Hệ thống đang dừng; lệnh chưa được gửi."
            )
        if self._gateway_available is not None and not self._gateway_available(device.gateway):
            return Reason(
                code="GATEWAY_UNAVAILABLE",
                message="Gateway chưa sẵn sàng hoặc đang offline; lệnh chưa được gửi.",
            )
        return None

    def _admission(
        self, device: Device, kind: CapabilityKind, gateway: DeviceGateway
    ) -> Reason | None:
        """Capability-specific admission (S2-08 F24). Synchronous and side-effect free.

        Gateway readiness alone never authorizes a command: the capability must exist, be
        writable, and be qualified by the gateway (current mapping, approved profile, no assumed
        or conflicted state, synchronized epoch). Gateways without a qualification hook (the
        simulator) keep their behaviour.
        """
        cap = device.capability(kind)
        if cap is None:
            return _refusal("CAPABILITY_NOT_SUPPORTED")
        if not cap.writable:
            return _refusal("CAPABILITY_READ_ONLY")
        admission_block = getattr(gateway, "admission_block", None)
        if admission_block is None:
            return None
        code = admission_block(device, kind)
        return None if code is None else _refusal(code)

    def close_admission(self) -> None:
        """First shutdown step (synchronous): refuse new commands and approvals."""
        self._accepting = False

    @property
    def accepting(self) -> bool:
        return self._accepting

    async def shutdown(self, timeout_s: float = 5.0) -> int:
        """Ignore further gateway reports, cancel and join owned tasks within ``timeout_s``.

        Returns how many tasks were still running after the timeout. A cancelled verification
        leaves its DISPATCHED row for recovery (INTERRUPTED at the next start); a database
        write already running in a worker thread finishes there, and the store's close waits
        for it. Idempotent.
        """
        self._accepting = False
        self._closed = True
        tasks = [t for t in self._tasks if not t.done()]
        for task in tasks:
            task.cancel()
        if not tasks:
            return 0
        _, left = await asyncio.wait(tasks, timeout=timeout_s)
        if left:
            logger.error("CONTROL_TASKS_STOP_TIMEOUT count=%d", len(left))
        return len(left)

    def gateway_status_changed(
        self, gateway_id: str, home_id: str, available: bool, *, alert: bool = True
    ) -> None:
        """Synchronous: called by the supervisor on every lifecycle transition after startup.

        Unavailable: the gateway's devices become OFFLINE at backend time (their last values
        stay "last known", never current confirmation) and GATEWAY_OFFLINE becomes active.
        Available again: only the alert resolves; devices come back ONLINE through the
        gateway's own synchronization reports, not by assumption. ``alert=False`` (a disabled
        gateway) marks the devices offline without raising a fault alert.
        """
        if self._closed or home_id not in self.homes:
            return
        now = self._clock()
        if available:
            self._gateway_unavailable.discard(gateway_id)
            if gateway_id in self._gateway_offline:
                del self._gateway_offline[gateway_id]
                self._capture_gateway_alert(gateway_id, home_id, now, active=False)
            return
        if gateway_id in self._gateway_unavailable:
            return  # still unavailable (e.g. BACKOFF -> CONNECTING): nothing new to say
        self._gateway_unavailable.add(gateway_id)
        source = Source.SIMULATED if self._is_simulated(gateway_id) else Source.REPORTED
        for device in self.devices.values():
            if device.gateway == gateway_id and device.home_id == home_id:
                self.state.apply(device.id, {}, source, now, connectivity=Connectivity.OFFLINE)
                # F23: the epoch ends now. Trust, generations and pending candidates of every
                # capability are invalidated before any later report or acknowledgement can use
                # them; the invalidation also publishes the device view.
                self._invalidate(device, now)
        if alert:
            self._gateway_offline[gateway_id] = (home_id, now)
            self._capture_gateway_alert(gateway_id, home_id, now, active=True)

    def _is_simulated(self, gateway_id: str) -> bool:
        return getattr(self.gateways.get(gateway_id), "name", "") == "simulator"

    def gateway_alerts(self, home_id: str) -> list[AlertSummary]:
        """Active GATEWAY_OFFLINE alerts of the home (runtime state, re-derived on rebuild)."""
        return [
            _gateway_alert(gid, since, active=True)
            for gid, (owner, since) in sorted(self._gateway_offline.items())
            if owner == home_id
        ]

    def _capture_gateway_alert(
        self, gateway_id: str, home_id: str, at: datetime, *, active: bool
    ) -> None:
        try:
            alert = _gateway_alert(gateway_id, at, active=active)
        except (ValueError, TypeError):
            self._capture_failed(home_id)
            return
        self._capture(
            CapturedEvent(
                home_id=home_id, type="safety.alert", emitted_at=at, data=AlertData(alert=alert)
            )
        )

    # ---- gateway side --------------------------------------------------------------------

    def _capture_device(self, device: Device) -> None:
        try:
            view = self.public_device_view(device)
        except (ValueError, TypeError):
            self._capture_failed(device.home_id)
            return
        self._capture(
            CapturedEvent(
                home_id=device.home_id,
                type="device.view",
                emitted_at=self._clock(),
                data=DeviceData(device=view),
            )
        )

    def _capture_command(self, record: CommandRecord) -> None:
        self._command_revisions[record.home_id] = self._command_revisions.get(record.home_id, 0) + 1
        try:
            summary = self.public_command(record)
        except (ValueError, TypeError):
            self._capture_failed(record.home_id)
            return
        self._capture(
            CapturedEvent(
                home_id=record.home_id,
                type="command.updated",
                emitted_at=self._clock(),
                data=CommandData(command=summary),
            )
        )

    def _capture_storage(self, home_id: str, degraded: bool) -> None:
        """STORAGE_DEGRADED while any outcome of the home is unsaved (see _refresh_storage_health).
        A failed capture never produces another alert (no recursion)."""
        if degraded == (home_id in self._storage_degraded):
            return
        now = self._clock()
        if degraded:
            self._storage_degraded[home_id] = now
        else:
            del self._storage_degraded[home_id]
        try:
            alert = _storage_alert(now, active=degraded)
        except (ValueError, TypeError):
            self._capture_failed(home_id)  # never raise from the best-effort save path
            return
        self._capture(
            CapturedEvent(
                home_id=home_id, type="safety.alert", emitted_at=now, data=AlertData(alert=alert)
            )
        )

    def storage_alert(self, home_id: str) -> AlertSummary | None:
        """The active STORAGE_DEGRADED alert of the home, if any (runtime state)."""
        since = self._storage_degraded.get(home_id)
        return _storage_alert(since, active=True) if since is not None else None

    def _capture(self, event: CapturedEvent) -> None:
        try:
            self.events.capture(event)
        except Exception:
            # Do not log arbitrary sink exceptions or let delivery break device control.
            self._capture_failed(event.home_id)

    def _capture_failed(self, home_id: str) -> None:
        # Future projection must compare this generation before attach/delivery.
        self.event_capture_generation[home_id] = self.event_capture_generation.get(home_id, 0) + 1
        logger.error("EVENT_CAPTURE_FAILED")

    def _invalidate(self, device: Device, at) -> None:
        for cap in device.capabilities:
            self.state.quality[(device.id, cap.kind)] = EvidenceQuality.UNTRUSTED
            self._bump_capability(device.id, cap.kind)
        self._generations[device.id] = self._generations.get(device.id, 0) + 1
        self._invalidated_at[device.id] = max(at, self._invalidated_at.get(device.id, at))
        for key in list(self._candidates):
            if key[0] == device.id:
                del self._candidates[key]
        self._capture_device(device)

    def _bump_capability(self, device_id: str, kind: CapabilityKind) -> None:
        key = (device_id, kind)
        self._cap_generations[key] = self._cap_generations.get(key, 0) + 1
        self._candidates.pop(key, None)

    def _apply_unverified(self, device: Device, report: StateReport) -> bool:
        """Per-capability downgrade (S2-07, F21): mark quality, invalidate that capability's
        candidate and generation; the device's other capabilities are untouched. The observation
        time is never changed here."""
        changed = False
        for kind, reason in report.unverified.items():
            if device.capability(kind) is None:
                continue
            key = (device.id, kind)
            code = reason if reason in QUALITY_REASONS else "INVALID_REPORT"
            self.state.quality[key] = (
                EvidenceQuality.ASSUMED if code == "ASSUMED_REPORT" else EvidenceQuality.UNTRUSTED
            )
            self.state.quality_reasons[key] = code
            self._bump_capability(device.id, kind)
            changed = True
        return changed

    def set_reliability_profiles(self, profiles: Mapping[tuple[str, CapabilityKind], str]) -> int:
        """Replace the approved profile identities (F3). Every device with a removed or changed
        profile is invalidated: verification eligibility ends (generation, candidates) and a new
        ``device.view`` shows the downgraded trust instead of a stale "confirmed". Returns the
        number of devices invalidated."""
        new = dict(profiles)
        changed_devices = {
            device_id
            for (device_id, _kind) in set(self.reliability_profiles) | set(new)
            if self.reliability_profiles.get((device_id, _kind)) != new.get((device_id, _kind))
        }
        self.reliability_profiles = new
        now = self._clock()
        for device_id in sorted(changed_devices):
            device = self.devices.get(device_id)
            if device is not None:
                self._invalidate(device, now)
        return len(changed_devices)

    async def on_report(self, report: StateReport, *, gateway_id: str | None = None) -> None:
        if self._closed:
            return  # shutdown: late gateway callbacks never touch state or stores
        device = self.devices.get(report.device_id)
        if device is None or (gateway_id is not None and device.gateway != gateway_id):
            return
        if device.gateway not in self.gateways or device.home_id not in self.homes:
            return
        if report.observed_at.tzinfo is None or (
            report.connectivity_at is not None and report.connectivity_at.tzinfo is None
        ):
            return
        if report.epoch < 0 or (
            report.connectivity_at is not None
            and report.connectivity_at > self._clock() + self.clock_skew
        ):
            return
        if report.observed_at > self._clock() + self.clock_skew:
            self._invalidate(device, self._clock())
            return
        current_epoch = self._epochs.get(device.gateway, 0)
        if report.epoch < current_epoch:
            return
        if report.epoch > current_epoch:
            self._epochs[device.gateway] = report.epoch
            for other in self.devices.values():
                if other.gateway == device.gateway:
                    self._invalidate(other, report.connectivity_at or report.observed_at)
        for kind, value in report.values.items():
            cap = device.capability(kind)
            if (
                cap is None
                or cap.validate_value(value)
                or (isinstance(value, float) and not math.isfinite(value))
            ):
                self._invalidate(device, report.observed_at)
                return
        self._revision += 1
        fresh = report.fresh is True or (
            report.fresh is None and report.source.value == "simulated"
        )
        quality = report.evidence or (
            EvidenceQuality.SIMULATED
            if report.source.value == "simulated"
            else EvidenceQuality.UNTRUSTED
        )
        trusted = (report.source.value == "simulated" and quality is EvidenceQuality.SIMULATED) or (
            report.source.value == "reported"
            and quality is EvidenceQuality.REPORTED
            and report.profile_revision is not None
            and all(
                self.reliability_profiles.get((device.id, kind)) == report.profile_revision
                for kind in report.values
            )
        )
        self._apply_unverified(device, report)
        conn_at = report.connectivity_at or report.observed_at
        current_conn = self.state.connectivity_at(device.id)
        if report.connectivity is not None and (current_conn is None or conn_at >= current_conn):
            self.state.apply(device.id, {}, report.source, conn_at, report.connectivity)
            if report.connectivity is not Connectivity.ONLINE:
                self._invalidate(device, conn_at)
        accepted = set()
        for kind, value in report.values.items():
            key = (device.id, kind)
            previous = self._watermarks.get(key)
            if previous is not None and report.observed_at <= previous:
                if report.observed_at == previous:
                    obs = self.state.observation(device.id, kind)
                    if (
                        not trusted
                        or not fresh
                        or obs is None
                        or obs.value != value
                        or obs.correlation_id != report.correlation_id
                    ):
                        self._invalidate(device, report.observed_at)
                continue
            self._watermarks[key] = report.observed_at
            if not trusted or not fresh:
                self._invalidate(device, report.observed_at)
                self.state.quality[key] = (
                    quality if quality is EvidenceQuality.ASSUMED else EvidenceQuality.UNTRUSTED
                )
                continue
            if report.observed_at <= self._invalidated_at.get(
                device.id, report.observed_at - timedelta(microseconds=1)
            ):
                continue
            applied = self.state.apply(
                device.id,
                {kind: value},
                report.source,
                report.observed_at,
                None,
                report.correlation_id,
                infer_connectivity=report.connectivity_at is None,
            )
            if kind not in applied:
                continue
            self.state.quality[key] = quality
            self.state.quality_reasons.pop(key, None)
            accepted.update(applied)
            self._profiles[key] = report.profile_revision
            self._candidates.pop(key, None)
            if report.source is Source.REPORTED and report.ingress is None:
                continue  # no socket receipt: this value can never verify a command (F22)
            self._candidates[key] = Candidate(
                report.model_copy(deep=True),
                self._receipt_of(report),
                self._revision,
                report.epoch,
                self._generations.get(device.id, 0),
                self._cap_generations.get(key, 0),
            )
        self._capture_device(device)
        for kind in accepted:
            key = (device.id, kind)
            pending = self._pending.get(key)
            cap = device.capability(kind)
            if pending is not None and cap is not None:
                method = self._verification(pending, cap, report, report.values[kind])
                record = self._active.get(pending.command_id)
                if method is not None and record is not None:
                    await self._succeed(record, report.values[kind], method)

    def _receipt_of(self, report: StateReport) -> float:
        """The time a report entered the system. Reported values use the original socket
        ingress time (F22); processing time is never substituted for it."""
        if report.ingress is not None:
            return report.ingress.mono
        return self._mono()

    def _verification(
        self, pending: PendingCommand, cap: Capability, report: StateReport, value: CommandValue
    ) -> Verification | None:
        record = self._active.get(pending.command_id)
        if record is None or record.status not in IN_FLIGHT:
            return None
        device = self.devices[record.device_id]
        candidate = self._candidates.get((device.id, cap.kind))
        if candidate is None or pending.started_mono is None or pending.deadline is None:
            return None
        if candidate.report != report or self.state.quality.get((device.id, cap.kind)) not in {
            EvidenceQuality.REPORTED,
            EvidenceQuality.SIMULATED,
        }:
            return None
        if not (
            pending.started_mono <= candidate.receipt < pending.deadline
            and self._mono() < pending.deadline
        ):
            return None
        if report.source is Source.REPORTED:
            # Ingress ordering (F22): same connection epoch and a sequence after the boundary.
            stamp = report.ingress
            if (
                stamp is None
                or pending.ingress_baseline is None
                or stamp.epoch != pending.epoch
                or stamp.seq <= pending.ingress_baseline
            ):
                return None
        if (
            candidate.revision <= pending.baseline
            or candidate.epoch != pending.epoch
            or candidate.epoch != self._epochs.get(device.gateway, 0)
        ):
            return None
        if (
            candidate.generation != pending.generation
            or candidate.generation != self._generations.get(device.id, 0)
        ):
            return None
        cap_key = (device.id, cap.kind)
        if (
            candidate.capability_generation != pending.capability_generation
            or candidate.capability_generation != self._cap_generations.get(cap_key, 0)
        ):
            return None  # trust of this capability was lost after dispatch (F21)
        if report.profile_revision != pending.profile_revision:
            return None
        if (
            report.source is Source.REPORTED
            and self.reliability_profiles.get((device.id, cap.kind)) != report.profile_revision
        ):
            return None
        if report.source.value == "reported" and not pending.explicit_boundary:
            return None
        if self.state.connectivity(device.id) is not Connectivity.ONLINE:
            return None
        if (
            pending.dispatched_at is None
            or report.observed_at < pending.dispatched_at - self.clock_skew
        ):
            return None
        if (
            cap.max_age_s is not None
            and (self._clock() - report.observed_at).total_seconds() > cap.max_age_s
        ):
            return None
        if not cap.matches(pending.value, value):
            return None
        if report.correlation_id is not None:
            return (
                Verification.CORRELATED
                if report.correlation_id in pending.correlation_ids
                else None
            )
        if self._requires_correlation(device.gateway):
            return None  # S2-08: a Home Assistant command needs its own context (F24)
        return Verification.STATE_MATCH

    def _requires_correlation(self, gateway_id: str) -> bool:
        return bool(getattr(self.gateways.get(gateway_id), "requires_correlation", False))

    async def wait_until_terminal(self, command_id: str, timeout_s: float) -> CommandRecord:
        """Test/agent helper: wait for a command to leave its in-flight state."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_s
        record = self._active.get(command_id) or await self.store.get(command_id)
        if record is None:
            raise NotFoundError(f"command {command_id}")
        while record.status not in TERMINAL | {CommandStatus.AWAITING_CONFIRMATION}:
            if loop.time() >= deadline:
                break
            await asyncio.sleep(0.01)
        return record

    # ---- internals -----------------------------------------------------------------------

    async def _dispatch(self, record: CommandRecord, device: Device) -> None:
        key = (device.id, record.capability)
        if key in self._pending:
            await self._finish(record, CommandStatus.REJECTED, reasons=[_busy(device)])
            return
        unavailable = self._unavailable_reason(device)
        if unavailable is not None:
            # Before the in-flight row and the gateway call: nothing is sent.
            await self._finish(record, CommandStatus.REJECTED, reasons=[unavailable])
            return

        gateway = self.gateways.get(device.gateway)
        if gateway is None:
            await self._finish(
                record,
                CommandStatus.FAILED,
                reasons=[
                    Reason(code="NO_GATEWAY", message=f"Chưa cấu hình gateway {device.gateway}.")
                ],
            )
            return
        refusal = self._admission(device, record.capability, gateway)
        if refusal is not None:
            # Before the in-flight row: an unqualified capability never reaches the gateway.
            await self._finish(record, CommandStatus.REJECTED, reasons=[refusal])
            return

        now = self._clock()
        record.status = CommandStatus.DISPATCHING
        record.updated_at = now
        # Register before sending so a very fast report can still be matched. A gateway that
        # requires its own correlation (Home Assistant) is never matched by the internal id.
        self._pending[key] = PendingCommand(
            command_id=record.id,
            value=record.value,
            dispatched_at=None,
            correlation_ids=frozenset()
            if self._requires_correlation(device.gateway)
            else frozenset({record.id}),
        )
        self._verified[record.id] = asyncio.Event()
        self._capture_command(record)
        self._capture_device(device)
        cap_generation = self._cap_generations.get(key, 0)
        try:
            # Persist "in flight" BEFORE the side effect: a crash after this point leaves a
            # DISPATCHING row that recovery turns into INTERRUPTED, so it is never resent.
            await self.store.save(record)
        except asyncio.CancelledError:
            # Cancelled while the in-flight row was written: no transport task exists yet, so
            # nothing can have been transmitted. Release the reservation and settle the row.
            self._release(record)
            self._verified.pop(record.id, None)
            with contextlib.suppress(Exception):
                await self._finish(
                    record,
                    CommandStatus.REJECTED,
                    reasons=[Reason(code="CANCELLED_BEFORE_TRANSMISSION", message=_NOT_SENT)],
                )
            raise
        except StaleRecordError:
            # The durable row was decided elsewhere (terminal): never send.
            self._release(record)
            self._verified.pop(record.id, None)
            self._defer_to_durable(record)
            return
        except StoreConflictError:
            self._release(record)
            self._verified.pop(record.id, None)
            await self._finish(record, CommandStatus.REJECTED, reasons=[_busy(device)])
            return
        except Exception as exc:
            # Could not record "in flight": do not send anything.
            self._release(record)
            self._verified.pop(record.id, None)
            await self._finish(
                record,
                CommandStatus.FAILED,
                reasons=[
                    Reason(code="STORE_UNAVAILABLE", message="Không ghi được lệnh; chưa gửi.")
                ],
            )
            raise StoreUnavailableError(str(exc)) from exc

        # Admission again after the durable write (F24): a trust or epoch change during the write
        # refuses the command; nothing has been transmitted yet.
        refusal = self._admission(device, record.capability, gateway)
        if refusal is not None:
            self._release(record)
            self._verified.pop(record.id, None)
            await self._finish(record, CommandStatus.REJECTED, reasons=[refusal])
            return

        # The transport call runs as its own tracked task, so a missing acknowledgement never
        # cancels a transmission that may already be on the wire. The late outcome is settled by
        # ``_settle_late``; nothing here ever sends a second time.
        send = asyncio.ensure_future(
            self._send_at_boundary(gateway, device, record, cap_generation)
        )
        self._track(send)
        gateway_corr: str | None = None
        acknowledged = False
        try:
            gateway_corr = await asyncio.wait_for(asyncio.shield(send), self.dispatch_timeout_s)
            acknowledged = True
        except asyncio.CancelledError:
            # The send task is shielded and may still wait before its boundary (send lock). Mark
            # the command abandoned so the transmission gate refuses it; after the boundary the
            # gate is not consulted again and the outcome is settled as unknown.
            self._abandoned.add(record.id)
            self._track(asyncio.ensure_future(self._settle_late(record, device, send)))
            raise
        except GatewayError as exc:
            if record.status is not CommandStatus.DISPATCHING:
                return  # a verifying report already arrived: evidence wins
            await self._finish_refused(record, exc)
            return
        except GatewayOutcomeUnknown:
            if record.status is not CommandStatus.DISPATCHING:
                return
            # Transmission may have begun and the connection ended: never a proven failure.
            record.reasons = [
                Reason(
                    code="GATEWAY_OUTCOME_UNKNOWN",
                    message="Mất kết nối khi gửi lệnh; lệnh có thể đã được gửi.",
                )
            ]
        except TimeoutError:
            if record.status is not CommandStatus.DISPATCHING:
                return  # verified while the ack was pending; never overwrite SUCCEEDED
            # No ack is not proof of non-delivery: keep waiting for a verifying report, and
            # adopt the acknowledgement if it arrives late.
            record.reasons = [
                Reason(
                    code="GATEWAY_ACK_TIMEOUT",
                    message="Gateway không xác nhận kịp; lệnh có thể đã được gửi.",
                )
            ]
            self._track(asyncio.ensure_future(self._settle_late(record, device, send)))

        except Exception as exc:
            # A defect or an unexpected transport error escaped the send task (S2-09 F26). It
            # must neither leave DISPATCHING with a held reservation nor escape to the caller
            # without settlement. Before the boundary it is a definite non-transmission; after it,
            # the outcome is unknown and only evidence or the deadline can close the command.
            if record.status is not CommandStatus.DISPATCHING:
                return
            if self._before_boundary(record, device):
                await self._finish(
                    record,
                    CommandStatus.FAILED,
                    reasons=[
                        Reason(
                            code="GATEWAY_ERROR_BEFORE_TRANSMISSION",
                            message="Gateway lỗi trước khi gửi; lệnh chưa được gửi.",
                        )
                    ],
                )
                return
            logger.error("GATEWAY_SEND_DEFECT command=%s type=%s", record.id, type(exc).__name__)
            record.reasons = [
                Reason(
                    code="GATEWAY_OUTCOME_UNKNOWN",
                    message="Mất kết nối khi gửi lệnh; lệnh có thể đã được gửi.",
                )
            ]
        if gateway_corr is not None:
            record.correlation_id = gateway_corr
            await self._adopt_gateway_correlation(record, device, gateway_corr)
        if record.status is CommandStatus.DISPATCHING:
            await self._enter_dispatched(record, device, acknowledged=acknowledged)
        elif acknowledged:
            # Verified while the acknowledgement was pending (S2-09 ACK audit): the acknowledgement
            # is a separate fact and is recorded once here, without reopening the command.
            await self._audit_acknowledged(record)

    async def _enter_dispatched(
        self, record: CommandRecord, device: Device, *, acknowledged: bool
    ) -> None:
        """DISPATCHING -> DISPATCHED once the transport call has settled (S2-08). Starts the
        verification wait. Only the store write happens after the transition; never a send.

        S2-09 F26: the verification timer starts before the first await. If the caller is
        cancelled during the durable write, the timer still closes the reservation, and the audit
        event is written by a tracked task. The write runs inline, so no extra scheduling point
        is introduced in the normal path."""
        record.status = CommandStatus.DISPATCHED
        record.dispatched_at = record.updated_at = self._clock()
        self._capture_command(record)
        if record.device_id in self.devices:
            self._capture_device(self.devices[record.device_id])
        timer = asyncio.create_task(self._await_verification(record))
        self._tasks.add(timer)
        timer.add_done_callback(self._tasks.discard)
        try:
            await self._save_after_side_effect(record)
        except asyncio.CancelledError:
            self._track(asyncio.ensure_future(self._audit_dispatched(record, acknowledged)))
            raise
        await self._audit_dispatched(record, acknowledged)

    async def _audit_dispatched(self, record: CommandRecord, acknowledged: bool) -> None:
        await self._audit(
            record,
            "command.dispatched",
            acknowledged=acknowledged,
            correlation=record.correlation_id is not None,
            reasons=[r.code for r in record.reasons] or None,
        )

    async def _audit_acknowledged(self, record: CommandRecord) -> None:
        """A gateway acknowledgement that arrived when the command was no longer DISPATCHING.

        Written by exactly one path per transmission (the dispatch task or the late settlement),
        so it is never duplicated. It never changes the status and never implies verification.
        """
        await self._audit(
            record,
            "command.acknowledged",
            status=record.status.value,
            correlation=record.correlation_id is not None,
        )

    async def _settle_late(
        self, record: CommandRecord, device: Device, send: "asyncio.Future[str | None]"
    ) -> None:
        """Outcome of a transport call that finished after the caller stopped waiting (S2-08).

        A late acknowledgement may adopt its context: only a matching, in-deadline report can then
        verify. A late definite refusal finishes the command as FAILED while no evidence has
        arrived. An unknown outcome leaves the command to evidence and the verification deadline.
        Nothing here sends a device command.
        """
        try:
            corr = await send
        except asyncio.CancelledError:
            return  # shutdown: the store recovers the in-flight row
        except GatewayError as exc:
            if record.status is CommandStatus.DISPATCHING:
                await self._finish_refused(record, exc)
            return
        except Exception:
            if record.status is CommandStatus.DISPATCHING and self._before_boundary(record, device):
                # The gateway opens the boundary before any frame is written: an error raised
                # with no boundary yet is a definite non-transmission (S2-09 F26).
                await self._finish(
                    record,
                    CommandStatus.FAILED,
                    reasons=[
                        Reason(
                            code="GATEWAY_ERROR_BEFORE_TRANSMISSION",
                            message="Gateway lỗi trước khi gửi; lệnh chưa được gửi.",
                        )
                    ],
                )
                return
            # Outcome unknown (transport loss, timeout, defect): the transmission may have begun.
            # The verification window must still open, so the command ends by evidence or its
            # deadline, never by a stuck DISPATCHING row (S2-09 F26).
            if record.status is CommandStatus.DISPATCHING:
                record.reasons = [
                    Reason(
                        code="GATEWAY_OUTCOME_UNKNOWN",
                        message="Mất kết nối khi gửi lệnh; lệnh có thể đã được gửi.",
                    )
                ]
                await self._enter_dispatched(record, device, acknowledged=False)
            return
        if corr is not None and record.status in IN_FLIGHT:
            record.correlation_id = corr
            await self._adopt_gateway_correlation(record, device, corr)
        if record.status is CommandStatus.DISPATCHING:
            # The caller stopped waiting before the acknowledgement: the transmission is now
            # known to have completed, so the verification window opens here.
            await self._enter_dispatched(record, device, acknowledged=True)
        else:
            # Acknowledged after the command had settled (timed out, verified, or refused by
            # evidence). The late fact is recorded once; the terminal status is never changed.
            await self._audit_acknowledged(record)

    def _before_boundary(self, record: CommandRecord, device: Device) -> bool:
        """True only for a correlation-requiring gateway whose explicit boundary never opened."""
        pending = self._pending.get((device.id, record.capability))
        return (
            self._requires_correlation(device.gateway)
            and pending is not None
            and pending.command_id == record.id
            and not pending.explicit_boundary
        )

    async def _finish_refused(self, record: CommandRecord, exc: GatewayError) -> None:
        """A definite refusal before transmission (``HA_TRANSMISSION_REFUSED``) rejects the
        command; any other gateway refusal is an explicit failure reported by the gateway."""
        if str(exc) == "HA_TRANSMISSION_REFUSED":
            await self._finish(
                record,
                CommandStatus.REJECTED,
                reasons=[Reason(code="TRANSMISSION_REFUSED", message=_NOT_SENT)],
            )
            return
        await self._finish(
            record,
            CommandStatus.FAILED,
            reasons=[Reason(code="GATEWAY_ERROR", message=_gateway_refusal(exc))],
        )

    async def _adopt_gateway_correlation(
        self, record: CommandRecord, device: Device, gateway_corr: str
    ) -> None:
        key = (device.id, record.capability)
        pending = self._pending.get(key)
        if pending is None or pending.command_id != record.id:
            return
        if gateway_corr not in pending.correlation_ids:
            self._pending[key] = pending.model_copy(
                update={"correlation_ids": pending.correlation_ids | {gateway_corr}}
            )
        candidate = self._candidates.get(key)
        pending = self._pending.get(key)
        cap = device.capability(record.capability)
        if candidate is not None and pending is not None and cap is not None:
            report = candidate.report
            value = report.values[record.capability]
            method = self._verification(pending, cap, report, value)
            if method is not None:
                await self._succeed(record, value, method)

    def _may_transmit(
        self, record: CommandRecord, device: Device, gateway: DeviceGateway, cap_generation: int
    ) -> bool:
        """Eligibility re-checked at the actual transmission point (S2-09 F25): the command is
        still DISPATCHING under its own reservation, its capability generation is unchanged
        (no invalidation since reservation), the service is not closed, and admission still
        holds (trust, profile, epoch)."""
        key = (device.id, record.capability)
        pending = self._pending.get(key)
        return (
            not self._closed
            and record.id not in self._abandoned
            and record.status is CommandStatus.DISPATCHING
            and pending is not None
            and pending.command_id == record.id
            and self._cap_generations.get(key, 0) == cap_generation
            and self._admission(device, record.capability, gateway) is None
        )

    async def _send_at_boundary(
        self,
        gateway: DeviceGateway,
        device: Device,
        record: CommandRecord,
        cap_generation: int = 0,
    ):
        key = (device.id, record.capability)

        def start(explicit: bool = False, ingress_seq: int | None = None) -> None:
            pending = self._pending.get(key)
            if pending is None or pending.command_id != record.id or pending.explicit_boundary:
                return
            # Explicit adapter boundary supersedes provisional simulator entry. No await.
            started = self._mono()
            self._pending[key] = pending.model_copy(
                update={
                    "dispatched_at": self._clock(),
                    "started_mono": started,
                    "deadline": started + self.dispatch_timeout_s + self.verify_timeout_s,
                    "baseline": self._revision,
                    "epoch": self._epochs.get(device.gateway, 0),
                    "generation": self._generations.get(device.id, 0),
                    "capability_generation": self._cap_generations.get(key, 0),
                    # The approved identity at dispatch, not the last accepted report (S2-08):
                    # a device without earlier trusted values must still be verifiable.
                    "profile_revision": self.reliability_profiles.get(key),
                    "ingress_baseline": ingress_seq,
                    "explicit_boundary": explicit,
                }
            )

        start()
        token = dispatch_boundary.set(lambda seq=None: start(True, seq))
        gate = transmission_gate.set(
            lambda: self._may_transmit(record, device, gateway, cap_generation)
        )
        try:
            return await gateway.send(device, record.capability, record.value, record.id)
        finally:
            transmission_gate.reset(gate)
            dispatch_boundary.reset(token)

    async def _succeed(
        self, record: CommandRecord, value: CommandValue, method: Verification
    ) -> None:
        pending = self._pending.get((record.device_id, record.capability))
        if (
            record.status not in IN_FLIGHT
            or pending is None
            or pending.deadline is None
            or self._mono() >= pending.deadline
        ):
            return
        self._candidates.pop((record.device_id, record.capability), None)
        record.verified_value = value
        record.verification = method
        self._release(record)
        event = self._verified.pop(record.id, None)
        await self._finish(record, CommandStatus.SUCCEEDED)
        if event:
            event.set()

    async def _await_verification(self, record: CommandRecord) -> None:
        event = self._verified.get(record.id)
        if event is None:
            return
        try:
            pending = self._pending.get((record.device_id, record.capability))
            deadline = pending.deadline if pending is not None else None
            await asyncio.wait_for(event.wait(), max(0, (deadline or self._mono()) - self._mono()))
        except TimeoutError:
            self._verified.pop(record.id, None)
            if record.status is CommandStatus.DISPATCHED:
                self._release(record)
                await self._finish(
                    record,
                    CommandStatus.TIMED_OUT,
                    reasons=[
                        *record.reasons,
                        Reason(
                            code="NOT_VERIFIED",
                            message="Thiết bị chưa báo trạng thái khớp lệnh trong thời gian chờ.",
                        ),
                    ],
                )

    def _release(self, record: CommandRecord) -> None:
        key = (record.device_id, record.capability)
        pending = self._pending.get(key)
        if pending is not None and pending.command_id == record.id:
            del self._pending[key]

    async def _expire_if_due(self, record: CommandRecord) -> None:
        """Expire through a conditional durable write (F4); runtime follows the durable winner.

        Order: guard, conditional write of an EXPIRED copy, then the runtime transition. While
        the write runs the runtime record still says AWAITING_CONFIRMATION, but the guard keeps
        a confirmation from claiming it. A storage error (not a refusal) still expires the
        command in runtime: the claim is conditional on the expiry instant, so the durable row
        can no longer be approved, and the outcome is remembered as unsaved.
        """
        if not (
            record.status is CommandStatus.AWAITING_CONFIRMATION
            and record.confirmation_expires_at is not None
            and self._clock() >= record.confirmation_expires_at
        ):
            return
        if record.id in self._deciding:
            return  # a claim or another expiry is deciding this command
        self._deciding.add(record.id)
        now = self._clock()
        reasons = [Reason(code="CONFIRMATION_EXPIRED", message="Hết hạn xác nhận.")]
        expired = record.model_copy(deep=True)
        expired.status = CommandStatus.EXPIRED
        expired.reasons = list(reasons)
        expired.updated_at = expired.completed_at = now
        try:
            write = asyncio.ensure_future(
                self.store.save(expired, expected=CommandStatus.AWAITING_CONFIRMATION)
            )
        except BaseException:
            self._deciding.discard(record.id)
            raise
        try:
            await asyncio.shield(write)
        except asyncio.CancelledError:
            write.add_done_callback(
                functools.partial(self._settle_cancelled_expiry, record, reasons, now)
            )
            raise
        except Exception:
            pass  # settled below from the finished write
        try:
            if self._settle_expiry(record, reasons, now, write):
                await self._audit_terminal(record)
        finally:
            self._deciding.discard(record.id)

    def _settle_expiry(
        self,
        record: CommandRecord,
        reasons: list[Reason],
        now: datetime,
        write: "asyncio.Future[None]",
    ) -> bool:
        """Apply the finished expiry write to runtime state. True when the command expired."""
        exc = None if write.cancelled() else write.exception()
        if isinstance(exc, StaleRecordError):
            self._defer_to_durable(record)
            return False
        saved = exc is None and not write.cancelled()
        if not saved:
            logger.error("COMMAND_EXPIRY_NOT_PERSISTED command=%s", record.id)
        self._mark_terminal(record, CommandStatus.EXPIRED, reasons, now)
        self._note_save(record, saved=saved)
        return True

    def _settle_cancelled_expiry(
        self,
        record: CommandRecord,
        reasons: list[Reason],
        now: datetime,
        write: "asyncio.Future[None]",
    ) -> None:
        try:
            if self._settle_expiry(record, reasons, now, write):
                self._track(asyncio.ensure_future(self._audit_terminal(record)))
        finally:
            self._deciding.discard(record.id)

    def _defer_to_durable(self, record: CommandRecord) -> None:
        """A conditional write lost: the durable row was decided by another path. Runtime
        stops claiming anything about the command and the projection is rebuilt from runtime
        state (stream reset) instead of showing an outcome nobody produced here."""
        logger.error("COMMAND_TRANSITION_LOST command=%s", record.id)
        if self._active.get(record.id) is record:
            del self._active[record.id]
        self._command_revisions[record.home_id] = self._command_revisions.get(record.home_id, 0) + 1
        self._capture_failed(record.home_id)

    def _mark_terminal(
        self,
        record: CommandRecord,
        status: CommandStatus,
        reasons: list[Reason] | None,
        now: datetime,
    ) -> None:
        """Synchronous part of a terminal transition: mutate, leave the active set, capture."""
        record.status = status
        if reasons is not None:
            record.reasons = reasons
        record.updated_at = record.completed_at = now
        self._active.pop(record.id, None)
        self._capture_command(record)
        if record.device_id in self.devices:
            self._capture_device(self.devices[record.device_id])

    async def _finish(
        self, record: CommandRecord, status: CommandStatus, reasons: list[Reason] | None = None
    ) -> None:
        # Mutate synchronously first so concurrent coroutines see the final status at once.
        self._mark_terminal(record, status, reasons, self._clock())
        # S2-09 F26: a terminal command never keeps its capability reservation or a waiter.
        self._release(record)
        self._abandoned.discard(record.id)
        waiter = self._verified.pop(record.id, None)
        if waiter is not None:
            waiter.set()
        await self._save_after_side_effect(record)
        await self._audit_terminal(record)

    async def _audit_terminal(self, record: CommandRecord) -> None:
        await self._audit(
            record,
            f"command.{record.status.value}",
            reasons=[r.code for r in record.reasons],
            verification=record.verification.value if record.verification else None,
        )

    async def _save_after_side_effect(self, record: CommandRecord) -> None:
        """Best-effort persistence for transitions that do not gate a side effect."""
        try:
            await self.store.save(record)
        except StaleRecordError:
            # The durable row is terminal with another status and stays authoritative; this
            # is not a storage outage, so it does not raise STORAGE_DEGRADED.
            logger.error(
                "COMMAND_WRITE_REFUSED_STALE command=%s status=%s", record.id, record.status.value
            )
            self._unsaved.pop(record.id, None)
            self._refresh_storage_health(record.home_id)
            return
        except Exception:
            logger.exception(
                "could not persist command %s (status=%s); outcome kept in memory",
                record.id,
                record.status.value,
            )
            self._note_save(record, saved=False)
            return
        self._note_save(record, saved=True)

    def _note_save(self, record: CommandRecord, *, saved: bool) -> None:
        """Track unsaved outcomes and derive STORAGE_DEGRADED from them (F6)."""
        if saved:
            if self._unsaved.get(record.id) is not None:
                del self._unsaved[record.id]
        else:
            self._remember_unsaved(record)
        self._refresh_storage_health(record.home_id)

    def _refresh_storage_health(self, home_id: str) -> None:
        degraded = home_id in self._unsaved_overflow or any(
            r.home_id == home_id for r in self._unsaved.values()
        )
        self._capture_storage(home_id, degraded)

    def _remember_unsaved(self, record: CommandRecord) -> None:
        if record.id not in self._unsaved and len(self._unsaved) >= UNSAVED_LIMIT:
            # Cannot remember more: a later durable read for this home is no longer safe.
            self._unsaved_overflow.add(record.home_id)
            return
        self._unsaved[record.id] = record

    async def _audit(self, record: CommandRecord, action: str, **detail: object) -> bool:
        actor_id = detail.pop("actor_id", record.actor_id)
        return await self._append_audit(
            AuditEventIn(
                at=self._clock(),
                home_id=record.home_id,
                actor_id=str(actor_id),
                origin=record.origin.value,
                action=action,
                device_id=record.device_id,
                command_id=record.id,
                detail={k: v for k, v in detail.items() if v is not None},
            )
        )

    async def record_operator_event(
        self, home_ids: Iterable[str], action: str, detail: dict[str, object]
    ) -> bool:
        """Sanitized process-level event (for example a profile reload), written once per home.
        ``detail`` carries fixed codes and counts only; never file content or credentials."""
        ok = True
        at = self._clock()
        for home_id in home_ids:
            ok = (
                await self._append_audit(
                    AuditEventIn(
                        at=at,
                        home_id=home_id,
                        actor_id="operator-process",
                        origin="operator",
                        action=action,
                        detail=detail,
                    )
                )
                and ok
            )
        return ok

    async def _append_audit(self, event: AuditEventIn) -> bool:
        try:
            await self.store.append_audit(event)
        except Exception:
            # Never let an audit write failure break control or verification; make it loud.
            logger.exception(
                "AUDIT WRITE FAILED action=%s command=%s", event.action, event.command_id
            )
            return False
        return True

    async def _audit_raw(
        self,
        actor: Actor,
        action: str,
        device_id: str,
        command_id: str | None,
        detail: dict[str, object],
    ) -> None:
        await self._append_audit(
            AuditEventIn(
                at=self._clock(),
                home_id=actor.home_id,
                actor_id=actor.user_id,
                origin=actor.origin.value,
                action=action,
                device_id=device_id,
                command_id=command_id,
                detail=detail,
            )
        )

    async def audit_plan(self, actor: Actor, action: str, detail: dict[str, object]) -> None:
        """Audit a plan event (approval, run progress). Like scenes, a plan can touch several
        devices, so each step links its command by ID instead of naming one device here."""
        await self._append_audit(
            AuditEventIn(
                at=self._clock(),
                home_id=actor.home_id,
                actor_id=actor.user_id,
                origin=actor.origin.value,
                action=action,
                detail=detail,
            )
        )

    async def audit_preference(self, actor: Actor, action: str, detail: dict[str, object]) -> None:
        """Audit a personal-preference event (ADR 0017, D9). The detail names the preference key,
        its version and the consent text version. It never carries the value."""
        await self._append_audit(
            AuditEventIn(
                at=self._clock(),
                home_id=actor.home_id,
                actor_id=actor.user_id,
                origin=actor.origin.value,
                action=action,
                detail=detail,
            )
        )

    async def audit_scene(self, actor: Actor, action: str, detail: dict[str, object]) -> None:
        """Audit a scene event (definition change or run progress). It names no device, because
        a scene touches several; the run's steps link each command by its own ID."""
        await self._append_audit(
            AuditEventIn(
                at=self._clock(),
                home_id=actor.home_id,
                actor_id=actor.user_id,
                origin=actor.origin.value,
                action=action,
                detail=detail,
            )
        )


# Device view statuses whose value is trusted and current enough to compare after a restart.
_TRUSTED_CURRENT = frozenset({DisplayStatus.SIMULATED, DisplayStatus.CONFIRMED})


def _gateway_alert(gateway_id: str, at: datetime, *, active: bool) -> AlertSummary:
    return make_alert("GATEWAY_OFFLINE", at.astimezone(UTC), (gateway_id,), active=active)


def _storage_alert(at: datetime, *, active: bool) -> AlertSummary:
    return AlertSummary(
        id="storage-degraded",
        code="STORAGE_DEGRADED",
        severity="critical",
        state="active" if active else "resolved",
        occurred_at=at.astimezone(UTC),
    )


ADMISSION_MESSAGES: Mapping[str, str] = {
    "CAPABILITY_NOT_SUPPORTED": "Thiết bị không hỗ trợ chức năng này; lệnh chưa được gửi.",
    "CAPABILITY_READ_ONLY": "Chức năng này chỉ đọc; lệnh chưa được gửi.",
    "PROFILE_NOT_APPROVED": "Thiết bị chưa có hồ sơ độ tin cậy được phê duyệt; lệnh chưa được gửi.",
    "ASSUMED_STATE": "Thiết bị báo trạng thái giả định; lệnh chưa được gửi.",
    "STATE_CONFLICTED": "Trạng thái thiết bị mâu thuẫn; lệnh chưa được gửi.",
    "GATEWAY_NOT_SYNCHRONIZED": "Gateway chưa đồng bộ xong; lệnh chưa được gửi.",
}
_ADMISSION_FALLBACK = "Thiết bị chưa đủ điều kiện điều khiển; lệnh chưa được gửi."


def _refusal(code: str) -> Reason:
    return Reason(code=code, message=ADMISSION_MESSAGES.get(code, _ADMISSION_FALLBACK))


def _gateway_refusal(exc: GatewayError) -> str:
    """Fixed, safe text for a gateway refusal. Raw gateway text is never shown."""
    return str(exc) if str(exc) in SAFE_GATEWAY_CODES else "Gateway từ chối lệnh."


SAFE_GATEWAY_CODES = frozenset({"HA_NOT_READY", "HA_SERVICE_REJECTED", "HA_MAPPING_REJECTED"})


MAX_RECONCILE_ATTEMPTS = 6
_NOT_SENT = "Lệnh chưa được gửi tới thiết bị."


def _busy(device: Device) -> Reason:
    return Reason(code="DEVICE_BUSY", message=f"{device.name} đang chờ xác nhận một lệnh khác.")


def _public_json(data: dict) -> str:
    def encode(value):
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(UTC).isoformat()
        raise TypeError("unsupported public value")

    return json.dumps(data, default=encode)
