"""Plan endpoints (P0-15A planning, P0-15B approval and execution). Scoped to one home.

Creating a plan only checks it and stores it for approval; nothing runs. The creator approves the
exact stored plan by echoing its digest, then runs it. Each command still passes the normal policy,
and sensitive commands still need the owner's confirmation.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from smarthome.agent.plan import CheckedStep, PlanResult
from smarthome.agent.planner import plan_request
from smarthome.api.identity import ActorDep, ControlDep, refuse_demo_session
from smarthome.control.plans import PlanError, PlanStep, StoredPlan
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import Role, role_at_least

router = APIRouter(prefix="/api/v1/homes/{home_id}/plans", tags=["plans"])


class PlanRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=500)]

    @field_validator("message")
    @classmethod
    def _strip_and_require_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped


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
    provider = request.app.state.planner_provider
    # The model call can take seconds: keep it off the event loop.
    outcome = await run_in_threadpool(plan_request, body.message, actor, control, provider)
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
    plan_id: str, body: ApproveBody, actor: ActorDep, request: Request
) -> StoredPlan:
    refuse_demo_session(actor.demo_session)
    try:
        return await request.app.state.plans.approve(actor, plan_id, body.digest)
    except PlanError as exc:
        raise _plan_error(exc) from None


@router.post("/{plan_id}/reject", response_model=StoredPlan)
async def reject_plan(plan_id: str, actor: ActorDep, request: Request) -> StoredPlan:
    refuse_demo_session(actor.demo_session)
    try:
        return await request.app.state.plans.reject(actor, plan_id)
    except PlanError as exc:
        raise _plan_error(exc) from None


@router.post("/{plan_id}/execute", response_model=StoredPlan)
async def execute_plan(plan_id: str, actor: ActorDep, request: Request) -> StoredPlan:
    """Run an approved plan. Returns the final record: per-step results, and the reason the run
    stopped if it did not finish. A plan can be run once."""
    refuse_demo_session(actor.demo_session)
    try:
        return await request.app.state.plans.execute(actor, plan_id)
    except PlanError as exc:
        raise _plan_error(exc) from None
