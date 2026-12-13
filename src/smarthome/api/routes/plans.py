"""Plan endpoints (P0-15A planning, P0-15B approval and execution). Scoped to one home.

Creating a plan only checks it and stores it for approval; nothing runs. The creator approves the
exact stored plan by echoing its digest, then runs it (the client shows both as one "Xác nhận và
thực hiện" action and runs only after the approval succeeded). Each command still passes the normal
policy, and sensitive commands still need the owner's confirmation: an owner may give it for their
own plan with ``confirm_sensitive`` after an explicit dialog (V5.0.3).

Planning may carry the earlier turns of the conversation (``history``), bounded in count and size,
and the structured context of the previous reply (``context`` with its ``context_token``). The
context is signed for this household and session: a context replayed from another visitor, account
or household is discarded, and a valid one is re-grounded against the current home (V5.0.3).

Simple requests are planned by the deterministic router with no provider call. Every planning
request, deterministic or not, counts against a per-minute request limit of its own
(``PLAN_RATE_LIMITED``), independent of the provider quota.

Live provider calls are reserved in the AI quota ledger first (V5.0.2, agent/quota.py); a refused
reservation answers 429 with a retry delay and no provider call is made.

Public demo sessions may plan, approve, reject and run plans only in a home the server verifies to
be simulator-only, and only for plans of their own visitor (V5.0.2, V5.0.4). A demo owner confirms
sensitive steps of its own plan exactly like a private owner; a demo member's sensitive request
waits for the owner of the same visitor in the approval centre. Demo sessions never change household
membership, simulator behaviour or passwords (``refuse_demo_session``).
"""

import hashlib
import time
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated

from anyio import from_thread
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from smarthome.agent.context import (
    EMPTY_CONTEXT,
    ContextRevisionStore,
    ContextSigner,
    ContextStatus,
    ConversationContext,
    ground,
)
from smarthome.agent.conversation import MAX_TURNS, Turn, check_history
from smarthome.agent.llm import Completion, LlmProvider
from smarthome.agent.plan import CheckedStep, PlanResult, PlanStatus
from smarthome.agent.planner import (
    CONTEXT_EXPIRED,
    CONTEXT_REGROUNDED,
    CONTEXT_REJECTED,
    CONTEXT_STALE,
    PlanOutcome,
    plan_request,
)
from smarthome.agent.quota import (
    Attempt,
    BudgetedProvider,
    QuotaExceededError,
    QuotaService,
    QuotaUnavailableError,
    RequestTooLargeError,
)
from smarthome.agent.tool_loop import ToolLoopLimits
from smarthome.api.identity import ActorDep, ControlDep, refuse_demo_session
from smarthome.api.quota_messages import quota_exceeded, quota_unavailable, request_too_large
from smarthome.api.security import client_ip
from smarthome.control.execution import ControlService
from smarthome.control.plans import LIVE_PLAN_STATUSES, PlanError, PlanStep, StoredPlan
from smarthome.control.plans import PlanStatus as StoredPlanStatus
from smarthome.control.policy import Actor
from smarthome.control.preferences import COMFORT_KEY, AppliedPreference
from smarthome.domain.capabilities import Role, role_at_least

router = APIRouter(prefix="/api/v1/homes/{home_id}/plans", tags=["plans"])


class PlanRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=500)]
    # Earlier turns of the same conversation (V5.0.3), kept by the client and bounded here. They
    # are untrusted context for the model only; the server stores and logs none of them.
    history: Annotated[list[Turn], Field(default_factory=list, max_length=MAX_TURNS)]
    # The structured context returned with the previous reply, and its signature (V5.0.3).
    context: ConversationContext | None = None
    context_token: Annotated[str | None, Field(default=None, pattern=r"^[0-9a-f]{64}$")] = None

    @field_validator("message")
    @classmethod
    def _strip_and_require_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped

    @field_validator("history")
    @classmethod
    def _bound_history(cls, value: list[Turn]) -> list[Turn]:
        return check_history(value)


class ExecuteBody(BaseModel):
    # The owner saw the self-confirmation dialog for the plan's sensitive steps and accepted it.
    # Without it a sensitive step stops the run and waits in the approval centre, as before.
    confirm_sensitive: bool = False


class OutstandingPlan(BaseModel):
    """A plan that still waits for the person, returned after a page reload. ``context`` and its
    token let a later cancellation reference exactly this plan, as a reply from planning would."""

    plan: StoredPlan
    context: ConversationContext
    context_token: str


class ApproveBody(BaseModel):
    # The digest of the plan as the client saw it. The server compares it with the stored one.
    digest: Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]
    # Set only when the person confirms that this plan replaces another pending plan of theirs.
    # The server validates the reference (creator, household, session) before withdrawing it.
    replaces_plan_id: Annotated[str | None, Field(default=None, pattern=r"^[0-9a-f]{32}$")] = None


def _require_member(actor: Actor) -> None:
    """Planning reads the household's rooms, devices and states: members and owners only."""
    if not role_at_least(actor.role, Role.MEMBER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Lập kế hoạch cần quyền thành viên."},
        )


def _allow_demo_simulator_only(actor: Actor, control: ControlService) -> None:
    """The narrow exception to the demo write ban: AI plans in a verified simulator-only home.

    ``home_is_simulator_only`` does not trust the home's flag alone: every device must be served
    by a running simulator adapter. A home with a Home Assistant gateway never qualifies.
    """
    if actor.demo_session and not control.home_is_simulator_only(actor.home_id):
        refuse_demo_session(True)


def _budgeted(
    provider: LlmProvider,
    quota: QuotaService,
    actor: Actor,
    request: Request,
    *,
    max_calls: int = 1,
) -> BudgetedProvider:
    """The provider wrapped for one request. The wrapper runs in a worker thread, so it reaches
    the async quota service through the event loop (``from_thread.run``)."""
    subject = quota.subject_for(
        demo=actor.demo_session,
        user_id=actor.user_id,
        session_id=actor.session_id,
        client_ip=client_ip(request),
    )

    def reserve(estimated_tokens: int) -> Attempt:
        return from_thread.run(quota.reserve, subject, estimated_tokens)

    def finish(attempt: Attempt, sent: bool, completion: Completion | None) -> None:
        from_thread.run(quota.finish, attempt, sent, completion)

    return BudgetedProvider(
        provider,
        reserve=reserve,
        finish=finish,
        max_prompt_chars=quota.limits.max_prompt_chars,
        max_calls=max_calls,
    )


def _stamp(
    result: PlanResult,
    signer: ContextSigner,
    actor: Actor,
    conversation_id: str,
    revision: int,
    turn: int,
) -> PlanResult:
    """Sign the reply's context with its conversation identity, revision and turn (ADR 0016, 10)."""
    stamped = signer.stamp(result.context).model_copy(
        update={"conversation_id": conversation_id, "revision": revision, "turn_id": turn}
    )
    token = signer.sign(stamped, actor.home_id, _binding(actor))
    return result.model_copy(update={"context": stamped, "context_token": token})


def _scope(actor: Actor) -> tuple[str, str]:
    return (actor.home_id, _binding(actor))


def _binding(actor: Actor) -> str:
    """What a context is bound to: the server-side session, or the user without one."""
    return f"session:{actor.session_id}" if actor.session_id else f"user:{actor.user_id}"


def _signer(request: Request) -> ContextSigner:
    # The clock is injectable (app.state.context_clock) so expiry can be tested without sleeping.
    clock = getattr(request.app.state, "context_clock", None) or time.time
    settings = request.app.state.settings
    return ContextSigner(request.app.state.quota.key, ttl_s=settings.ai_context_ttl_s, clock=clock)


def _store(request: Request) -> ContextRevisionStore:
    """The per-process revision metadata (ADR 0016, section 10), created on first use."""
    store = getattr(request.app.state, "context_store", None)
    if store is None:
        clock = getattr(request.app.state, "context_clock", None) or time.time
        store = ContextRevisionStore(request.app.state.settings.ai_context_ttl_s, clock)
        request.app.state.context_store = store
    return store


def _limit_key(kind: str, value: str) -> str:
    return hashlib.sha256(f"plan-rate|{kind}|{value}".encode()).hexdigest()[:32]


def _check_rate(actor: Actor, request: Request) -> None:
    """Planning requests per minute, deterministic or not, per user (or visitor) and network."""
    state = request.app.state
    waits = [
        state.plan_limiter.retry_after_s(_limit_key("subject", _binding(actor))),
        state.plan_network_limiter.retry_after_s(
            _limit_key("network", client_ip(request) or "unknown")
        ),
    ]
    wait = max((w for w in waits if w is not None), default=None)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "PLAN_RATE_LIMITED",
                "message": "Bạn gửi yêu cầu quá nhanh. Hãy chờ một chút rồi thử lại.",
                "retry_after_s": wait,
            },
            headers={"Retry-After": str(wait)},
        )


def _verified_context(
    body: "PlanRequest", actor: Actor, control: ControlService, request: Request
) -> tuple[ConversationContext, list[str], tuple[str, int] | None]:
    """The client's context if it was issued to this household and session, re-grounded.

    The third value is the revision this request claimed, ``(conversation_id, revision)``, or None
    when nothing was claimed. A claim can be released if the request fails before it changes state.
    """
    if body.context is None:
        return EMPTY_CONTEXT, [], None
    status = _signer(request).status(
        body.context, body.context_token, actor.home_id, _binding(actor)
    )
    if status is ContextStatus.EXPIRED:
        # A lapsed context is dropped whole: its offer and plan reference are no longer usable.
        return EMPTY_CONTEXT, [CONTEXT_EXPIRED], None
    if status is not ContextStatus.VALID:
        return EMPTY_CONTEXT, [CONTEXT_REJECTED], None
    if body.context.conversation_id is not None:
        # Single use: this request moves the conversation to the next revision, atomically. A
        # delayed, replayed or concurrent request that presents the same revision gets STALE.
        claim = _store(request).consume(
            _scope(actor), body.context.conversation_id, body.context.revision or 0
        )
        if claim is ContextStatus.STALE:
            return EMPTY_CONTEXT, [CONTEXT_STALE], None
        if claim is not ContextStatus.VALID or body.context.revision is None:
            return EMPTY_CONTEXT, [CONTEXT_REJECTED], None
        claimed = (body.context.conversation_id, body.context.revision)
    elif body.context.offer:
        # An offer exists only inside a conversation the server can track.
        return EMPTY_CONTEXT, [CONTEXT_REJECTED], None
    else:
        claimed = None
    devices = control.home_devices(actor.home_id)
    rooms = {room.id for room in control.home(actor.home_id).rooms}
    cleaned, dropped = ground(body.context, {d.id for d in devices}, rooms)
    return cleaned, [CONTEXT_REGROUNDED] if dropped else [], claimed


def _release_claim(request: Request, actor: Actor, claimed: tuple[str, int] | None) -> None:
    """Give back a revision claimed for a request that failed before planning produced anything.

    Nothing was offered, sent or withdrawn, so the same context can be presented again. The
    conversation that has since moved on is left alone (ContextRevisionStore.release)."""
    if claimed is not None:
        conversation_id, revision = claimed
        _store(request).release(_scope(actor), conversation_id, revision)


def _plan_error(exc: PlanError) -> HTTPException:
    return HTTPException(exc.http_status, detail={"code": exc.code, "message": str(exc)})


# Summaries of a cancellation. They state an outcome only after the server has acted on it.
CONFLICT_QUESTION = (
    "Kế hoạch trước vẫn đang chờ xác nhận và có thiết bị trùng với yêu cầu này. "
    "Bạn muốn thay thế kế hoạch trước, hay giữ cả hai?"
)
REPLACED_NOTE = "Kế hoạch trước đã được thay thế và sẽ không được duyệt hay chạy."
CORRECTION_UNCLEAR_QUESTION = (
    "Bạn muốn thay thế kế hoạch đang chờ không? Hãy nói rõ thiết bị và giá trị mới."
)
UNAFFECTED_QUESTION = (
    "Kế hoạch đang chờ bổ sung còn bước khác chưa được nhắc tới. Bạn muốn giữ bước đó trong kế "
    "hoạch mới không?"
)
NO_SHARED_DEVICE_NOTE = "Không thay thế kế hoạch trước: không có thiết bị trùng với yêu cầu này."
CANCEL_WITHDRAWN = "Đã hủy kế hoạch đang chờ. Kế hoạch này sẽ không được duyệt hay chạy."
CANCEL_NO_TARGET = (
    "Chưa hủy gì: cuộc trò chuyện này không liên kết với kế hoạch đang chờ nào. Muốn hủy một "
    "kế hoạch cụ thể, hãy bấm Hủy kế hoạch trên thẻ của kế hoạch đó."
)


def _clarify(result: PlanResult, question: str) -> PlanResult:
    """A reply that asks the person instead of storing a plan. Nothing becomes runnable."""
    return result.model_copy(
        update={
            "status": PlanStatus.CLARIFY,
            "can_run": False,
            "steps": [],
            "questions": [question],
            "summary": question,
            "withdrawn_plan_id": None,
        }
    )


async def _settle_pending(
    request: Request, actor: Actor, plan_ref: str | None, outcome: PlanOutcome
) -> PlanResult:
    """What a new reply does to the pending plan the person was offered (ADR 0016, 16 and 19).

    Held (awaiting_replacement, ADR 0016, 19): a declared replacement withdraws it before the new
    plan is stored; otherwise it stays held and the reply keeps the reference.
    Live, correction declared but incomplete: the plan is put on hold and the question is kept.
    Live, nothing shared: nothing to decide. Live, same values: both may stay pending. Live,
    different values, declared correction: withdrawn before the new plan is stored. Different
    values, no declaration: the intent is uncertain; ask, and store and withdraw nothing.
    """
    result = outcome.result
    if plan_ref is None:
        return result
    plans = request.app.state.plans
    try:
        old = await plans.get(actor, plan_ref)
    except PlanError:
        return result
    if old.status is StoredPlanStatus.AWAITING_REPLACEMENT:
        return await _settle_held(request, actor, old.id, outcome)
    if not result.can_run:
        if (
            outcome.holds_context_plan
            and old.status is StoredPlanStatus.PENDING_APPROVAL
            and _names_plan(old, outcome)
        ):
            return await _hold(request, actor, old, result)
        return result
    if old.status not in LIVE_PLAN_STATUSES:
        return result
    if outcome.replaces_context_plan:
        if not _replaces_plan(old, outcome):
            return _clarify(result, CORRECTION_UNCLEAR_QUESTION)
        try:
            await plans.reject(actor, old.id)
        except PlanError as exc:
            return _clarify(result, f"Chưa thay thế được kế hoạch trước: {exc}")
        return result.model_copy(
            update={"withdrawn_plan_id": old.id, "details": [*result.details, REPLACED_NOTE]}
        )
    new_values = {(step.device_id, step.capability): step.value for step in result.steps}
    shared = [step for step in old.steps if (step.device_id, step.capability) in new_values]
    if any(new_values[(s.device_id, s.capability)] != s.value for s in shared):
        return _clarify(result, CONFLICT_QUESTION)
    return result


async def _hold(request: Request, actor: Actor, old: StoredPlan, result: PlanResult) -> PlanResult:
    """Put the referenced pending plan on hold. The reply keeps the reference, so the next turn can
    complete the correction. If the hold cannot be recorded the plan stays as it was, and the
    reply says so instead of pretending it was held."""
    try:
        await request.app.state.plans.hold(actor, old.id)
    except PlanError as exc:
        return _clarify(result, f"Chưa giữ được kế hoạch đang sửa: {exc}")
    return _with_held_reference(result, old)


def _names_plan(old: StoredPlan, outcome: PlanOutcome) -> bool:
    """The correction points at the referenced plan: every corrected step is one of its steps (ADR
    0016, 20). A declaration alone is not enough, and shared devices never count. This is enough to
    hold the plan and ask, but not to withdraw it."""
    keys = {(step.device_id, str(step.capability)) for step in old.steps}
    targets = outcome.correction_targets
    return bool(targets) and targets <= keys


def _replaces_plan(old: StoredPlan, outcome: PlanOutcome) -> bool:
    """A replacement may withdraw the old plan only when the planner verified it (ADR 0016, 21):
    the values were written in the request and the steps cover the referenced plan exactly."""
    return outcome.correction_grounded and _names_plan(old, outcome)


async def _reference_keys(
    request: Request, actor: Actor, plan_ref: str | None
) -> Mapping[tuple[str, str], object]:
    """The steps of the referenced plan with their current values, when it can still be corrected
    (ADR 0016, 21). Nothing is grounded from a plan that has started, was rejected or expired."""
    if plan_ref is None:
        return {}
    try:
        old = await request.app.state.plans.get(actor, plan_ref)
    except PlanError:
        return {}
    if old.status not in (StoredPlanStatus.PENDING_APPROVAL, StoredPlanStatus.AWAITING_REPLACEMENT):
        return {}
    return {(step.device_id, str(step.capability)): step.value for step in old.steps}


async def _settle_held(
    request: Request, actor: Actor, plan_id: str, outcome: PlanOutcome
) -> PlanResult:
    """The reply while a plan is held (ADR 0016, 19 and 20). Only a declared correction that names
    a step of the held plan can supersede it, and only when every other step of the held plan is
    kept or deliberately corrected. Shared devices alone never supersede. Everything else keeps the
    plan held, so it is never restored to pending and no earlier approval is reused."""
    result = outcome.result
    old = await request.app.state.plans.get(actor, plan_id)
    if not result.can_run:
        return _with_held_reference(result, old)
    if not outcome.replaces_context_plan:
        if _shares_step(old, result):
            # Same device and capability, no grounded correction: replacement or separate request?
            return _with_held_reference(_clarify(result, CORRECTION_UNCLEAR_QUESTION), old)
        # An independent request on other devices may coexist; the held plan stays held.
        return result
    if not _replaces_plan(old, outcome):
        return _with_held_reference(_clarify(result, CORRECTION_UNCLEAR_QUESTION), old)
    covered = {(s.device_id, str(s.capability)) for s in result.steps}
    covered |= outcome.correction_targets
    if any((s.device_id, str(s.capability)) not in covered for s in old.steps):
        return _with_held_reference(_clarify(result, UNAFFECTED_QUESTION), old)
    try:
        await request.app.state.plans.reject(actor, plan_id)
    except PlanError as exc:
        return _clarify(result, f"Chưa thay thế được kế hoạch đang chờ bổ sung: {exc}")
    return result.model_copy(
        update={"withdrawn_plan_id": plan_id, "details": [*result.details, REPLACED_NOTE]}
    )


def _shares_step(old: StoredPlan, result: PlanResult) -> bool:
    """True when a new plan touches a device and capability the referenced plan also touches."""
    new_keys = {(step.device_id, str(step.capability)) for step in result.steps}
    return any((step.device_id, str(step.capability)) in new_keys for step in old.steps)


def _with_held_reference(result: PlanResult, old: StoredPlan) -> PlanResult:
    """The held plan stays referenced in the next context, with its devices (ADR 0016, 21). The
    devices let the router recognise a contextual reference ("cái đèn đó") and hand it to the model
    instead of asking which room. The reference does not make the plan runnable."""
    device_ids = list(dict.fromkeys(step.device_id for step in old.steps))[:8]
    context = ConversationContext(
        plan_id=old.id, intent="control", device_ids=device_ids, missing=["value"]
    )
    return result.model_copy(update={"held_plan_id": old.id, "context": context})


async def _withdraw_linked(
    request: Request, actor: Actor, plan_ref: str | None, result: PlanResult
) -> PlanResult:
    """A cancellation withdraws only the plan the verified context references. Without a valid
    reference nothing is guessed: no plan is touched and the reply says so."""
    if plan_ref is None:
        return result.model_copy(update={"summary": CANCEL_NO_TARGET})
    try:
        await request.app.state.plans.reject(actor, plan_ref)
    except PlanError as exc:
        return result.model_copy(update={"summary": f"Chưa hủy được kế hoạch: {exc}"})
    return result.model_copy(update={"summary": CANCEL_WITHDRAWN, "withdrawn_plan_id": plan_ref})


def _to_plan_steps(checked: list[CheckedStep]) -> list[PlanStep]:
    """Only steps that still need a command are stored. A step already in the requested state is
    left out, so approval can never turn it into an action that was not reviewed."""
    return [
        PlanStep(
            device_id=step.device_id,
            device_name=step.device_name or step.device_id,
            capability=step.capability,
            value=step.value,
            # Owner-approval gate: any step that needs confirmation, including an inferred step the
            # planner asks the owner to approve (ADR 0015, 13.1). Unchanged by this contract split.
            needs_confirmation=step.outcome == "require_confirmation",
            # Independent device-policy requirement, derived from the policy decision itself.
            policy_confirmation=step.policy_confirmation,
            relative_base=step.relative_base,
            relative_operation=step.relative_operation,
            relative_delta=step.relative_delta,
            relative_unit=step.relative_unit,
        )
        for step in checked
        if not step.already_satisfied
    ]


async def _usable_preferences(
    request: Request, actor: Actor, now: datetime
) -> list[AppliedPreference]:
    """The person's own comfort preference, only when it is active and unexpired (ADR 0017,
    D4, D11). Reading it never renews it. Off unless personalisation is enabled."""
    if not request.app.state.settings.ai_personalization_enabled:
        return []
    row = await request.app.state.preferences.get(actor.home_id, actor.user_id, COMFORT_KEY)
    if row is None or row.value is None or not row.usable(now):
        return []
    return [
        AppliedPreference(
            preference_id=row.id,
            key=row.key,
            value=row.value,
            version=row.version,
            set_at=row.updated_at,
        )
    ]


@router.post("", response_model=PlanResult)
async def create_plan(
    body: PlanRequest,
    actor: ActorDep,
    control: ControlDep,
    request: Request,
) -> PlanResult:
    _require_member(actor)
    _allow_demo_simulator_only(actor, control)
    _check_rate(actor, request)
    context, guardrails, claimed = _verified_context(body, actor, control, request)
    preferences = await _usable_preferences(request, actor, control.now())
    provider = request.app.state.planner_provider
    settings = request.app.state.settings
    # The steps of the plan the verified context refers to: the only grounds for a correction.
    reference = await _reference_keys(request, actor, context.plan_id)
    tool_limits = (
        ToolLoopLimits.from_settings(settings) if settings.ai_tool_calling_enabled else None
    )
    if provider is not None:
        # One budgeted call per model turn: a tool loop may use up to ``max_iterations`` turns.
        turns = tool_limits.max_iterations if tool_limits else 1
        provider = _budgeted(provider, request.app.state.quota, actor, request, max_calls=turns)
    try:
        # The model call can take seconds: keep it off the event loop.
        outcome = await run_in_threadpool(
            lambda: plan_request(
                body.message,
                actor,
                control,
                provider,
                body.history,
                context=context,
                guardrails=guardrails,
                use_router=settings.ai_intent_router_enabled,
                tool_limits=tool_limits,
                reference_keys=reference,
                preferences=preferences,
            )
        )
    except QuotaExceededError as denied:
        _release_claim(request, actor, claimed)
        raise quota_exceeded(denied) from None
    except QuotaUnavailableError:
        _release_claim(request, actor, claimed)
        raise quota_unavailable() from None
    except RequestTooLargeError:
        _release_claim(request, actor, claimed)
        raise request_too_large() from None
    except Exception:
        _release_claim(request, actor, claimed)
        raise
    result = outcome.result
    if result.status is not PlanStatus.CANCELLED:
        result = await _settle_pending(request, actor, context.plan_id, outcome)
    if result.status is PlanStatus.CANCELLED:
        # ``context.plan_id`` is set only when the context token verified for this household and
        # session (see _verified_context); otherwise it is None.
        result = await _withdraw_linked(request, actor, context.plan_id, result)
    # The reply's context is issued now: the person's accepted turn renews the working memory.
    signer = _signer(request)
    if context.conversation_id is None:
        conversation_id, revision, turn = _store(request).open(_scope(actor))
        result = _stamp(result, signer, actor, conversation_id, revision, turn)
    else:
        current = _store(request).current(_scope(actor), context.conversation_id)
        if current is None:
            # The conversation's record lapsed while the planning call was running (ADR 0016,
            # 11). Fail closed: the reply carries no context, so no offer can be restored later.
            result = result.model_copy(update={"context": EMPTY_CONTEXT, "context_token": None})
        else:
            revision, turn = current
            result = _stamp(result, signer, actor, context.conversation_id, revision, turn)
    # Recorded before any plan is stored: if the record cannot be written, nothing is stored.
    await request.app.state.ai_interactions.record(outcome.interaction)
    if not result.can_run:
        return result
    try:
        stored = await request.app.state.plans.register(
            actor,
            result.plan_id,
            _to_plan_steps(result.steps),
            list(result.details),
            list(result.applied_preferences),
        )
    except PlanError as exc:
        raise _plan_error(exc) from None
    await request.app.state.ai_interactions.attach_plan(
        actor.home_id, outcome.interaction.id, result.plan_id
    )
    return result.model_copy(update={"expires_at": stored.expires_at, "digest": stored.digest})


@router.get("", response_model=list[OutstandingPlan])
async def list_outstanding_plans(actor: ActorDep, request: Request) -> list[OutstandingPlan]:
    """The person's plans that still wait for approval or for their run, in this household and
    demo visitor only. Restores the cards after a reload; the conversation itself is not stored."""
    try:
        plans = await request.app.state.plans.list_for_actor(actor)
    except PlanError as exc:
        raise _plan_error(exc) from None
    signer = _signer(request)
    outstanding = []
    for plan in plans:
        # Restoring cards is not a conversation turn. The issue time is the plan's own creation
        # time, so reloading the page cannot extend the working memory (ADR 0016, 3.3).
        context = ConversationContext(plan_id=plan.id, issued_at=int(plan.created_at.timestamp()))
        token = signer.sign(context, actor.home_id, _binding(actor))
        outstanding.append(OutstandingPlan(plan=plan, context=context, context_token=token))
    return outstanding


@router.get("/{plan_id}", response_model=StoredPlan)
async def get_plan(plan_id: str, actor: ActorDep, request: Request) -> StoredPlan:
    try:
        return await request.app.state.plans.get(actor, plan_id)
    except PlanError as exc:
        raise _plan_error(exc) from None


@router.post("/{plan_id}/approve", response_model=StoredPlan)
async def approve_plan(
    plan_id: str, body: ApproveBody, actor: ActorDep, control: ControlDep, request: Request
) -> StoredPlan:
    _allow_demo_simulator_only(actor, control)
    try:
        return await request.app.state.plans.approve(
            actor, plan_id, body.digest, replaces_plan_id=body.replaces_plan_id
        )
    except PlanError as exc:
        raise _plan_error(exc) from None


@router.post("/{plan_id}/reject", response_model=StoredPlan)
async def reject_plan(
    plan_id: str, actor: ActorDep, control: ControlDep, request: Request
) -> StoredPlan:
    _allow_demo_simulator_only(actor, control)
    try:
        return await request.app.state.plans.reject(actor, plan_id)
    except PlanError as exc:
        raise _plan_error(exc) from None


@router.post("/{plan_id}/execute", response_model=StoredPlan)
async def execute_plan(
    plan_id: str,
    actor: ActorDep,
    control: ControlDep,
    request: Request,
    body: ExecuteBody | None = None,
) -> StoredPlan:
    """Run an approved plan. Returns the final record: per-step results, and the reason the run
    stopped if it did not finish. A plan can be run once.

    ``confirm_sensitive`` lets an owner confirm the plan's sensitive steps as they run, through the
    same confirmation path as the approval centre. It is refused for anyone else."""
    _allow_demo_simulator_only(actor, control)
    confirm = body.confirm_sensitive if body else False
    try:
        return await request.app.state.plans.execute(actor, plan_id, confirm_sensitive=confirm)
    except PlanError as exc:
        raise _plan_error(exc) from None
