"""Scenes over PostgreSQL: definitions and runs survive a restart, the database enforces one running
execution per scene, and an interrupted run is closed rather than resumed.

Uses the same Stack/World helpers as the authentication tests. Needs SMARTHOME_TEST_DATABASE_URL
(CI provides it).
"""

import asyncio
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from auth_helpers import SECOND_HOME, Stack, add_second_home
from test_auth_api import PASSWORDS, World, email_of

from smarthome.control.scenes import (
    RunStatus,
    Scene,
    SceneRun,
    SceneRunInProgressError,
    SceneRunStep,
    SceneStep,
    StepStatus,
)
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind
from smarthome.persistence.scene_store import PostgresSceneStore

H = f"/api/v1/homes/{HOME_ID}"
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
TERMINAL_RUN = {"succeeded", "stopped", "interrupted"}


@pytest.fixture
def scene_stack(stack: Stack) -> Iterator[Stack]:
    add_second_home(stack.dsn)
    for role in ("owner", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role)
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    yield stack


def _scene(scene_id: str, home_id: str = HOME_ID) -> Scene:
    return Scene(
        id=scene_id,
        home_id=home_id,
        name="Đi ngủ",
        steps=[
            SceneStep(device_id="dev-living-light", capability=CapabilityKind.ON_OFF, value=False),
            SceneStep(
                device_id="dev-living-ac", capability=CapabilityKind.TARGET_TEMPERATURE, value=26.5
            ),
            SceneStep(device_id="dev-living-ac", capability=CapabilityKind.HVAC_MODE, value="cool"),
        ],
        created_at=NOW,
        updated_at=NOW,
    )


def _run(run_id: str, scene_id: str, home_id: str = HOME_ID) -> SceneRun:
    return SceneRun(
        id=run_id,
        home_id=home_id,
        scene_id=scene_id,
        scene_name="Đi ngủ",
        status=RunStatus.RUNNING,
        actor_id="user-owner",
        origin="ui",
        steps=[
            SceneRunStep(
                position=1,
                device_id="dev-living-light",
                device_name="Đèn phòng khách",
                capability=CapabilityKind.ON_OFF,
                value=False,
                status=StepStatus.SUCCEEDED,
                command_id="cmd-1",
            )
        ],
        started_at=NOW,
    )


def _store_run(scene_stack: Stack, scenario: Any) -> Any:
    async def wrapped() -> Any:
        store = await PostgresSceneStore.open(scene_stack.dsn)
        try:
            return await scenario(store)
        finally:
            await store.close()

    return asyncio.run(wrapped())


def test_definitions_and_runs_survive_a_restart_and_history_is_household_only(
    scene_stack: Stack,
) -> None:
    first = World(scene_stack).start()
    try:
        owner = first.api("owner")
        created = owner.post(
            f"{H}/scenes",
            json={
                "name": "Đi ngủ",
                "steps": [
                    # The light is off in the seed: turning it on really changes state. (An "off"
                    # step on a device already off is reported as already satisfied, not verified.)
                    {"device_id": "dev-living-light", "capability": "on_off", "value": True},
                    {
                        "device_id": "dev-living-ac",
                        "capability": "target_temperature",
                        "value": 26.5,
                    },
                ],
            },
        )
        assert created.status_code == 201, created.text
        scene_id = created.json()["id"]
        started = first.api("member").post(f"{H}/scenes/{scene_id}/runs")
        assert started.status_code == 202, started.text
        run_id = started.json()["id"]
        _wait_run(first.api("member"), run_id)
    finally:
        first.stop()

    second = World(scene_stack).start()
    try:
        assert second.api("member").get(f"{H}/scenes/{scene_id}").json()["name"] == "Đi ngủ"
        run = second.api("owner").get(f"{H}/scene-runs/{run_id}").json()
        assert run["status"] == "succeeded"
        assert (run["verified"], run["total"]) == (2, 2)
        assert second.api("guest").get(f"{H}/scene-runs/{run_id}").status_code == 403
        assert second.api("guest").get(f"{H}/scenes").status_code == 200
    finally:
        second.stop()


def test_a_step_value_keeps_its_type_through_the_database(scene_stack: Stack) -> None:
    async def scenario(store: PostgresSceneStore) -> Scene | None:
        await store.save_scene(_scene("scene-types"))
        return await store.get_scene(HOME_ID, "scene-types")

    stored = _store_run(scene_stack, scenario)
    assert stored is not None
    values = [step.value for step in stored.steps]
    assert values == [False, 26.5, "cool"]
    assert isinstance(values[0], bool)
    assert isinstance(values[1], float)


def test_the_database_allows_one_running_execution_per_scene(scene_stack: Stack) -> None:
    async def scenario(store: PostgresSceneStore) -> None:
        await store.save_scene(_scene("scene-once"))
        await store.create_run(_run("run-a", "scene-once"))
        with pytest.raises(SceneRunInProgressError):
            await store.create_run(_run("run-b", "scene-once"))
        # Once the first run is final, the scene may run again.
        first = _run("run-a", "scene-once")
        first.status = RunStatus.SUCCEEDED
        first.finished_at = NOW
        await store.save_run(first)
        await store.create_run(_run("run-c", "scene-once"))

    _store_run(scene_stack, scenario)


def test_a_repeated_idempotency_key_is_rejected_while_the_first_run_is_in_progress(
    scene_stack: Stack,
) -> None:
    async def scenario(store: PostgresSceneStore) -> None:
        await store.save_scene(_scene("scene-key"))
        keyed = _run("run-k1", "scene-key")
        keyed.idempotency_key = "key-1"
        await store.create_run(keyed)
        other = _run("run-k2", "scene-key")
        other.idempotency_key = "key-1"
        with pytest.raises(SceneRunInProgressError):
            await store.create_run(other)

    _store_run(scene_stack, scenario)


def test_runs_left_running_by_a_crash_are_closed_as_interrupted(scene_stack: Stack) -> None:
    async def scenario(store: PostgresSceneStore) -> tuple[list[str], SceneRun | None]:
        await store.save_scene(_scene("scene-crash"))
        await store.create_run(_run("run-crash", "scene-crash"))
        closed = await store.interrupt_running(NOW)
        return closed, await store.get_run(HOME_ID, "run-crash")

    closed, run = _store_run(scene_stack, scenario)
    assert "run-crash" in closed
    assert run is not None
    assert run.status is RunStatus.INTERRUPTED
    assert run.finished_at is not None


def test_a_home_never_sees_another_homes_scenes_or_runs(scene_stack: Stack) -> None:
    async def scenario(store: PostgresSceneStore) -> tuple[list[str], SceneRun | None]:
        await store.save_scene(_scene("scene-home", HOME_ID))
        await store.save_scene(_scene("scene-other", SECOND_HOME))
        await store.create_run(_run("run-home", "scene-home"))
        listed = [s.id for s in await store.list_scenes(HOME_ID)]
        return listed, await store.get_run(SECOND_HOME, "run-home")

    listed, leaked = _store_run(scene_stack, scenario)
    assert listed == ["scene-home"]
    assert leaked is None


def _wait_run(api: Any, run_id: str) -> None:
    for _ in range(600):
        if api.get(f"{H}/scene-runs/{run_id}").json()["status"] in TERMINAL_RUN:
            return
        time.sleep(0.02)
    raise AssertionError("scene run did not finish")
