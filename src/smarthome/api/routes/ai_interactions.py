"""Read-only AI interaction registry (G1). Owners only, the same rule as the audit log.

The household comes from the path and the membership check in ``ActorDep``; every read is also
filtered by ``actor.home_id``. Pages are keyset-paged: pass back ``next_cursor`` to continue.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status

from smarthome.agent.interactions import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    AiInteraction,
    AiInteractionPage,
    InvalidCursorError,
    decode_cursor,
    encode_cursor,
)
from smarthome.agent.plan import PlanStatus
from smarthome.api.identity import ActorDep
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import Role

router = APIRouter(prefix="/api/v1/homes/{home_id}/ai-interactions", tags=["ai"])


def _require_owner(actor: Actor) -> None:
    if actor.role is not Role.OWNER:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Chỉ chủ nhà xem được lịch sử AI."},
        )


@router.get("", response_model=AiInteractionPage)
async def list_ai_interactions(
    actor: ActorDep,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    status_filter: Annotated[PlanStatus | None, Query(alias="status")] = None,
    provider: Annotated[Literal["anthropic", "gemini"] | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> AiInteractionPage:
    _require_owner(actor)
    before = None
    if cursor is not None:
        try:
            before = decode_cursor(cursor)
        except InvalidCursorError:
            raise HTTPException(
                422,
                detail={"code": "INVALID_CURSOR", "message": "Con trỏ phân trang không hợp lệ."},
            ) from None
    items, after = await request.app.state.ai_interactions.list_interactions(
        actor.home_id,
        limit=limit,
        status=status_filter.value if status_filter is not None else None,
        provider=provider,
        before=before,
    )
    return AiInteractionPage(
        items=items,
        next_cursor=encode_cursor(*after) if after is not None else None,
    )


@router.get("/{interaction_id}", response_model=AiInteraction)
async def get_ai_interaction(
    interaction_id: str, actor: ActorDep, request: Request
) -> AiInteraction:
    _require_owner(actor)
    found = await request.app.state.ai_interactions.get(actor.home_id, interaction_id)
    if found is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Không tìm thấy bản ghi AI này."},
        )
    return found
