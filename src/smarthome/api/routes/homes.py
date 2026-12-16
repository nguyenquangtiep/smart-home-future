"""Home, device and command endpoints. All are scoped to one home and need a member identity."""

from datetime import date
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response, status
from pydantic import BaseModel

from smarthome.api.history_trace import HistoryResponse, project_history
from smarthome.api.identity import ActorDep, ControlDep, refuse_demo_physical
from smarthome.control.audit import AuditEvent
from smarthome.control.execution import (
    CommandRecord,
    CommandStatus,
    ConfirmationError,
    IdempotencyConflictError,
    NotFoundError,
    StoreUnavailableError,
)
from smarthome.control.history import (
    DEFAULT_PAGE_SIZE,
    HistoryQueryError,
    HistoryRange,
    HistorySort,
    build_history_query,
)
from smarthome.control.policy import Actor, CommandRequest
from smarthome.domain.capabilities import Role, role_at_least
from smarthome.domain.models import Home
from smarthome.domain.state import DeviceView, view_for_role

router = APIRouter(prefix="/api/v1/homes/{home_id}", tags=["homes"])

# Policy reason -> HTTP status for rejected commands.
_REJECT_STATUS = {
    "WRONG_HOME": status.HTTP_404_NOT_FOUND,
    "FORBIDDEN_ROLE": status.HTTP_403_FORBIDDEN,
    "AUTOMATION_NOT_ALLOWED": status.HTTP_403_FORBIDDEN,
    "DEVICE_OFFLINE": status.HTTP_409_CONFLICT,
    "DEVICE_BUSY": status.HTTP_409_CONFLICT,
}


class HomeResponse(BaseModel):
    home: Home
    devices: list[DeviceView]


class ConfirmationBody(BaseModel):
    approve: bool


def _store_unavailable(exc: StoreUnavailableError) -> HTTPException:
    # Nothing was sent to the device. Details stay in the server log, not the response.
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"code": exc.code, "message": "Không ghi được lệnh; lệnh chưa được gửi."},
    )


def _require_household_history(actor: Actor) -> None:
    """Command history shows household activity: owners and members only. Guests keep the
    current device states (see GET /devices) but not who did what and when."""
    if not role_at_least(actor.role, Role.MEMBER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "command history needs member access"},
        )


def _not_found(exc: NotFoundError) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND, detail={"code": "NOT_FOUND", "message": str(exc)}
    )


@router.get("", response_model=HomeResponse)
def get_home(home_id: str, actor: ActorDep, control: ControlDep) -> HomeResponse:
    home = control.home(actor.home_id)
    return HomeResponse(
        home=home,
        devices=[view_for_role(actor.role, control.view(d)) for d in control.home_devices(home.id)],
    )


@router.get("/commands", response_model=list[CommandRecord])
async def list_commands(
    home_id: str,
    actor: ActorDep,
    control: ControlDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[CommandRecord]:
    """Command history of the home, newest first, from the database. Owners and members may read
    it; guests may not. The audit log stays owner-only."""
    _require_household_history(actor)
    return await control.list_commands(actor.home_id, limit)


@router.get("/command-history", response_model=HistoryResponse)
async def command_history(
    request: Request,
    home_id: str,
    actor: ActorDep,
    control: ControlDep,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query()] = DEFAULT_PAGE_SIZE,
    sort: Annotated[HistorySort, Query()] = HistorySort.NEWEST,
    q: str | None = None,
    status_filter: Annotated[CommandStatus | None, Query(alias="status")] = None,
    device_id: str | None = None,
    room_id: str | None = None,
    range_: Annotated[HistoryRange, Query(alias="range")] = HistoryRange.ALL,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> HistoryResponse:
    """Paginated, filtered command history of the home (owners and members). Filtering, sorting
    and counting run in the database. Timestamps are UTC; calendar ranges use the display timezone
    configured for the service."""
    _require_household_history(actor)
    settings = request.app.state.settings
    tz = ZoneInfo(settings.display_timezone)
    try:
        query = build_history_query(
            page=page,
            page_size=page_size,
            sort=sort,
            search=q,
            status=status_filter,
            device_id=device_id,
            room_id=room_id,
            range_=range_,
            date_from=date_from,
            date_to=date_to,
            now=control.now(),
            tz=tz,
            devices=control.home_devices(actor.home_id),
        )
    except HistoryQueryError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_HISTORY_QUERY", "message": str(exc)},
        ) from None
    page = await control.command_history(actor.home_id, query, settings.display_timezone)
    return await project_history(
        page, actor.home_id, request.app.state.plan_store, request.app.state.scene_store
    )


@router.get("/devices", response_model=list[DeviceView])
def list_devices(home_id: str, actor: ActorDep, control: ControlDep) -> list[DeviceView]:
    return [view_for_role(actor.role, control.view(d)) for d in control.home_devices(actor.home_id)]


@router.get("/devices/{device_id}", response_model=DeviceView)
def get_device(home_id: str, device_id: str, actor: ActorDep, control: ControlDep) -> DeviceView:
    try:
        device = control.device_in_home(actor.home_id, device_id)
        return view_for_role(actor.role, control.view(device))
    except NotFoundError as exc:
        raise _not_found(exc) from None


@router.post("/commands", response_model=CommandRecord, status_code=status.HTTP_202_ACCEPTED)
async def submit_command(
    home_id: str,
    body: CommandRequest,
    actor: ActorDep,
    control: ControlDep,
    response: Response,
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
) -> CommandRecord:
    """Accept a command. 202 means accepted for processing, not that the device changed:
    poll ``GET /commands/{id}`` until ``status`` is terminal.

    Same ``Idempotency-Key`` + same request returns the original command with header
    ``Idempotent-Replayed: true``; same key + different request returns 409."""
    refuse_demo_physical(actor, control)
    try:
        result = await control.submit_command(actor, body, idempotency_key)
    except NotFoundError as exc:
        raise _not_found(exc) from None
    except IdempotencyConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": exc.code, "message": str(exc)}
        ) from None
    except StoreUnavailableError as exc:
        raise _store_unavailable(exc) from None
    record = result.record
    if result.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    if record.status is CommandStatus.REJECTED:
        code = record.reasons[0].code if record.reasons else ""
        response.status_code = _REJECT_STATUS.get(code, 422)
    return record


@router.get("/commands/{command_id}", response_model=CommandRecord)
async def get_command(
    home_id: str, command_id: str, actor: ActorDep, control: ControlDep
) -> CommandRecord:
    _require_household_history(actor)
    try:
        return await control.get_command(actor.home_id, command_id)
    except NotFoundError as exc:
        raise _not_found(exc) from None


@router.post("/commands/{command_id}/confirmation", response_model=CommandRecord)
async def confirm_command(
    home_id: str,
    command_id: str,
    body: ConfirmationBody,
    actor: ActorDep,
    control: ControlDep,
) -> CommandRecord:
    refuse_demo_physical(actor, control)
    try:
        return await control.confirm(actor, command_id, body.approve)
    except NotFoundError as exc:
        raise _not_found(exc) from None
    except StoreUnavailableError as exc:
        raise _store_unavailable(exc) from None
    except ConfirmationError as exc:
        code = status.HTTP_403_FORBIDDEN if exc.code == "FORBIDDEN_ROLE" else 409
        raise HTTPException(code, detail={"code": exc.code, "message": str(exc)}) from None


@router.get("/audit", response_model=list[AuditEvent])
async def list_audit(home_id: str, actor: ActorDep, control: ControlDep) -> list[AuditEvent]:
    if actor.role is not Role.OWNER:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Chỉ chủ nhà xem được nhật ký."},
        )
    return await control.list_audit(actor.home_id)
