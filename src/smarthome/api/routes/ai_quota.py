"""AI quota status (V5.0.2). Read-only; scoped to one home through the membership check.

* ``GET /ai-quota``: the caller's own allowance, for the AI Assistant. Members and owners.
* ``GET /ai-quota/summary``: the Governance Dashboard section. Owners only. A public demo owner
  sees only the demo pool: private usage and the system totals that include it stay hidden.
"""

from fastapi import APIRouter, HTTPException, Request, Response, status

from smarthome.agent.quota import QuotaService, QuotaUnavailableError
from smarthome.agent.quota_report import AssistantQuota, QuotaSummary, assistant_view, summary_view
from smarthome.api.identity import ActorDep
from smarthome.api.quota_messages import quota_unavailable
from smarthome.api.security import client_ip
from smarthome.domain.capabilities import Role, role_at_least

router = APIRouter(prefix="/api/v1/homes/{home_id}/ai-quota", tags=["ai"])
# The answers describe one person's or one visitor's allowance: a shared cache must not keep them.
PERSONAL_NO_STORE = {"Cache-Control": "private, no-store"}


@router.get("", response_model=AssistantQuota)
async def assistant_quota(actor: ActorDep, request: Request, response: Response) -> AssistantQuota:
    response.headers.update(PERSONAL_NO_STORE)
    if not role_at_least(actor.role, Role.MEMBER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Trợ lý AI cần quyền thành viên."},
        )
    quota: QuotaService = request.app.state.quota
    subject = quota.subject_for(
        demo=actor.demo_session,
        user_id=actor.user_id,
        session_id=actor.session_id,
        client_ip=client_ip(request),
    )
    try:
        window, now, rows, _ = await quota.snapshot()
    except QuotaUnavailableError:
        raise quota_unavailable() from None
    return assistant_view(
        enabled=request.app.state.planner_provider is not None,
        subject=subject,
        limits=quota.limits,
        window=window,
        now=now,
        rows=rows,
    )


@router.get("/summary", response_model=QuotaSummary)
async def quota_summary(actor: ActorDep, request: Request, response: Response) -> QuotaSummary:
    response.headers.update(PERSONAL_NO_STORE)
    if actor.role is not Role.OWNER:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Chỉ chủ nhà xem được hạn mức AI."},
        )
    quota: QuotaService = request.app.state.quota
    try:
        window, now, rows, denied = await quota.snapshot()
    except QuotaUnavailableError:
        raise quota_unavailable() from None
    return summary_view(
        enabled=request.app.state.planner_provider is not None,
        include_private=not actor.demo_session,
        limits=quota.limits,
        window=window,
        now=now,
        rows=rows,
        denied=denied,
    )
