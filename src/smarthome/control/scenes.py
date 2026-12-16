"""Scenes (P0-14): an ordered list of device commands, run one after another.

A scene is a plan, not a shortcut. Every step is an ordinary command through ``ControlService``,
with its own policy check, confirmation and verification. A run stops at the first step that is
not verified and records the remaining steps as ``not_run``, so a half-finished scene is never
reported as complete. Scenes never call a gateway directly.
"""

import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, computed_field

from smarthome.control.commands import TERMINAL, CommandStatus
from smarthome.control.execution import (
    ControlService,
    IdempotencyConflictError,
    NotFoundError,
    StoreUnavailableError,
)
from smarthome.control.policy import Actor, CommandRequest, binding_of
from smarthome.domain.capabilities import CapabilityKind, CommandValue, Role, role_at_least
from smarthome.domain.satisfaction import requested_state_holds

MAX_STEPS = 20
MAX_NAME_LENGTH = 60
# Longer than the verification window of any device profile, so a verified step is not cut short.
STEP_WAIT_S = 15.0


class SceneError(Exception):
    """Base for scene failures: ``code`` is machine-readable, ``http_status`` maps it to HTTP."""

    code = "SCENE_ERROR"
    http_status = 400


class SceneNotFoundError(SceneError):
    code = "NOT_FOUND"
    http_status = 404


class SceneForbiddenError(SceneError):
    code = "FORBIDDEN_ROLE"
    http_status = 403


class SceneValidationError(SceneError):
    code = "INVALID_SCENE"
    http_status = 422


class SceneRunInProgressError(SceneError):
    """The scene already has a running execution. A second one must not start."""

    code = "SCENE_RUN_IN_PROGRESS"
    http_status = 409


class SceneIdempotencyConflictError(SceneError):
    code = "IDEMPOTENCY_CONFLICT"
    http_status = 409


class StepStatus(StrEnum):
    PENDING = "pending"  # not started yet
    SUCCEEDED = "succeeded"  # the command was verified
    # The device already held the requested state on trustworthy data: nothing was sent.
    ALREADY_SATISFIED = "already_satisfied"
    AWAITING_CONFIRMATION = "awaiting_confirmation"  # policy needs a person to approve it
    STOPPED = "stopped"  # the command ended without verification; the run stopped here
    NOT_RUN = "not_run"  # an earlier step stopped the run


# Steps that let a run continue and count towards its success.
PASSED_STEP_STATUSES = frozenset({StepStatus.SUCCEEDED, StepStatus.ALREADY_SATISFIED})


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"  # every step verified
    STOPPED = "stopped"  # a step was not verified; the later steps were not run
    INTERRUPTED = "interrupted"  # the backend restarted mid-run; the in-flight step is unknown


class SceneStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    device_id: str = Field(min_length=1)
    capability: CapabilityKind
    value: CommandValue


class Scene(BaseModel):
    id: str
    home_id: str
    name: str
    steps: list[SceneStep]
    created_at: datetime
    updated_at: datetime
    # The demo visitor who created the scene (V5.0.4); None for household scenes. Internal.
    session_binding: str | None = Field(default=None, exclude=True, repr=False)


class SceneRunStep(BaseModel):
    position: int
    device_id: str
    device_name: str  # snapshot at run time, so the evidence survives renames
    capability: CapabilityKind
    value: CommandValue
    status: StepStatus = StepStatus.PENDING
    command_id: str | None = None
    # Why the step did not succeed: a policy reason code, a command status, or NOT_VERIFIED_IN_TIME.
    reason: str | None = None


class SceneRun(BaseModel):
    id: str
    home_id: str
    scene_id: str
    scene_name: str
    status: RunStatus
    actor_id: str
    origin: str
    idempotency_key: str | None = None
    steps: list[SceneRunStep]
    started_at: datetime
    finished_at: datetime | None = None

    @computed_field
    @property
    def verified(self) -> int:
        return sum(1 for step in self.steps if step.status is StepStatus.SUCCEEDED)

    @computed_field
    @property
    def total(self) -> int:
        return len(self.steps)


class SceneRunResult(BaseModel):
    run: SceneRun
    replayed: bool = False


class SceneRunStore(Protocol):
    """Persistence port for scenes. Implemented by the memory and PostgreSQL stores."""

    async def list_scenes(self, home_id: str) -> list[Scene]: ...

    async def get_scene(self, home_id: str, scene_id: str) -> Scene | None: ...

    async def save_scene(self, scene: Scene) -> None: ...

    async def delete_scene(self, home_id: str, scene_id: str) -> None: ...

    async def create_run(self, run: SceneRun) -> None:
        """Raises SceneRunInProgressError if the scene already has a running execution."""
        ...

    async def save_run(self, run: SceneRun) -> None: ...

    async def get_run(self, home_id: str, run_id: str) -> SceneRun | None: ...

    async def run_by_key(self, home_id: str, idempotency_key: str) -> SceneRun | None: ...

    async def list_runs(self, home_id: str, scene_id: str | None, limit: int) -> list[SceneRun]: ...

    async def interrupt_running(self, at: datetime) -> list[str]: ...


def _settled(status: CommandStatus) -> bool:
    return status in TERMINAL or status is CommandStatus.AWAITING_CONFIRMATION


def plan_run_outcome(steps: list[SceneRunStep]) -> RunStatus:
    """Whole-run result from the step results: succeeded when every step was verified or already
    in the requested state, so no step is left unfinished."""
    if all(step.status in PASSED_STEP_STATUSES for step in steps):
        return RunStatus.SUCCEEDED
    return RunStatus.STOPPED


def validate_steps(control: ControlService, home_id: str, steps: list[SceneStep]) -> None:
    """Reject steps that name a missing device, a capability the device lacks, or a bad value.

    Unavailable devices are allowed here: a scene is saved for later, and an offline device stops
    the run when it is reached, through the normal command policy."""
    if not 1 <= len(steps) <= MAX_STEPS:
        raise SceneValidationError(f"a scene needs between 1 and {MAX_STEPS} steps")
    for position, step in enumerate(steps, start=1):
        try:
            device = control.device_in_home(home_id, step.device_id)
        except NotFoundError:
            raise SceneValidationError(f"bước {position}: không tìm thấy thiết bị") from None
        capability = device.capability(step.capability)
        if capability is None:
            raise SceneValidationError(
                f"bước {position}: thiết bị không có khả năng {step.capability.value}"
            )
        problem = capability.validate_value(step.value)
        if problem is not None:
            raise SceneValidationError(f"bước {position}: {problem}")


def clean_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
        raise SceneValidationError(f"tên cảnh phải từ 1 đến {MAX_NAME_LENGTH} ký tự")
    return cleaned


def require_role(actor: Actor, minimum: Role) -> None:
    if not role_at_least(actor.role, minimum):
        raise SceneForbiddenError(f"cần quyền {minimum.value} để thực hiện thao tác này")


def _visible(actor: Actor, scene: Scene) -> bool:
    """Household scenes are seen by everyone in the home; a demo visitor's own scenes only by that
    visitor. A household actor never sees a visitor's scene."""
    return scene.session_binding is None or scene.session_binding == binding_of(actor)


_RUN_SCAN_LIMIT = 500


def _require_changeable(actor: Actor, scene: Scene) -> None:
    if not _may_change(actor, scene):
        raise SceneForbiddenError("phiên dùng thử không được sửa cảnh của gia đình")


def _may_change(actor: Actor, scene: Scene) -> bool:
    """Only the owner side of the same household or visitor may edit or delete a scene. A demo
    visitor can never change a household scene, which is shared by every visitor."""
    return scene.session_binding == binding_of(actor)


class SceneService:
    """Scene definitions and runs. Device changes happen only through ``ControlService``."""

    def __init__(
        self,
        control: ControlService,
        store: SceneRunStore,
        *,
        step_wait_s: float = STEP_WAIT_S,
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
    ) -> None:
        self._control = control
        self._store = store
        self._step_wait_s = step_wait_s
        self._new_id = new_id

    # ---- definitions -------------------------------------------------------------------

    async def list_scenes(self, actor: Actor) -> list[Scene]:
        scenes = await self._store.list_scenes(actor.home_id)
        return [scene for scene in scenes if _visible(actor, scene)]

    async def get_scene(self, actor: Actor, scene_id: str) -> Scene:
        scene = await self._store.get_scene(actor.home_id, scene_id)
        if scene is None or not _visible(actor, scene):
            raise SceneNotFoundError("không tìm thấy cảnh")
        return scene

    async def create_scene(self, actor: Actor, name: str, steps: list[SceneStep]) -> Scene:
        require_role(actor, Role.OWNER)
        cleaned = clean_name(name)
        validate_steps(self._control, actor.home_id, steps)
        now = self._control.now()
        scene = Scene(
            id=self._new_id(),
            home_id=actor.home_id,
            name=cleaned,
            steps=list(steps),
            created_at=now,
            updated_at=now,
            session_binding=binding_of(actor),
        )
        await self._store.save_scene(scene)
        await self._audit(actor, "scene.created", scene_id=scene.id, steps=len(steps))
        return scene

    async def update_scene(
        self, actor: Actor, scene_id: str, name: str, steps: list[SceneStep]
    ) -> Scene:
        require_role(actor, Role.OWNER)
        current = await self.get_scene(actor, scene_id)
        _require_changeable(actor, current)
        cleaned = clean_name(name)
        validate_steps(self._control, actor.home_id, steps)
        scene = current.model_copy(
            update={"name": cleaned, "steps": list(steps), "updated_at": self._control.now()}
        )
        await self._store.save_scene(scene)
        await self._audit(actor, "scene.updated", scene_id=scene.id, steps=len(steps))
        return scene

    async def delete_scene(self, actor: Actor, scene_id: str) -> None:
        require_role(actor, Role.OWNER)
        scene = await self.get_scene(actor, scene_id)
        _require_changeable(actor, scene)
        await self._store.delete_scene(actor.home_id, scene.id)
        await self._audit(actor, "scene.deleted", scene_id=scene.id)

    # ---- runs --------------------------------------------------------------------------

    async def list_runs(self, actor: Actor, scene_id: str | None, limit: int) -> list[SceneRun]:
        require_role(actor, Role.MEMBER)
        if binding_of(actor) is None:
            return await self._store.list_runs(actor.home_id, scene_id, limit)
        # A demo visitor sees the runs of the scenes it can see, never another visitor's.
        visible = {scene.id for scene in await self.list_scenes(actor)}
        runs = await self._store.list_runs(actor.home_id, scene_id, _RUN_SCAN_LIMIT)
        return [run for run in runs if run.scene_id in visible][:limit]

    async def get_run(self, actor: Actor, run_id: str) -> SceneRun:
        require_role(actor, Role.MEMBER)
        run = await self._store.get_run(actor.home_id, run_id)
        if run is None:
            raise SceneNotFoundError("không tìm thấy lần chạy")
        if binding_of(actor) is not None:
            await self.get_scene(actor, run.scene_id)  # not found when the scene is not visible
        return run

    async def execute(
        self, actor: Actor, scene_id: str, idempotency_key: str | None = None
    ) -> SceneRunResult:
        require_role(actor, Role.MEMBER)
        scene = await self.get_scene(actor, scene_id)
        if idempotency_key is not None:
            earlier = await self._store.run_by_key(actor.home_id, idempotency_key)
            if earlier is not None:
                if earlier.scene_id != scene.id:
                    raise SceneIdempotencyConflictError(
                        "Idempotency-Key đã được dùng cho một cảnh khác."
                    )
                return SceneRunResult(run=earlier, replayed=True)
        run = self._new_run(actor, scene, idempotency_key)
        await self._store.create_run(run)  # raises SceneRunInProgressError on a second run
        await self._audit(actor, "scene.run.started", run_id=run.id, scene_id=scene.id)
        try:
            await self._run_steps(actor, run)
        except Exception:
            # An unexpected failure must not leave the scene locked as "running" forever.
            run.status = RunStatus.INTERRUPTED
            run.finished_at = self._control.now()
            await self._store.save_run(run)
            raise
        await self._audit(
            actor,
            "scene.run.finished",
            run_id=run.id,
            scene_id=scene.id,
            status=run.status.value,
            verified=run.verified,
            total=run.total,
        )
        return SceneRunResult(run=run)

    async def recover(self) -> list[str]:
        """Startup: runs still marked running were cut off by a restart. Their in-flight step is
        unknown, so they are closed as interrupted and never resumed or resent."""
        return await self._store.interrupt_running(self._control.now())

    # ---- internals ---------------------------------------------------------------------

    def _new_run(self, actor: Actor, scene: Scene, idempotency_key: str | None) -> SceneRun:
        steps = [
            SceneRunStep(
                position=position,
                device_id=step.device_id,
                device_name=self._device_name(actor.home_id, step.device_id),
                capability=step.capability,
                value=step.value,
            )
            for position, step in enumerate(scene.steps, start=1)
        ]
        return SceneRun(
            id=self._new_id(),
            home_id=actor.home_id,
            scene_id=scene.id,
            scene_name=scene.name,
            status=RunStatus.RUNNING,
            actor_id=actor.user_id,
            origin=actor.origin.value,
            idempotency_key=idempotency_key,
            steps=steps,
            started_at=self._control.now(),
        )

    def _device_name(self, home_id: str, device_id: str) -> str:
        try:
            return self._control.device_in_home(home_id, device_id).name
        except NotFoundError:
            return device_id

    async def _run_steps(self, actor: Actor, run: SceneRun) -> None:
        for index in range(len(run.steps)):
            status = await self._run_step(actor, run, index)
            await self._store.save_run(run)
            if status not in PASSED_STEP_STATUSES:
                break
        for step in run.steps:
            if step.status is StepStatus.PENDING:
                step.status = StepStatus.NOT_RUN
        run.status = plan_run_outcome(run.steps)
        run.finished_at = self._control.now()
        await self._store.save_run(run)

    async def _run_step(self, actor: Actor, run: SceneRun, index: int) -> StepStatus:
        step = run.steps[index]
        request = CommandRequest(
            device_id=step.device_id, capability=step.capability, value=step.value
        )
        try:
            # Checked again just before dispatch: the state may have changed since the run started.
            device = self._control.device_in_home(actor.home_id, step.device_id)
            if requested_state_holds(self._control.view(device), step.capability, step.value):
                step.status = StepStatus.ALREADY_SATISFIED
                step.reason = "ALREADY_SATISFIED"
                return step.status
            result = await self._control.submit_command(
                actor,
                request,
                idempotency_key=f"scene:{run.id}:{step.position}",
                reuse_pending=False,  # a scene step is its own scheduled action (M-02)
            )
        except NotFoundError:
            return self._stop(step, "DEVICE_NOT_FOUND")
        except (IdempotencyConflictError, StoreUnavailableError) as exc:
            return self._stop(step, exc.code)
        step.command_id = result.record.id
        record = result.record
        if not _settled(record.status):
            record = await self._control.wait_until_terminal(record.id, self._step_wait_s)
        if record.status is CommandStatus.SUCCEEDED:
            step.status = StepStatus.SUCCEEDED
        elif record.status is CommandStatus.AWAITING_CONFIRMATION:
            step.status = StepStatus.AWAITING_CONFIRMATION
            step.reason = "CONFIRMATION_REQUIRED"
        elif record.status in TERMINAL:
            reason = record.reasons[0].code if record.reasons else record.status.value
            return self._stop(step, reason)
        else:
            # Not verified within the wait. The command may still finish later: say so.
            return self._stop(step, "NOT_VERIFIED_IN_TIME")
        return step.status

    @staticmethod
    def _stop(step: SceneRunStep, reason: str) -> StepStatus:
        step.status = StepStatus.STOPPED
        step.reason = reason
        return step.status

    async def _audit(self, actor: Actor, action: str, **detail: object) -> None:
        await self._control.audit_scene(actor, action, detail)
