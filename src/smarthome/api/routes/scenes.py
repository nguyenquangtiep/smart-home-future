"""Scene endpoints (P0-14). Scoped to one home; every change goes through ``SceneService``.

Who may do what: everyone in the home lists household scenes (guests included, like the device
list). Only owners create, edit or delete scenes. A demo owner creates and manages scenes of its own
visitor only, never the household scenes shared by every visitor (V5.0.4). Members and owners run a
scene that is visible to them; each step still passes the normal command policy. Run history is
household activity, so guests do not see it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from smarthome.api.identity import ActorDep, refuse_demo_physical
from smarthome.control.policy import Actor
from smarthome.control.scenes import (
    MAX_NAME_LENGTH,
    MAX_STEPS,
    Scene,
    SceneError,
    SceneRun,
    SceneRunResult,
    SceneService,
    SceneStep,
    require_role,
)
from smarthome.domain.capabilities import Role

router = APIRouter(prefix="/api/v1/homes/{home_id}", tags=["scenes"])


class SceneBody(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    steps: list[SceneStep] = Field(min_length=1, max_length=MAX_STEPS)


def _scene_error(exc: SceneError) -> HTTPException:
    return HTTPException(exc.http_status, detail={"code": exc.code, "message": str(exc)})


def require_scene_owner(actor: ActorDep) -> Actor:
    """Owner check for create, edit and delete (M-08).

    It runs as a dependency, so FastAPI calls it before it validates the request body. A person
    who may not change scenes gets the same 403 the service gives, and the body is never parsed
    for them. The service keeps its own check as well.
    """
    try:
        require_role(actor, Role.OWNER)
    except SceneError as exc:
        raise _scene_error(exc) from None
    return actor


def _service(request: Request) -> SceneService:
    service: SceneService = request.app.state.scenes
    return service


@router.get("/scenes", response_model=list[Scene])
async def list_scenes(request: Request, actor: ActorDep) -> list[Scene]:
    return await _service(request).list_scenes(actor)


@router.post(
    "/scenes",
    response_model=Scene,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_scene_owner)],
)
async def create_scene(request: Request, body: SceneBody, actor: ActorDep) -> Scene:
    try:
        return await _service(request).create_scene(actor, body.name, body.steps)
    except SceneError as exc:
        raise _scene_error(exc) from None


@router.get("/scenes/{scene_id}", response_model=Scene)
async def get_scene(request: Request, scene_id: str, actor: ActorDep) -> Scene:
    try:
        return await _service(request).get_scene(actor, scene_id)
    except SceneError as exc:
        raise _scene_error(exc) from None


@router.put(
    "/scenes/{scene_id}",
    response_model=Scene,
    dependencies=[Depends(require_scene_owner)],
)
async def update_scene(request: Request, scene_id: str, body: SceneBody, actor: ActorDep) -> Scene:
    try:
        return await _service(request).update_scene(actor, scene_id, body.name, body.steps)
    except SceneError as exc:
        raise _scene_error(exc) from None


@router.delete(
    "/scenes/{scene_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_scene_owner)],
)
async def delete_scene(request: Request, scene_id: str, actor: ActorDep) -> Response:
    try:
        await _service(request).delete_scene(actor, scene_id)
    except SceneError as exc:
        raise _scene_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/scenes/{scene_id}/runs",
    response_model=SceneRun,
    status_code=status.HTTP_202_ACCEPTED,
)
async def run_scene(
    request: Request,
    scene_id: str,
    actor: ActorDep,
    response: Response,
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
) -> SceneRun:
    """Start a run. 202 means the steps are being processed; poll ``GET /scene-runs/{id}``
    until the status is final. A repeated ``Idempotency-Key`` returns the original run."""
    refuse_demo_physical(actor, request.app.state.control)
    try:
        result: SceneRunResult = await _service(request).execute(actor, scene_id, idempotency_key)
    except SceneError as exc:
        raise _scene_error(exc) from None
    if result.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return result.run


@router.get("/scene-runs", response_model=list[SceneRun])
async def list_runs(
    request: Request,
    actor: ActorDep,
    scene_id: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[SceneRun]:
    try:
        return await _service(request).list_runs(actor, scene_id, limit)
    except SceneError as exc:
        raise _scene_error(exc) from None


@router.get("/scene-runs/{run_id}", response_model=SceneRun)
async def get_run(request: Request, run_id: str, actor: ActorDep) -> SceneRun:
    try:
        return await _service(request).get_run(actor, run_id)
    except SceneError as exc:
        raise _scene_error(exc) from None
