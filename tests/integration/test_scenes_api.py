"""HTTP contract of scenes: CRUD, multi-device runs, failure stop, validation, roles, audit.

Runs on the in-memory stores with the simulator, so it needs no database. The PostgreSQL side of
the same rules lives in test_scenes_pg.py and runs in CI.
"""

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

BASE = f"/api/v1/homes/{HOME_ID}"
OWNER = {"X-Dev-User": "user-owner"}
MEMBER = {"X-Dev-User": "user-member"}
GUEST = {"X-Dev-User": "user-guest"}
LIGHT = "dev-living-light"
CURTAIN = "dev-living-curtain"
FINAL = {"succeeded", "failed", "timed_out", "rejected", "cancelled", "expired", "interrupted"}


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        sim_latency_s=0.02,
        verify_timeout_s=0.3,
        dispatch_timeout_s=0.1,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings())) as c:
        yield c


def _light_on_off_scene(**extra: Any) -> dict[str, Any]:
    steps = [
        {"device_id": LIGHT, "capability": "on_off", "value": True},
        {"device_id": LIGHT, "capability": "on_off", "value": False},
        {"device_id": LIGHT, "capability": "on_off", "value": True},
    ]
    return {"name": "Kiểm thử đèn", "steps": steps, **extra}


def _create(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    resp = client.post(f"{BASE}/scenes", json=body, headers=OWNER)
    assert resp.status_code == 201, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _wait_run(client: TestClient, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 20
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        body = client.get(f"{BASE}/scene-runs/{run_id}", headers=MEMBER).json()
        if body["status"] != "running":
            return body
        time.sleep(0.02)
    raise AssertionError(f"scene run still running: {body}")


def _set_behavior(client: TestClient, device_id: str, behavior: str) -> None:
    resp = client.put(
        f"{BASE}/simulator/devices/{device_id}/behavior",
        json={"behavior": behavior},
        headers=OWNER,
    )
    assert resp.status_code == 204, resp.text


# ---- CRUD and validation -----------------------------------------------------------------


def test_owner_creates_lists_edits_and_deletes_a_scene(client: TestClient) -> None:
    created = _create(client, _light_on_off_scene())
    assert created["name"] == "Kiểm thử đèn"
    assert len(created["steps"]) == 3

    listed = client.get(f"{BASE}/scenes", headers=MEMBER).json()
    assert [s["id"] for s in listed] == [created["id"]]

    edited = client.put(
        f"{BASE}/scenes/{created['id']}",
        json={"name": "Đèn một bước", "steps": [created["steps"][0]]},
        headers=OWNER,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "Đèn một bước"
    assert len(edited.json()["steps"]) == 1

    deleted = client.delete(f"{BASE}/scenes/{created['id']}", headers=OWNER)
    assert deleted.status_code == 204
    assert client.get(f"{BASE}/scenes/{created['id']}", headers=OWNER).status_code == 404


@pytest.mark.parametrize(
    ("step", "code"),
    [
        ({"device_id": "dev-missing", "capability": "on_off", "value": True}, "INVALID_SCENE"),
        ({"device_id": LIGHT, "capability": "position", "value": 50}, "INVALID_SCENE"),
        ({"device_id": LIGHT, "capability": "on_off", "value": "bật"}, "INVALID_SCENE"),
        ({"device_id": CURTAIN, "capability": "position", "value": 150}, "INVALID_SCENE"),
    ],
)
def test_invalid_steps_are_rejected_before_saving(
    client: TestClient, step: dict[str, Any], code: str
) -> None:
    resp = client.post(f"{BASE}/scenes", json={"name": "Sai", "steps": [step]}, headers=OWNER)
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == code
    assert client.get(f"{BASE}/scenes", headers=OWNER).json() == []


def test_empty_and_oversized_scenes_are_rejected(client: TestClient) -> None:
    empty = client.post(f"{BASE}/scenes", json={"name": "Trống", "steps": []}, headers=OWNER)
    assert empty.status_code == 422
    too_many = client.post(
        f"{BASE}/scenes",
        json={
            "name": "Quá dài",
            "steps": [{"device_id": LIGHT, "capability": "on_off", "value": True}] * 21,
        },
        headers=OWNER,
    )
    assert too_many.status_code == 422


def test_scene_name_is_required(client: TestClient) -> None:
    resp = client.post(
        f"{BASE}/scenes",
        json={
            "name": "   ",
            "steps": [{"device_id": LIGHT, "capability": "on_off", "value": True}],
        },
        headers=OWNER,
    )
    assert resp.status_code == 422


# ---- execution ---------------------------------------------------------------------------


def test_a_scene_step_already_in_the_requested_state_is_not_sent(client: TestClient) -> None:
    scene = _create(
        client,
        {
            "name": "Đèn sáng 40%",
            "steps": [{"device_id": LIGHT, "capability": "brightness", "value": 40}],
        },
    )
    # The light is dimmed to the scene's value by another path before the scene runs.
    set_resp = client.post(
        f"{BASE}/commands",
        json={"device_id": LIGHT, "capability": "brightness", "value": 40},
        headers=OWNER,
    )
    assert set_resp.status_code == 202, set_resp.text
    _wait_command(client, set_resp.json()["id"])
    commands_before = len(client.get(f"{BASE}/commands", headers=OWNER).json())

    started = client.post(
        f"{BASE}/scenes/{scene['id']}/runs", headers={**MEMBER, "Idempotency-Key": "run-sat"}
    )
    assert started.status_code == 202, started.text
    run = _wait_run(client, started.json()["id"])

    assert run["status"] == "succeeded"
    assert (run["verified"], run["total"]) == (0, 1)  # nothing was verified by a command
    assert run["steps"][0]["status"] == "already_satisfied"
    assert run["steps"][0]["command_id"] is None
    assert len(client.get(f"{BASE}/commands", headers=OWNER).json()) == commands_before


def _wait_command(client: TestClient, command_id: str) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = client.get(f"{BASE}/commands/{command_id}", headers=OWNER).json()["status"]
        if status in FINAL:
            return
        time.sleep(0.02)
    raise AssertionError(f"command {command_id} did not settle")


def test_multi_step_scene_runs_in_order_and_links_each_command(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    started = client.post(
        f"{BASE}/scenes/{scene['id']}/runs", headers={**MEMBER, "Idempotency-Key": "run-a"}
    )
    assert started.status_code == 202, started.text
    run = _wait_run(client, started.json()["id"])

    assert run["status"] == "succeeded"
    assert (run["verified"], run["total"]) == (3, 3)
    assert [s["status"] for s in run["steps"]] == ["succeeded"] * 3
    assert [s["position"] for s in run["steps"]] == [1, 2, 3]
    for step in run["steps"]:
        command = client.get(f"{BASE}/commands/{step['command_id']}", headers=MEMBER).json()
        assert command["status"] == "succeeded"
        assert command["device_id"] == LIGHT
        assert command["value"] == step["value"]


def test_a_step_that_is_not_verified_stops_the_run(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    _set_behavior(client, LIGHT, "silent")
    try:
        run = _wait_run(
            client, client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=MEMBER).json()["id"]
        )
    finally:
        _set_behavior(client, LIGHT, "normal")

    assert run["status"] == "stopped"
    assert run["verified"] == 0
    assert run["steps"][0]["status"] == "stopped"
    assert run["steps"][0]["reason"] == "NOT_VERIFIED"
    assert [s["status"] for s in run["steps"][1:]] == ["not_run", "not_run"]
    assert run["steps"][0]["command_id"] is not None


def test_a_rejected_device_stops_the_run_with_the_gateway_reason(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    _set_behavior(client, LIGHT, "error")
    try:
        run = _wait_run(
            client, client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=MEMBER).json()["id"]
        )
    finally:
        _set_behavior(client, LIGHT, "normal")

    assert run["status"] == "stopped"
    assert run["steps"][0]["status"] == "stopped"
    assert run["steps"][0]["reason"] == "GATEWAY_ERROR"
    assert run["steps"][1]["status"] == "not_run"


def test_repeated_idempotency_key_returns_the_same_run(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    headers = {**MEMBER, "Idempotency-Key": "same-key"}
    first = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=headers)
    _wait_run(client, first.json()["id"])
    second = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=headers)
    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]
    assert second.headers.get("Idempotent-Replayed") == "true"


def test_reusing_a_key_for_another_scene_conflicts(client: TestClient) -> None:
    first_scene = _create(client, _light_on_off_scene(name="Một"))
    second_scene = _create(client, _light_on_off_scene(name="Hai"))
    headers = {**MEMBER, "Idempotency-Key": "shared-key"}
    first = client.post(f"{BASE}/scenes/{first_scene['id']}/runs", headers=headers)
    _wait_run(client, first.json()["id"])
    clash = client.post(f"{BASE}/scenes/{second_scene['id']}/runs", headers=headers)
    assert clash.status_code == 409
    assert clash.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_run_history_lists_recent_runs_for_a_scene(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    run_id = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=MEMBER).json()["id"]
    _wait_run(client, run_id)
    runs = client.get(f"{BASE}/scene-runs", params={"scene_id": scene["id"]}, headers=MEMBER)
    assert runs.status_code == 200
    assert [r["id"] for r in runs.json()] == [run_id]


# ---- roles, isolation and audit ----------------------------------------------------------


def test_guest_lists_scenes_but_cannot_change_run_or_see_history(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    assert client.get(f"{BASE}/scenes", headers=GUEST).status_code == 200
    assert (
        client.post(f"{BASE}/scenes", json=_light_on_off_scene(), headers=GUEST).status_code == 403
    )
    run = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=GUEST)
    assert run.status_code == 403
    assert run.json()["detail"]["code"] == "FORBIDDEN_ROLE"
    assert client.get(f"{BASE}/scene-runs", headers=GUEST).status_code == 403


def test_member_can_run_but_cannot_edit_or_delete_scenes(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    assert (
        client.post(f"{BASE}/scenes", json=_light_on_off_scene(), headers=MEMBER).status_code == 403
    )
    assert (
        client.put(
            f"{BASE}/scenes/{scene['id']}", json=_light_on_off_scene(), headers=MEMBER
        ).status_code
        == 403
    )
    assert client.delete(f"{BASE}/scenes/{scene['id']}", headers=MEMBER).status_code == 403
    run = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=MEMBER)
    assert run.status_code == 202


def test_a_home_the_caller_does_not_belong_to_is_not_visible(client: TestClient) -> None:
    resp = client.get("/api/v1/homes/home-not-mine/scenes", headers=OWNER)
    assert resp.status_code == 404


def test_scene_changes_and_runs_are_audited(client: TestClient) -> None:
    scene = _create(client, _light_on_off_scene())
    run_id = client.post(f"{BASE}/scenes/{scene['id']}/runs", headers=MEMBER).json()["id"]
    _wait_run(client, run_id)
    actions = [e["action"] for e in client.get(f"{BASE}/audit", headers=OWNER).json()]
    assert "scene.created" in actions
    assert "scene.run.started" in actions
    finished = [
        e
        for e in client.get(f"{BASE}/audit", headers=OWNER).json()
        if e["action"] == "scene.run.finished"
    ]
    assert len(finished) == 1
    assert finished[0]["detail"]["status"] == "succeeded"
    assert finished[0]["detail"]["verified"] == 3


def test_an_invalid_body_gets_a_localized_answer_without_echoing_the_input(
    client: TestClient,
) -> None:
    # M-07: an ordinary form mistake (empty name) gets the list shape with localized messages and a
    # stable top-level code, not the framework's English text or the submitted value.
    resp = client.post(
        f"{BASE}/scenes",
        json={"name": "", "steps": [{"device_id": LIGHT, "capability": "on_off", "value": True}]},
        headers=OWNER,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"].startswith("Dữ liệu gửi lên")
    assert [item["loc"][-1] for item in body["detail"]] == ["name"]
    assert body["detail"][0]["msg"] == "Quá ngắn."
    assert body["detail"][0]["type"] == "string_too_short"
    assert "input" not in resp.text
    assert "Field required" not in resp.text
    assert "String should" not in resp.text


def test_a_scene_keeps_its_order_when_one_device_is_set_more_than_once(client: TestClient) -> None:
    # M-05: steps run in order (SCENES.md section 2), so a later step on the same device and
    # capability is a valid sequence, not a contradiction. The scene is saved as written and the
    # order is kept.
    scene = _create(client, _light_on_off_scene())
    assert [step["value"] for step in scene["steps"]] == [True, False, True]
    assert {step["device_id"] for step in scene["steps"]} == {LIGHT}


def test_every_scene_write_route_declares_the_owner_check() -> None:
    # M-08 static guard: create, update and delete declare the owner dependency, which FastAPI runs
    # before the request body is validated. Removing it would silently move the 403 behind body
    # validation. Routes are read from the scenes router itself: this FastAPI version does not
    # flatten included routers into ``app.routes``, so a search there finds nothing.
    from fastapi.routing import APIRoute

    from smarthome.api.routes import scenes as scenes_routes
    from smarthome.api.routes.scenes import require_scene_owner

    owner_only = {"create_scene", "update_scene", "delete_scene"}
    routes = {
        route.name: route for route in scenes_routes.router.routes if isinstance(route, APIRoute)
    }
    assert owner_only <= routes.keys()
    for name in owner_only:
        guards = [dep.call for dep in routes[name].dependant.dependencies]
        assert require_scene_owner in guards, name
    # Running a scene stays open to members (the service checks each step), so it is not owner-only.
    run_guards = [dep.call for dep in routes["run_scene"].dependant.dependencies]
    assert require_scene_owner not in run_guards


def test_history_projects_scene_source_from_its_stored_step(client: TestClient) -> None:
    """History includes only the corroborated label, not additional scene data."""
    scene = _create(client, _light_on_off_scene())
    started = client.post(
        f"{BASE}/scenes/{scene['id']}/runs", headers={**MEMBER, "Idempotency-Key": "run-trace"}
    )
    assert started.status_code == 202, started.text
    run = _wait_run(client, started.json()["id"])
    first = run["steps"][0]["command_id"]
    assert first is not None

    history = client.get(f"{BASE}/command-history", params={"page_size": 50}, headers=MEMBER).json()
    row = next(item for item in history["items"] if item["id"] == first)
    assert row["origin"] == "ui"
    assert row["actor_id"] == "user-member"
    assert row["source"] == "scene"
    assert "scene_name" not in row and "session_binding" not in row
