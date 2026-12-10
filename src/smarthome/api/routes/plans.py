"""Plan endpoints (P0-15A planning, P0-15B approval and execution). Scoped to one home.

Creating a plan only checks it and stores it for approval; nothing runs. The creator approves the
exact stored plan by echoing its digest, then runs it (the client shows both as one "Xác nhận và
thực hiện" action and runs only after the approval succeeded). Each command still passes the normal
policy, and sensitive commands still need the owner's confirmation: an owner may give it for their
own plan with ``confirm_sensitive`` after an explicit dialog (V5.0.3).

Planning may carry the earlier turns of the conversation (``history``), bounded in count and size.

Live provider calls are reserved in the AI quota ledger first (V5.0.2, agent/quota.py); a refused
reservation answers 429 with a retry delay and no provider call is made.

Public demo sessions (V5.0.2) may plan, approve, reject and run plans only in a home the server
verifies to be simulator-only, only for plans of their own session, and never a step that needs
the owner's confirmation. Every other demo write stays refused (``refuse_demo_session``).
"""

from typing import Annotated

from anyio import from_thread
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from smarthome.agent.conversation import MAX_TURNS, Turn, check_history
from smarthome.agent.llm import Completion, LlmProvider
from smarthome.agent.plan import CheckedStep, PlanResult
from smarthome.agent.planner import plan_request
from smarthome.agent.quota import (
    Attempt,
    BudgetedProvider,
    QuotaExceededError,
    QuotaService,
    QuotaUnavailableError,
    RequestTooLargeError,
)
from smarthome.api.identity import ActorDep, ControlDep, refuse_demo_session
from smarthome.api.quota_messages import quota_exceeded, quota_unavailable, request_too_large
from smarthome.api.security import client_ip
from smarthome.control.execution import ControlService
from smarthome.control.plans import PlanError, PlanStep, StoredPlan
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import Role, role_at_least

router = APIRouter(prefix="/api/v1/homes/{home_id}/plans", tags=["plans"])


class PlanRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=500)]
    # Earlier turns of the same conversation (V5.0.3), kept by the client and bounded here. They
    # are untrusted context for the model only; the server stores and logs none of them.
    history: Annotated[list[Turn], Field(default_factory=list, max_length=MAX_TURNS)]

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


class ApproveBody(BaseModel):
    # The digest of the plan as the client saw it. The server compares it with the stored one.
    digest: Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]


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
    provider: LlmProvider, quota: QuotaService, actor: Actor, request: Request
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
    )


def _plan_error(exc: PlanError) -> HTTPException:
    return HTTPException(exc.http_status, detail={"code": exc.code, "message": str(exc)})


def _to_plan_steps(checked: list[CheckedStep]) -> list[PlanStep]:
    return [
        PlanStep(
            device_id=step.device_id,
            device_name=step.device_name or step.device_id,
            capability=step.capability,
            value=step.value,
            needs_confirmation=step.outcome == "require_confirmation",
        )
        for step in checked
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
    provider = request.app.state.planner_provider
    if provider is not None:
        provider = _budgeted(provider, request.app.state.quota, actor, request)
    try:
        # The model call can take seconds: keep it off the event loop.
        outcome = await run_in_threadpool(
            plan_request, body.message, actor, control, provider, body.history
        )
    except QuotaExceededError as denied:
        raise quota_exceeded(denied) from None
    except QuotaUnavailableError:
        raise quota_unavailable() from None
    except RequestTooLargeError:
        raise request_too_large() from None
    result = outcome.result
    # Recorded before any plan is stored: if the record cannot be written, nothing is stored.
    await request.app.state.ai_interactions.record(outcome.interaction)
    if not result.can_run:
        return result
    try:
        stored = await request.app.state.plans.register(
            actor, result.plan_id, _to_plan_steps(result.steps)
        )
    except PlanError as exc:
        raise _plan_error(exc) from None
    await request.app.state.ai_interactions.attach_plan(
        actor.home_id, outcome.interaction.id, result.plan_id
    )
    return result.model_copy(update={"expires_at": stored.expires_at, "digest": stored.digest})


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
        return await request.app.state.plans.approve(actor, plan_id, body.digest)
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
