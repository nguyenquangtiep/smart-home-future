"""Owner approval centre (V5.0.3): the commands an owner can still decide, in one home.

Read-only. Deciding reuses ``POST /commands/{id}/confirmation`` and its whole lifecycle (live
owner check, single-use claim, expiry guard, policy re-run, audit). Only commands still awaiting
confirmation and not expired are listed; decided and expired ones stay in the command history and
the audit log.
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from smarthome.api.identity import ActorDep, ControlDep
from smarthome.control.commands import CommandRecord
from smarthome.control.execution import NotFoundError
from smarthome.control.policy import binding_of
from smarthome.domain.capabilities import Role

router = APIRouter(prefix="/api/v1/homes/{home_id}/approvals", tags=["approvals"])


class PendingApproval(BaseModel):
    command: CommandRecord
    requester_name: str
    requester_role: Role | None  # None when the requester is no longer in the home
    device_name: str
    room_id: str | None
    room_name: str | None
    # The device's safety class, the risk shown next to the confirmation reason.
    safety: str | None
    expires_at: datetime | None


class PendingApprovals(BaseModel):
    count: int
    items: list[PendingApproval]


def _require_owner(role: Role) -> None:
    if role is not Role.OWNER:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Chỉ chủ nhà xem được mục Phê duyệt."},
        )


@router.get("", response_model=PendingApprovals)
async def list_pending(home_id: str, actor: ActorDep, control: ControlDep) -> PendingApprovals:
    """Pending confirmations of the actor's own home, oldest first. Owner only. A demo visitor
    sees only the requests of the same visitor: demo accounts are shared by every visitor."""
    _require_owner(actor.role)
    rooms = {room.id: room.name for room in control.home(actor.home_id).rooms}
    items: list[PendingApproval] = []
    for record in await control.pending_confirmations(actor.home_id):
        if record.session_binding != binding_of(actor):
            continue
        try:
            device = control.device_in_home(actor.home_id, record.device_id)
        except NotFoundError:
            continue  # the device left the home: the confirmation would be refused anyway
        member = await control.member(actor.home_id, record.actor_id)
        capability = device.capability(record.capability)
        items.append(
            PendingApproval(
                command=record,
                requester_name=member.display_name if member else "Người không còn trong nhà",
                requester_role=member.role if member else None,
                device_name=device.name,
                room_id=device.room_id,
                room_name=rooms.get(device.room_id),
                safety=capability.safety.value if capability else None,
                expires_at=record.confirmation_expires_at,
            )
        )
    return PendingApprovals(count=len(items), items=items)
