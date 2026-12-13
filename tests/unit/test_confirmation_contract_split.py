"""The confirmation contract splits owner approval from device-policy confirmation (ADR 0015, 19).

``needs_confirmation`` keeps the owner-approval gate: a member cannot approve a plan with such a
step. ``policy_confirmation`` records that the device policy itself asked for confirmation of the
step (lock, door). Only the second one opens an extra confirmation in the browser. These tests use
the application's own plan routes, so every rule is checked at the API, not only in the frontend.
"""

import json
from typing import Any

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import BASE, LOCK, ORIGIN, _commands, client  # noqa: F401
from tests.unit.test_conversational_contract import OWNER, PLANS, ScriptedProvider

from smarthome.control.plans import PlanStep

LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
LOCK_UNLOCK = {"device_id": LOCK, "capability": "lock", "value": "unlocked"}
INDIRECT_LIGHT = "Chuẩn bị phòng khách giúp tôi nhé"
UNLOCK_REQUEST = "Mở khóa cửa trước giúp tôi"


def _create(
    client: TestClient,  # noqa: F811
    message: str,
    step: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps({"status": "plan", "summary": "Thử.", "steps": [step]})
    )
    response = client.post(
        PLANS, json={"message": message, "history": []}, headers=headers or OWNER
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _stored_steps(client: TestClient, plan_id: str) -> list[dict[str, Any]]:  # noqa: F811
    response = client.get(f"{PLANS}/{plan_id}", headers=OWNER)
    assert response.status_code == 200, response.text
    steps: list[dict[str, Any]] = response.json()["steps"]
    return steps


def test_an_ordinary_inferred_step_is_owner_gated_but_not_policy_sensitive(
    client: TestClient,  # noqa: F811
) -> None:
    body = _create(client, INDIRECT_LIGHT, LIVING_LIGHT_ON)
    assert body["status"] == "needs_confirmation"
    assert body["steps"] and all(step["policy_confirmation"] is False for step in body["steps"])
    stored = _stored_steps(client, body["plan_id"])
    # The owner-approval gate is kept: the inferred step still blocks a member's approval.
    assert all(step["needs_confirmation"] is True for step in stored)
    assert all(step["policy_confirmation"] is False for step in stored)


def test_a_lock_step_is_marked_by_the_device_policy(client: TestClient) -> None:  # noqa: F811
    body = _create(client, UNLOCK_REQUEST, LOCK_UNLOCK)
    flagged = [step for step in body["steps"] if step["device_id"] == LOCK]
    assert flagged, body
    assert all(step["policy_confirmation"] is True for step in flagged)
    stored = [s for s in _stored_steps(client, body["plan_id"]) if s["device_id"] == LOCK]
    assert stored and all(step["policy_confirmation"] is True for step in stored)
    assert all(step["needs_confirmation"] is True for step in stored)


MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}


def test_a_member_cannot_approve_an_ordinary_inferred_plan_over_the_api(
    client: TestClient,  # noqa: F811
) -> None:
    """The owner gate is set by needs_confirmation, not by the policy flag, so an inferred plan
    with no policy confirmation is still refused to a member and sends no command."""
    before = _commands(client)
    body = _create(client, INDIRECT_LIGHT, LIVING_LIGHT_ON, headers=MEMBER)
    assert body["status"] == "needs_confirmation"
    assert all(step["policy_confirmation"] is False for step in body["steps"])  # no policy step
    refused = client.post(
        f"{PLANS}/{body['plan_id']}/approve", json={"digest": body["digest"]}, headers=MEMBER
    )
    assert refused.status_code == 403, refused.text
    assert refused.json()["detail"]["code"] == "OWNER_REQUIRED"
    assert _commands(client) == before


def test_an_ordinary_inferred_plan_runs_on_one_owner_confirmation(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    body = _create(client, INDIRECT_LIGHT, LIVING_LIGHT_ON)
    approve = client.post(
        f"{PLANS}/{body['plan_id']}/approve", json={"digest": body["digest"]}, headers=OWNER
    )
    assert approve.status_code == 200, approve.text
    run = client.post(
        f"{PLANS}/{body['plan_id']}/execute", json={"confirm_sensitive": False}, headers=OWNER
    )
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "succeeded", run.json()
    assert _commands(client) == before + 1


def test_a_policy_lock_step_does_not_run_without_its_own_confirmation(
    client: TestClient,  # noqa: F811
) -> None:
    body = _create(client, UNLOCK_REQUEST, LOCK_UNLOCK)
    approve = client.post(
        f"{PLANS}/{body['plan_id']}/approve", json={"digest": body["digest"]}, headers=OWNER
    )
    assert approve.status_code == 200, approve.text
    before = _commands(client)
    run = client.post(
        f"{PLANS}/{body['plan_id']}/execute", json={"confirm_sensitive": False}, headers=OWNER
    )
    assert run.status_code == 200, run.text
    # Plan approval alone never unlocks the door: the policy step waits for its own confirmation.
    commands = client.get(
        f"{BASE}/commands", headers={"x-dev-user": "user-owner", "Origin": ORIGIN}
    ).json()
    lock_commands = [c for c in commands if c["device_id"] == LOCK]
    assert lock_commands and all(c["status"] != "succeeded" for c in lock_commands), lock_commands
    # Only the one lock command was submitted by this run; it waits, it does not run.
    assert _commands(client) == before + len(lock_commands) == before + 1


def test_a_legacy_row_without_the_new_field_keeps_the_conservative_value() -> None:
    # A row that never needed confirmation was allowed by policy: False is exact for it.
    ordinary = PlanStep.model_validate(
        {"device_id": "d", "device_name": "Đèn", "capability": "on_off", "value": True}
    )
    assert ordinary.needs_confirmation is False and ordinary.policy_confirmation is False
    # A row that needed confirmation may have been inferred only: keep the old step dialog.
    legacy = PlanStep.model_validate(
        {
            "device_id": "d",
            "device_name": "Đèn",
            "capability": "on_off",
            "value": True,
            "needs_confirmation": True,
        }
    )
    assert legacy.policy_confirmation is True


def test_an_explicit_value_is_never_overwritten_by_the_legacy_rule() -> None:
    step = PlanStep.model_validate(
        {
            "device_id": "d",
            "device_name": "Đèn",
            "capability": "on_off",
            "value": True,
            "needs_confirmation": True,
            "policy_confirmation": False,
        }
    )
    assert step.policy_confirmation is False
