"""Scene rules that need no database or gateway: run outcome, step mapping, name and role checks."""

import asyncio
from datetime import UTC, datetime

import pytest

from smarthome.control.policy import Actor, Origin
from smarthome.control.scenes import (
    MAX_NAME_LENGTH,
    RunStatus,
    SceneForbiddenError,
    SceneRun,
    SceneRunInProgressError,
    SceneRunStep,
    SceneValidationError,
    StepStatus,
    clean_name,
    plan_run_outcome,
    require_role,
)
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.persistence.scene_store import MemorySceneStore

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def _step(position: int, status: StepStatus) -> SceneRunStep:
    return SceneRunStep(
        position=position,
        device_id=f"dev-{position}",
        device_name=f"Thiết bị {position}",
        capability=CapabilityKind.ON_OFF,
        value=True,
        status=status,
    )


def _run(run_id: str = "run-1", scene_id: str = "scene-1", key: str | None = None) -> SceneRun:
    return SceneRun(
        id=run_id,
        home_id="home-demo",
        scene_id=scene_id,
        scene_name="Đi ngủ",
        status=RunStatus.RUNNING,
        actor_id="user-owner",
        origin="ui",
        idempotency_key=key,
        steps=[_step(1, StepStatus.PENDING)],
        started_at=NOW,
    )


def _actor(role: Role) -> Actor:
    return Actor(user_id="user-x", home_id="home-demo", role=role, origin=Origin.UI)


def test_run_succeeds_only_when_every_step_was_verified() -> None:
    steps = [_step(1, StepStatus.SUCCEEDED), _step(2, StepStatus.SUCCEEDED)]
    assert plan_run_outcome(steps) is RunStatus.SUCCEEDED


@pytest.mark.parametrize(
    "statuses",
    [
        [StepStatus.SUCCEEDED, StepStatus.STOPPED, StepStatus.NOT_RUN],
        [StepStatus.STOPPED, StepStatus.NOT_RUN],
        [StepStatus.SUCCEEDED, StepStatus.AWAITING_CONFIRMATION, StepStatus.NOT_RUN],
        [StepStatus.PENDING],
    ],
)
def test_any_unverified_step_makes_the_run_stopped(statuses: list[StepStatus]) -> None:
    steps = [_step(i, status) for i, status in enumerate(statuses, start=1)]
    assert plan_run_outcome(steps) is RunStatus.STOPPED


def test_run_counts_verified_and_total_steps() -> None:
    run = _run()
    run.steps = [_step(1, StepStatus.SUCCEEDED), _step(2, StepStatus.NOT_RUN)]
    assert (run.verified, run.total) == (1, 2)


def test_clean_name_trims_and_rejects_empty_or_overlong_names() -> None:
    assert clean_name("  Đi ngủ  ") == "Đi ngủ"
    with pytest.raises(SceneValidationError):
        clean_name("   ")
    with pytest.raises(SceneValidationError):
        clean_name("x" * (MAX_NAME_LENGTH + 1))


def test_require_role_orders_guest_member_owner() -> None:
    require_role(_actor(Role.OWNER), Role.MEMBER)
    require_role(_actor(Role.MEMBER), Role.MEMBER)
    with pytest.raises(SceneForbiddenError):
        require_role(_actor(Role.GUEST), Role.MEMBER)
    with pytest.raises(SceneForbiddenError):
        require_role(_actor(Role.MEMBER), Role.OWNER)


def test_memory_store_allows_one_running_execution_per_scene() -> None:
    async def scenario() -> None:
        store = MemorySceneStore()
        await store.create_run(_run("run-1", "scene-1"))
        with pytest.raises(SceneRunInProgressError):
            await store.create_run(_run("run-2", "scene-1"))
        # A different scene is independent.
        await store.create_run(_run("run-3", "scene-2"))

    asyncio.run(scenario())


def test_memory_store_frees_the_scene_once_its_run_is_final() -> None:
    async def scenario() -> None:
        store = MemorySceneStore()
        run = _run("run-1", "scene-1")
        await store.create_run(run)
        run.status = RunStatus.SUCCEEDED
        run.finished_at = NOW
        await store.save_run(run)
        await store.create_run(_run("run-2", "scene-1"))

    asyncio.run(scenario())


def test_memory_store_rejects_a_repeated_idempotency_key_while_in_progress() -> None:
    async def scenario() -> None:
        store = MemorySceneStore()
        await store.create_run(_run("run-1", "scene-1", key="k-1"))
        with pytest.raises(SceneRunInProgressError):
            await store.create_run(_run("run-2", "scene-2", key="k-1"))

    asyncio.run(scenario())


def test_memory_store_isolates_homes_and_closes_interrupted_runs() -> None:
    async def scenario() -> None:
        store = MemorySceneStore()
        await store.create_run(_run("run-1", "scene-1"))
        other = _run("run-2", "scene-9")
        other.home_id = "home-other"
        await store.create_run(other)

        assert await store.get_run("home-other", "run-1") is None
        assert await store.get_run("home-demo", "run-2") is None

        closed = await store.interrupt_running(NOW)
        assert sorted(closed) == ["run-1", "run-2"]
        interrupted = await store.get_run("home-demo", "run-1")
        assert interrupted is not None
        assert interrupted.status is RunStatus.INTERRUPTED
        assert interrupted.finished_at == NOW

    asyncio.run(scenario())


def test_steps_already_in_the_requested_state_count_as_passed_not_verified() -> None:
    steps = [_step(1, StepStatus.ALREADY_SATISFIED), _step(2, StepStatus.SUCCEEDED)]
    assert plan_run_outcome(steps) is RunStatus.SUCCEEDED
    assert sum(step.status is StepStatus.SUCCEEDED for step in steps) == 1


def test_a_stopped_step_still_stops_a_run_that_has_satisfied_steps() -> None:
    steps = [_step(1, StepStatus.ALREADY_SATISFIED), _step(2, StepStatus.STOPPED)]
    assert plan_run_outcome(steps) is RunStatus.STOPPED
