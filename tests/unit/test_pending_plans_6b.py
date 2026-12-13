"""Pending plans are inspectable, stored and bound to approval (ADR 0015, section 13.1).

A plan the intent gate holds comes back as ``needs_confirmation`` with its checked steps and notes.
It is stored through the existing plan lifecycle. Each assertion below is a safety property: the
person can see what they approve, approval needs the exact digest, and nothing runs before it.
"""

import json
from typing import Any

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands, client  # noqa: F401
from tests.unit.test_conversational_contract import OWNER, PLANS, ScriptedProvider

from smarthome.control.plans import plan_digest

LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
INDIRECT = "Chuẩn bị phòng khách giúp tôi nhé"


def _pending(client: TestClient) -> dict[str, Any]:  # noqa: F811
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps({"status": "plan", "summary": "Bật đèn.", "steps": [LIVING_LIGHT_ON]})
    )
    response = client.post(PLANS, json={"message": INDIRECT, "history": []}, headers=OWNER)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_a_held_plan_shows_its_steps_state_and_is_stored_for_approval(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    body = _pending(client)
    assert body["status"] == "needs_confirmation" and body["can_run"] is True
    assert body["steps"] and all(s["outcome"] == "require_confirmation" for s in body["steps"])
    # The person reads what the plan does to each device before approving it.
    assert any("Đèn" in line and "hiện" in line for line in body["details"]), body["details"]
    assert body["digest"] and body["expires_at"]
    # Holding a plan runs nothing.
    assert _commands(client) == before
    stored = client.get(f"{PLANS}/{body['plan_id']}", headers=OWNER)
    assert stored.status_code == 200, stored.text
    assert stored.json()["status"] == "pending_approval"
    assert stored.json()["notes"] == body["details"]


def test_approval_with_a_stale_digest_is_refused(client: TestClient) -> None:  # noqa: F811
    body = _pending(client)
    response = client.post(
        f"{PLANS}/{body['plan_id']}/approve",
        json={"digest": "0" * 64},
        headers=OWNER,
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "PLAN_MODIFIED"


def test_the_digest_covers_the_notes_the_person_approves() -> None:
    from datetime import UTC, datetime

    from smarthome.control.plans import PlanStep
    from smarthome.domain.capabilities import CapabilityKind

    when = datetime(2026, 12, 13, tzinfo=UTC)
    steps = [
        PlanStep(
            device_id="dev-living-light",
            device_name="Đèn",
            capability=CapabilityKind.ON_OFF,
            value=True,
            needs_confirmation=True,
        )
    ]
    plain = plan_digest("p", "h", "u", when, steps)
    # Without notes the digest is the one earlier plans were stored with.
    assert plan_digest("p", "h", "u", when, steps, []) == plain
    assert plan_digest("p", "h", "u", when, steps, ["Không gồm TV: bị loại."]) != plain
    assert plan_digest("p", "h", "u", when, steps, ["A"]) != plan_digest(
        "p", "h", "u", when, steps, ["B"]
    )


def test_a_held_plan_with_can_run_true_cannot_execute_before_approval(client: TestClient) -> None:  # noqa: F811
    # can_run only makes a plan eligible for confirmation; execution checks the stored status.
    before = _commands(client)
    body = _pending(client)
    assert body["can_run"] is True and body["status"] == "needs_confirmation"

    response = client.post(f"{PLANS}/{body['plan_id']}/execute", headers=OWNER)

    assert response.status_code >= 400, response.text
    assert _commands(client) == before
