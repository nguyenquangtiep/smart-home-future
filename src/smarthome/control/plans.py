"""Plan approval and execution (P0-15B).

An LLM plan (P0-15A) becomes a stored ``StoredPlan`` only after the deterministic checks passed.
A person then approves that exact plan, and only the creator may approve it. Execution is a
sequence of ordinary commands through ``ControlService``. The model never reaches a gateway, and
the approval is bound to a digest of the stored steps, so a changed or replayed plan is refused.

Rules enforced here, in order:
- only the creator can approve, reject or run a plan; a plan is valid only until it expires;
- approval must present the digest of the stored steps;
- a plan with a sensitive step needs an owner to approve it, and each such command still needs
  the owner's confirmation at execution time (the policy engine decides, not this module);
- running claims the plan once (approved -> executing), so a second request cannot run it again;
- immediately before running, the digest and every step are checked again; any denial blocks the
  whole plan before the first command is sent;
- steps run one after another and the run stops at the first step that is not verified;
- an owner running their own plan may confirm its sensitive steps explicitly
  (``confirm_sensitive``, V5.0.3). Each such step is still submitted as an ordinary command, waits
  for confirmation, and is then confirmed through ``ControlService.confirm`` with every check of
  the approval centre (live owner role, single-use claim, expiry, policy re-run). Members cannot
  use it. A demo owner may, for their own visitor's plan, exactly like a private owner (V5.0.4).
"""

import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from smarthome.control.commands import TERMINAL, CommandStatus
from smarthome.control.execution import (
    CommandPreconditionError,
    ConfirmationError,
    ControlService,
    IdempotencyConflictError,
    NotFoundError,
    StoreUnavailableError,
)
from smarthome.control.policy import Actor, CommandRequest, Outcome, binding_of, evaluate
from smarthome.control.preferences import (
    PREFERENCE_CHANGED,
    AppliedPreference,
    PreferenceReader,
    is_stale,
)
from smarthome.domain.capabilities import CapabilityKind, CommandValue, Role
from smarthome.domain.models import Device
from smarthome.domain.relative import TRUSTED_BASE, base_changed
from smarthome.domain.satisfaction import requested_state_holds
from smarthome.domain.state import DeviceView

PLAN_TTL = timedelta(minutes=10)
MAX_STEPS = 8
# Longer than the verification window of any device profile, as in scenes (P0-14).
STEP_WAIT_S = 15.0


class PlanError(Exception):
    """A refused plan operation. ``code`` is machine-readable; ``http_status`` maps it to HTTP."""

    def __init__(self, code: str, message: str, http_status: int) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def not_found() -> PlanError:
    return PlanError("NOT_FOUND", "không tìm thấy kế hoạch", 404)


def not_owner() -> PlanError:
    return PlanError(
        "PLAN_NOT_OWNER", "chỉ người tạo kế hoạch mới được thao tác với kế hoạch này", 403
    )


def owner_required() -> PlanError:
    return PlanError("OWNER_REQUIRED", "kế hoạch có thao tác nhạy cảm cần chủ nhà duyệt", 403)


def forbidden_role() -> PlanError:
    return PlanError("FORBIDDEN_ROLE", "cần quyền thành viên để thao tác với kế hoạch", 403)


def expired() -> PlanError:
    return PlanError("PLAN_EXPIRED", "kế hoạch đã hết hạn; hãy lập kế hoạch mới", 409)


def modified() -> PlanError:
    return PlanError("PLAN_MODIFIED", "kế hoạch đã thay đổi so với bản đã duyệt", 409)


def not_pending() -> PlanError:
    return PlanError("PLAN_NOT_PENDING", "kế hoạch không ở trạng thái chờ duyệt", 409)


def awaiting_replacement() -> PlanError:
    return PlanError(
        "PLAN_AWAITING_REPLACEMENT",
        "kế hoạch đang chờ bổ sung thông tin để thay thế; không được duyệt hay chạy",
        409,
    )


def not_approved() -> PlanError:
    return PlanError("PLAN_NOT_APPROVED", "kế hoạch chưa được duyệt", 409)


def already_executed() -> PlanError:
    return PlanError("PLAN_ALREADY_EXECUTED", "kế hoạch đã được chạy; không chạy lại", 409)


def in_progress() -> PlanError:
    return PlanError("PLAN_IN_PROGRESS", "kế hoạch đang chạy", 409)


def withdrawn() -> PlanError:
    return PlanError("PLAN_WITHDRAWN", "kế hoạch đã bị hủy; không được duyệt hay chạy", 409)


def replaces_self() -> PlanError:
    return PlanError("PLAN_REPLACES_SELF", "kế hoạch không thể thay thế chính nó", 422)


class PlanStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"  # approved, not yet started; expires if not started in time
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"  # every step verified or already in the requested state
    STOPPED = "stopped"  # a step was not verified or needs confirmation; later steps not run
    BLOCKED = "blocked"  # rechecked just before running: nothing was sent
    REJECTED = "rejected"
    EXPIRED = "expired"
    INTERRUPTED = "interrupted"  # backend restarted mid-run; the in-flight step is unknown
    # ADR 0016, 19: the person asked to change this pending plan but the correction is incomplete.
    # Kept unchanged and non-executable until a replacement supersedes it, it is cancelled or it
    # expires. Its content, digest and expiry are not modified.
    AWAITING_REPLACEMENT = "awaiting_replacement"


class StepState(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"  # a command was sent and verified
    # The device already held the requested state when the step was reached on trustworthy data:
    # nothing was sent. Reported separately from SUCCEEDED, so it is never counted as verified.
    ALREADY_SATISFIED = "already_satisfied"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    STOPPED = "stopped"
    NOT_RUN = "not_run"


# Steps that let the plan continue and count towards plan success.
PASSED_STEP_STATES = frozenset({StepState.SUCCEEDED, StepState.ALREADY_SATISFIED})


class PlanStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    device_id: str = Field(min_length=1)
    device_name: str  # snapshot at planning time, so the record stays readable after renames
    capability: CapabilityKind
    value: CommandValue
    # Owner-approval gate: a member cannot approve a plan while this is true (ADR 0015, 19).
    needs_confirmation: bool = False
    # The device policy asked for confirmation of this step at planning time (lock, door, ...).
    # Only this flag opens the second, step-level confirmation in the browser.
    policy_confirmation: bool = False
    # Relative change provenance (ADR 0016, 15). Stored so the digest covers the base the value was
    # calculated from; checked again before every run (``RELATIVE_BASE_CHANGED``).
    relative_base: float | None = None
    relative_operation: str | None = None
    relative_delta: float | None = None
    relative_unit: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _legacy_policy_provenance(cls, data: object) -> object:
        """Rows stored before the split have no ``policy_confirmation`` (ADR 0015, 19.5).

        A row that never needed confirmation was allowed by policy, so ``False`` is exact for it.
        A row that needed confirmation may have been an inferred step only, so it keeps the
        conservative ``True``: the step-level confirmation the old system always showed. No row is
        defaulted to ``False`` without that provenance.
        """
        if isinstance(data, dict) and "policy_confirmation" not in data:
            legacy = dict(data)
            legacy["policy_confirmation"] = bool(legacy.get("needs_confirmation", False))
            return legacy
        return data


class PlanStepResult(BaseModel):
    position: int
    status: StepState = StepState.PENDING
    command_id: str | None = None
    # A policy reason code, a command status, or NOT_VERIFIED_IN_TIME.
    reason: str | None = None


MAX_PLAN_NOTES = 12
MAX_NOTE_CHARS = 240


class StoredPlan(BaseModel):
    id: str
    home_id: str
    status: PlanStatus
    created_by: str
    created_at: datetime
    expires_at: datetime
    steps: list[PlanStep]
    digest: str
    results: list[PlanStepResult] = []
    # Human-readable lines the person sees before approving: exclusions, conditions, current states
    # and warnings. They are part of the digest, so approval covers them.
    notes: list[str] = Field(default_factory=list, max_length=MAX_PLAN_NOTES)
    # Personal preferences that filled open parameters, with their versions (ADR 0017).
    applied_preferences: list[AppliedPreference] = Field(default_factory=list, max_length=8)
    approved_by: str | None = None
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    executed_at: datetime | None = None
    finished_at: datetime | None = None
    blocked_reason: str | None = None
    # SHA-256 of the demo session that created the plan (migration 0007); None for private
    # accounts and older plans. Internal: never part of an API response or the digest.
    session_binding: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def verified(self) -> int:
        return sum(1 for result in self.results if result.status is StepState.SUCCEEDED)

    @computed_field
    @property
    def total(self) -> int:
        return len(self.steps)


def session_binding(actor: Actor) -> str | None:
    """The binding stored with a plan created by a demo session: the visitor it acts for. Demo
    accounts are shared by every visitor, so the visitor, not the account, decides who may act on
    the plan."""
    return binding_of(actor)


def _step_digest(step: PlanStep) -> dict[str, object]:
    entry: dict[str, object] = {
        "device_id": step.device_id,
        "capability": step.capability.value,
        "value": step.value,
        "value_type": type(step.value).__name__,
    }
    if step.relative_base is not None:
        # Only relative steps carry this key, so digests of absolute plans stay the same.
        entry["relative"] = {
            "base": step.relative_base,
            "operation": step.relative_operation,
            "delta": step.relative_delta,
            "unit": step.relative_unit,
        }
    return entry


def _base_precondition(
    control: "ControlService", device: Device, step: PlanStep
) -> Callable[[], str | None] | None:
    """For a relative step, a check of the live base made inside the submit critical section."""
    if step.relative_base is None:
        return None
    return lambda: _relative_problem(step, control.view(device))


def _relative_problem(step: PlanStep, view: DeviceView) -> str | None:
    """Why a relative step can no longer run as approved, or None (ADR 0016, 15)."""
    reading = next((c for c in view.capabilities if c.kind == step.capability), None)
    if reading is None or reading.status not in TRUSTED_BASE:
        return "RELATIVE_BASE_UNTRUSTED"
    if isinstance(reading.value, bool) or not isinstance(reading.value, int | float):
        return "RELATIVE_BASE_UNTRUSTED"
    if base_changed(step.relative_base, reading.value):
        return "RELATIVE_BASE_CHANGED"
    return None


def plan_digest(
    plan_id: str,
    home_id: str,
    created_by: str,
    expires_at: datetime,
    steps: list[PlanStep],
    notes: list[str] | None = None,
    applied: list[AppliedPreference] | None = None,
) -> str:
    """Digest of everything an approval covers: who, where, until when, and each action.

    Expiry is normalised to UTC so the digest is the same after a database round trip. Names,
    results and timestamps of approval are not part of it: they are not what the person approves.
    """
    payload = {
        "id": plan_id,
        "home_id": home_id,
        "created_by": created_by,
        "expires_at": expires_at.astimezone(UTC).isoformat(),
        "steps": [_step_digest(step) for step in steps],
    }
    if notes:
        # ADR 0015, 13.1: exclusions, conditions and current states the person approves are bound
        # too. Without notes the payload is unchanged, so digests of earlier plans stay valid.
        payload["notes"] = list(notes)
    if applied:
        # ADR 0017, D7: the preference, its version and its value are approved with the plan.
        payload["applied_preferences"] = [
            {"preference_id": a.preference_id, "key": a.key, "value": a.value, "version": a.version}
            for a in sorted(applied, key=lambda a: a.key)
        ]
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _visible_to(actor: Actor, plan: StoredPlan) -> bool:
    """A demo visitor sees only plans of their own visitor; a plan bound to a demo visitor is
    invisible to any other session of that account. Others see every plan of their household."""
    if plan.session_binding == session_binding(actor):
        return True
    return not (actor.demo_session or plan.session_binding is not None)


class PlanStore(Protocol):
    """Persistence port for plans. Memory and PostgreSQL stores implement it."""

    async def create(self, plan: StoredPlan) -> None: ...

    async def get(self, home_id: str, plan_id: str) -> StoredPlan | None: ...

    async def save_if(self, plan: StoredPlan, expected: PlanStatus) -> bool:
        """Write ``plan`` only if the stored status is still ``expected``. This compare-and-set is
        what makes approval, the single run and each terminal transition happen once."""
        ...

    async def save_all_if(self, writes: list[tuple[StoredPlan, PlanStatus]]) -> bool:
        """Apply several compare-and-set writes as one unit: every expected status must still hold
        and every write happens, or none does. Used to replace a plan atomically."""
        ...

    async def list_live(self, home_id: str) -> list[StoredPlan]:
        """Plans of one household that still wait for approval or for their run."""
        ...

    async def interrupt_executing(self, at: datetime) -> list[str]: ...

    async def count_by_status(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> dict[str, int]:
        """Stored plans of one household created in [since, until), counted by status."""
        ...


# Plans that have not started and can still be withdrawn or approved.
LIVE_PLAN_STATUSES = frozenset({PlanStatus.PENDING_APPROVAL, PlanStatus.APPROVED})
# Plans a person can still withdraw or that expire on time: the live plans plus a held plan.
# Holding never extends or shortens a plan's life (ADR 0016, 19).
CLOSABLE_PLAN_STATUSES = LIVE_PLAN_STATUSES | {PlanStatus.AWAITING_REPLACEMENT}


def _settled(status: CommandStatus) -> bool:
    return status in TERMINAL or status is CommandStatus.AWAITING_CONFIRMATION


class PlanService:
    """Stored plans: create, approve, reject, run. Device changes go only through
    ``ControlService``."""

    def __init__(
        self,
        control: ControlService,
        store: PlanStore,
        *,
        step_wait_s: float = STEP_WAIT_S,
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
        preferences: PreferenceReader | None = None,
        preference_retention_days: int = 365,
    ) -> None:
        self._control = control
        self._store = store
        self._step_wait_s = step_wait_s
        self._new_id = new_id
        self._preferences = preferences
        self._preference_retention_days = preference_retention_days

    # ---- creation and reading ----------------------------------------------------------

    async def register(
        self,
        actor: Actor,
        plan_id: str,
        steps: list[PlanStep],
        notes: list[str] | None = None,
        applied_preferences: list[AppliedPreference] | None = None,
    ) -> StoredPlan:
        """Store a plan that passed the planning checks. Its steps, notes and preference
        provenance cannot be edited."""
        if not 1 <= len(steps) <= MAX_STEPS:
            raise PlanError("INVALID_PLAN", f"kế hoạch cần từ 1 đến {MAX_STEPS} bước", 422)
        kept = [note[:MAX_NOTE_CHARS] for note in (notes or [])][:MAX_PLAN_NOTES]
        applied = list(applied_preferences or [])
        now = self._control.now()
        expires_at = now + PLAN_TTL
        plan = StoredPlan(
            id=plan_id,
            home_id=actor.home_id,
            status=PlanStatus.PENDING_APPROVAL,
            created_by=actor.user_id,
            created_at=now,
            expires_at=expires_at,
            steps=list(steps),
            notes=kept,
            applied_preferences=applied,
            digest=plan_digest(
                plan_id, actor.home_id, actor.user_id, expires_at, list(steps), kept, applied
            ),
            results=[PlanStepResult(position=i) for i in range(1, len(steps) + 1)],
            session_binding=session_binding(actor),
        )
        await self._store.create(plan)
        await self._audit(actor, "plan.created", plan_id=plan.id, steps=len(steps))
        return plan

    async def get(self, actor: Actor, plan_id: str) -> StoredPlan:
        plan = await self._load(actor, plan_id)
        if plan.created_by != actor.user_id and actor.role is not Role.OWNER:
            raise not_owner()
        return plan

    # ---- approval ------------------------------------------------------------------------

    async def approve(
        self, actor: Actor, plan_id: str, digest: str, *, replaces_plan_id: str | None = None
    ) -> StoredPlan:
        """Approve the exact stored plan. With ``replaces_plan_id`` the person also confirms that
        this plan replaces another of their pending plans: that one is withdrawn first. Every
        check on the new plan runs before the old one is touched, so a refused approval withdraws
        nothing."""
        plan = await self._load_for_creator(actor, plan_id)
        plan = await self._expire_if_due(plan)
        if plan.status is PlanStatus.AWAITING_REPLACEMENT:
            raise awaiting_replacement()
        if plan.status is not PlanStatus.PENDING_APPROVAL:
            raise not_pending()
        if digest != plan.digest:
            raise modified()
        if await self._preference_problems(plan):
            # ADR 0017, D8: the plan is left as it is; the person must plan again and confirm.
            raise PlanError(
                PREFERENCE_CHANGED,
                "sở thích đã thay đổi sau khi lập kế hoạch; hãy lập kế hoạch lại",
                409,
            )
        if any(step.needs_confirmation for step in plan.steps) and actor.role is not Role.OWNER:
            raise owner_required()
        old: StoredPlan | None = None
        if replaces_plan_id is not None:
            if replaces_plan_id == plan_id:
                raise replaces_self()
            old = await self._close_if_due(await self._load_for_creator(actor, replaces_plan_id))
            if old.status is PlanStatus.EXECUTING:
                raise in_progress()
            if old.status not in LIVE_PLAN_STATUSES:
                raise not_pending()
        now = self._control.now()
        approved = plan.model_copy(
            update={"status": PlanStatus.APPROVED, "approved_by": actor.user_id, "approved_at": now}
        )
        if old is None:
            if not await self._store.save_if(approved, PlanStatus.PENDING_APPROVAL):
                raise await self._conflict(actor, plan.id, running=False)
        else:
            # One unit: the old plan is withdrawn only if the new one is approved in the same
            # transaction, and the new one is approved only if the old one is withdrawn. Each
            # write keeps its expected status, so a concurrent change to either plan fails both.
            withdrawn = old.model_copy(update={"status": PlanStatus.REJECTED, "rejected_at": now})
            writes = [(withdrawn, old.status), (approved, PlanStatus.PENDING_APPROVAL)]
            if not await self._store.save_all_if(writes):
                raise await self._replacement_conflict(actor, old.id, plan.id)
            await self._audit(actor, "plan.superseded", plan_id=old.id, replaced_by=plan.id)
        await self._audit(actor, "plan.approved", plan_id=plan.id, steps=len(plan.steps))
        if plan.applied_preferences and self._preferences is not None:
            # Approval is a meaningful user action, so it renews retention (ADR 0017, D11).
            await self._preferences.renew(
                actor.home_id,
                plan.created_by,
                [a.key for a in plan.applied_preferences],
                now,
                self._preference_retention_days,
            )
        return approved

    async def _replacement_conflict(self, actor: Actor, old_id: str, new_id: str) -> PlanError:
        """Why a replacement was not made, from the statuses the store holds now."""
        current_old = await self._store.get(actor.home_id, old_id)
        if current_old is not None and current_old.status is PlanStatus.EXECUTING:
            return in_progress()
        if current_old is None or current_old.status not in LIVE_PLAN_STATUSES:
            return not_pending()
        return await self._conflict(actor, new_id, running=False)

    async def list_for_actor(self, actor: Actor) -> list[StoredPlan]:
        """The plans this person can still act on, for restoring them after a page reload. Scoped
        exactly like ``get``: the creator only, the same household, and the same demo visitor."""
        if actor.role is Role.GUEST:
            raise forbidden_role()
        visible: list[StoredPlan] = []
        for plan in await self._store.list_live(actor.home_id):
            if plan.created_by != actor.user_id or not _visible_to(actor, plan):
                continue
            plan = await self._close_if_due(plan)
            if plan.status in CLOSABLE_PLAN_STATUSES:
                visible.append(plan)
        return visible

    async def hold(self, actor: Actor, plan_id: str) -> StoredPlan:
        """Move a pending plan to awaiting_replacement (ADR 0016, 19). Compare-and-set on
        pending_approval, so a concurrent approval or run wins or loses once. Nothing is sent."""
        plan = await self._load_for_creator(actor, plan_id)
        plan = await self._expire_if_due(plan)
        if plan.status is PlanStatus.AWAITING_REPLACEMENT:
            return plan
        if plan.status is not PlanStatus.PENDING_APPROVAL:
            raise not_pending()
        held = plan.model_copy(update={"status": PlanStatus.AWAITING_REPLACEMENT})
        if not await self._store.save_if(held, PlanStatus.PENDING_APPROVAL):
            raise await self._conflict(actor, plan.id, running=False)
        await self._audit(actor, "plan.held", plan_id=plan.id)
        return held

    async def reject(self, actor: Actor, plan_id: str) -> StoredPlan:
        """Withdraw a plan that has not started: pending approval, or approved but not yet run.
        A withdrawn plan can never be approved or run. A running plan cannot be withdrawn, and
        withdrawing does not undo commands that were already sent."""
        plan = await self._load_for_creator(actor, plan_id)
        return await self._withdraw(actor, plan, "plan.rejected")

    async def _withdraw(self, actor: Actor, plan: StoredPlan, action: str) -> StoredPlan:
        plan = await self._expire_if_due(plan)
        if plan.status is PlanStatus.EXECUTING:
            raise in_progress()
        if plan.status not in CLOSABLE_PLAN_STATUSES:
            raise not_pending()
        rejected = plan.model_copy(
            update={"status": PlanStatus.REJECTED, "rejected_at": self._control.now()}
        )
        # Compare-and-set on the status just read: a concurrent approval or run wins or loses once.
        if not await self._store.save_if(rejected, plan.status):
            raise await self._conflict(actor, plan.id, running=False)
        await self._audit(actor, action, plan_id=plan.id)
        return rejected

    # ---- execution -----------------------------------------------------------------------

    async def execute(
        self, actor: Actor, plan_id: str, *, confirm_sensitive: bool = False
    ) -> StoredPlan:
        plan = await self._load_for_creator(actor, plan_id)
        if plan.status is PlanStatus.EXECUTING:
            raise in_progress()
        if plan.status is PlanStatus.REJECTED:
            raise withdrawn()
        if plan.status in (
            PlanStatus.SUCCEEDED,
            PlanStatus.STOPPED,
            PlanStatus.BLOCKED,
            PlanStatus.INTERRUPTED,
        ):
            raise already_executed()
        if plan.status is not PlanStatus.APPROVED:
            raise not_approved()
        plan = await self._expire_if_due(plan)
        if plan.approved_by != actor.user_id:
            raise not_owner()
        if confirm_sensitive and actor.role is not Role.OWNER:
            # Only an owner can confirm; a member's plan is never confirmed on their behalf.
            raise owner_required()

        # Claim the plan once. Only one request can move approved -> executing.
        running = plan.model_copy(
            update={"status": PlanStatus.EXECUTING, "executed_at": self._control.now()}
        )
        if not await self._store.save_if(running, PlanStatus.APPROVED):
            # Lost a race: another request claimed the run, or the plan was withdrawn meanwhile.
            raise await self._conflict(actor, plan.id, running=True)
        await self._audit(actor, "plan.execution.started", plan_id=plan.id, steps=len(plan.steps))
        try:
            return await self._run_checked(actor, running, confirm_sensitive)
        except Exception:
            # An unexpected failure must not leave the plan locked as executing forever.
            await self._finish(actor, running, PlanStatus.INTERRUPTED)
            raise

    async def recover(self) -> list[str]:
        """Startup: plans still executing were cut off by a restart. The in-flight step is
        unknown, so they are closed as interrupted and never resumed or resent."""
        return await self._store.interrupt_executing(self._control.now())

    # ---- internals -----------------------------------------------------------------------

    async def _run_checked(
        self, actor: Actor, plan: StoredPlan, confirm_sensitive: bool = False
    ) -> StoredPlan:
        problems = self._recheck(actor, plan)
        problems += await self._preference_problems(plan)
        if problems:
            # Nothing has been sent yet: the whole plan is blocked, not partly run.
            for result in plan.results:
                result.status = StepState.NOT_RUN
            blocked = plan.model_copy(update={"blocked_reason": ",".join(problems)})
            await self._finish(actor, blocked, PlanStatus.BLOCKED)
            if "PLAN_MODIFIED" in problems:
                raise modified()
            return blocked

        for index in range(len(plan.steps)):
            state = await self._run_step(actor, plan, index, confirm_sensitive)
            if not await self._store.save_if(plan, PlanStatus.EXECUTING):
                # The stored record was closed elsewhere (for example by a restart): run no more.
                return plan
            if state not in PASSED_STEP_STATES:
                break
        for result in plan.results:
            if result.status is StepState.PENDING:
                result.status = StepState.NOT_RUN
        succeeded = all(result.status in PASSED_STEP_STATES for result in plan.results)
        await self._finish(actor, plan, PlanStatus.SUCCEEDED if succeeded else PlanStatus.STOPPED)
        return plan

    async def _preference_problems(self, plan: StoredPlan) -> list[str]:
        """A plan that used a preference runs only while that preference is unchanged (ADR 0017,
        D8). Without a preference store the plan fails closed."""
        if not plan.applied_preferences:
            return []
        if self._preferences is None:
            return [PREFERENCE_CHANGED]
        now = self._control.now()
        for applied in plan.applied_preferences:
            current = await self._preferences.get(plan.home_id, plan.created_by, applied.key)
            if is_stale(applied, current, now):
                return [PREFERENCE_CHANGED]
        return []

    def _recheck(self, actor: Actor, plan: StoredPlan) -> list[str]:
        """Digest and policy checks against the current home, immediately before running."""
        expected = plan_digest(
            plan.id,
            plan.home_id,
            plan.created_by,
            plan.expires_at,
            plan.steps,
            plan.notes,
            plan.applied_preferences,
        )
        if expected != plan.digest:
            return ["PLAN_MODIFIED"]
        problems: list[str] = []
        for step in plan.steps:
            try:
                device = self._control.device_in_home(actor.home_id, step.device_id)
            except NotFoundError:
                problems.append("DEVICE_NOT_FOUND")
                continue
            request = CommandRequest(
                device_id=step.device_id, capability=step.capability, value=step.value
            )
            view = self._control.view(device)
            decision = evaluate(actor, device, request, view)
            if decision.outcome is Outcome.DENY and decision.reasons:
                problems.append(decision.reasons[0].code)
            if step.relative_base is not None:
                # The base is read again now: an obsolete relative change never runs, and the
                # target is never recalculated silently (ADR 0016, 15).
                problem = _relative_problem(step, view)
                if problem is not None:
                    problems.append(problem)
        return problems

    async def _run_step(
        self, actor: Actor, plan: StoredPlan, index: int, confirm_sensitive: bool = False
    ) -> StepState:
        step = plan.steps[index]
        result = plan.results[index]
        request = CommandRequest(
            device_id=step.device_id, capability=step.capability, value=step.value
        )
        try:
            # Checked again just before dispatch: the state may have changed since approval.
            device = self._control.device_in_home(actor.home_id, step.device_id)
            if requested_state_holds(self._control.view(device), step.capability, step.value):
                result.status = StepState.ALREADY_SATISFIED
                result.reason = "ALREADY_SATISFIED"
                await self._audit(
                    actor, "plan.step.already_satisfied", plan_id=plan.id, position=result.position
                )
                return result.status
            submitted = await self._control.submit_command(
                actor,
                request,
                idempotency_key=f"plan:{plan.id}:{result.position}",
                precondition=_base_precondition(self._control, device, step),
                reuse_pending=False,  # a plan step is its own scheduled action (M-02)
            )
        except NotFoundError:
            return self._stop(result, "DEVICE_NOT_FOUND")
        except (IdempotencyConflictError, StoreUnavailableError, CommandPreconditionError) as exc:
            return self._stop(result, exc.code)
        record = submitted.record
        result.command_id = record.id
        self_confirmed = False
        if confirm_sensitive and record.status is CommandStatus.AWAITING_CONFIRMATION:
            # The owner accepted the dialog for this plan. Confirm through the same path as the
            # approval centre; any refusal stops the run with nothing sent for this step.
            try:
                record = await self._control.confirm(actor, record.id, True)
            except (ConfirmationError, StoreUnavailableError) as exc:
                return self._stop(result, exc.code)
            self_confirmed = True
        if not _settled(record.status):
            record = await self._control.wait_until_terminal(record.id, self._step_wait_s)
        await self._audit(
            actor,
            "plan.step.finished",
            plan_id=plan.id,
            position=result.position,
            command_id=record.id,
            command_status=record.status.value,
            self_confirmed=self_confirmed,
        )
        if record.status is CommandStatus.SUCCEEDED:
            result.status = StepState.SUCCEEDED
            return result.status
        if record.status is CommandStatus.AWAITING_CONFIRMATION:
            result.status = StepState.AWAITING_CONFIRMATION
            result.reason = "CONFIRMATION_REQUIRED"
            return result.status
        if record.status in TERMINAL:
            return self._stop(
                result, record.reasons[0].code if record.reasons else record.status.value
            )
        return self._stop(result, "NOT_VERIFIED_IN_TIME")

    @staticmethod
    def _stop(result: PlanStepResult, reason: str) -> StepState:
        result.status = StepState.STOPPED
        result.reason = reason
        return result.status

    async def _finish(self, actor: Actor, plan: StoredPlan, status: PlanStatus) -> None:
        final = plan.model_copy(update={"status": status, "finished_at": self._control.now()})
        plan.status = status
        plan.finished_at = final.finished_at
        if not await self._store.save_if(final, PlanStatus.EXECUTING):
            # The stored row is no longer executing (for example it was interrupted by a restart).
            return
        await self._audit(
            actor,
            "plan.execution.finished",
            plan_id=plan.id,
            status=status.value,
            verified=sum(1 for r in plan.results if r.status is StepState.SUCCEEDED),
            total=len(plan.steps),
        )

    async def _load(self, actor: Actor, plan_id: str) -> StoredPlan:
        if actor.role is Role.GUEST:
            raise forbidden_role()
        plan = await self._store.get(actor.home_id, plan_id)
        if plan is None or not _visible_to(actor, plan):
            raise not_found()
        return plan

    async def _load_for_creator(self, actor: Actor, plan_id: str) -> StoredPlan:
        plan = await self._load(actor, plan_id)
        if plan.created_by != actor.user_id:
            raise not_owner()
        return plan

    async def _expire_if_due(self, plan: StoredPlan) -> StoredPlan:
        """An approval or run must happen before the plan expires. Expiry is recorded, not just
        checked, so the plan cannot become runnable again."""
        if await self._close_if_due(plan) is not plan:
            raise expired()
        return plan

    async def _close_if_due(self, plan: StoredPlan) -> StoredPlan:
        """Records expiry of a live plan whose time has passed. Returns the plan itself when it is
        not due, so callers can tell whether anything was closed."""
        if plan.status not in CLOSABLE_PLAN_STATUSES or self._control.now() < plan.expires_at:
            return plan
        expired_plan = plan.model_copy(update={"status": PlanStatus.EXPIRED})
        await self._store.save_if(expired_plan, plan.status)
        return expired_plan

    async def _conflict(self, actor: Actor, plan_id: str, *, running: bool) -> PlanError:
        """The error for a lost compare-and-set, from the status the store holds now."""
        current = await self._store.get(actor.home_id, plan_id)
        if current is None:
            return not_found()
        if current.status is PlanStatus.EXECUTING:
            return in_progress()
        if current.status is PlanStatus.REJECTED:
            return withdrawn()
        if current.status is PlanStatus.EXPIRED:
            return expired()
        if running and current.status in (
            PlanStatus.SUCCEEDED,
            PlanStatus.STOPPED,
            PlanStatus.BLOCKED,
            PlanStatus.INTERRUPTED,
        ):
            return already_executed()
        return not_approved() if running else not_pending()

    async def _audit(self, actor: Actor, action: str, **detail: object) -> None:
        await self._control.audit_plan(actor, action, detail)
