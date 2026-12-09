"""Planning endpoint (P0-15A): natural-language request -> checked device plan. Never executes.

Running a plan is a separate, later step (P0-14/P0-15 run endpoint); this route only previews it.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from smarthome.agent.plan import PlanResult
from smarthome.agent.planner import plan_request
from smarthome.api.identity import ActorDep, ControlDep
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


def _require_member(actor: Actor) -> None:
    """Planning reads the household's rooms, devices and states: members and owners only."""
    if not role_at_least(actor.role, Role.MEMBER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Lập kế hoạch cần quyền thành viên."},
        )


@router.post("", response_model=PlanResult)
def create_plan(
    body: PlanRequest,
    actor: ActorDep,
    control: ControlDep,
    request: Request,
) -> PlanResult:
    _require_member(actor)
    provider = request.app.state.planner_provider
    return plan_request(body.message, actor, control, provider)
