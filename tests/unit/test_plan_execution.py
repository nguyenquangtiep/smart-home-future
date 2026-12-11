"""Plan approval and execution (P0-15B): approval bound to the stored plan, single run, expiry,
authorization, owner-only confirmation, partial failure and pre-run blocking. The LLM is a scripted
provider and devices are the simulator, so no key, no network and no real device is involved.
"""

import json
import time
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion
from smarthome.api.main import create_app
from smarthome.control.plans import plan_digest
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.persistence.plan_store import MemoryPlanStore

# These tests exercise the model path: the V5.0.3 deterministic router is off, so every
# request reaches the scripted provider, and the per-minute request limit is lifted.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{BASE}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
GUEST = {"x-dev-user": "user-guest", "Origin": ORIGIN}
# An explicit request that names every device type the steps below change. The gate runs a
# plan only when the wording asks for those devices.
EXAMPLE = "Bật đèn, điều hòa, rèm và mở khóa cửa giúp tôi."


class ScriptedProvider:
    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, reply: str) -> None:
        self._reply = reply

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self.complete(system, user))

    def complete(self, system: str, user: str) -> str:
        return self._reply


def _reply(steps: list[dict[str, Any]]) -> str:
    return json.dumps({"status": "plan", "summary": "Kế hoạch thử", "steps": steps})


# The seeded living light is off, so "turn off" would already be satisfied (V6). These tests need a
# step that really changes state: dim it from its seeded brightness of 80 instead.
LIGHT_OFF = {"device_id": "dev-living-light", "capability": "brightness", "value": 40}
AC_26 = {"device_id": "dev-bedroom-ac", "capability": "target_temperature", "value": 26}
BEDROOM_LIGHT_ON = {"device_id": "dev-bedroom-light", "capability": "on_off", "value": True}
LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
CURTAIN_50 = {"device_id": "dev-living-curtain", "capability": "position", "value": 50}
FRONT_LOCK_OPEN = {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        **MODEL_PATH,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.3,
        dispatch_timeout_s=0.1,
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        yield c


def _use_plan_steps(client: TestClient, steps: list[dict[str, Any]]) -> None:
    client.app.state.planner_provider = ScriptedProvider(_reply(steps))


def _create(client: TestClient, steps: list[dict[str, Any]], user: dict = MEMBER) -> dict:
    _use_plan_steps(client, steps)
    resp = client.post(PLANS, json={"message": EXAMPLE}, headers=user)
    assert resp.status_code == 200, resp.text
    assert resp.json()["digest"] and resp.json()["expires_at"]
    return resp.json()


def _approve(client: TestClient, plan: dict, user: dict = MEMBER, digest: str | None = None) -> Any:
    return client.post(
        f"{PLANS}/{plan['plan_id']}/approve",
        json={"digest": digest or plan["digest"]},
        headers=user,
    )


def _execute(client: TestClient, plan_id: str, user: dict = MEMBER) -> Any:
    return client.post(f"{PLANS}/{plan_id}/execute", headers=user)


def _wait_until_settled(client: TestClient, command_id: str) -> None:
    for _ in range(200):
        status = client.get(f"{BASE}/commands/{command_id}", headers=OWNER).json()["status"]
        if status in ("succeeded", "failed", "timed_out", "cancelled", "rejected", "expired"):
            return
        time.sleep(0.02)
    raise AssertionError(f"command {command_id} did not settle")


def _commands(client: TestClient) -> list[Any]:
    return client.portal.call(client.app.state.control.list_commands, HOME_ID, 200)


def _simulate(client: TestClient, device_id: str, behavior: str) -> None:
    resp = client.put(
        f"{BASE}/simulator/devices/{device_id}/behavior",
        json={"behavior": behavior},
        headers=OWNER,
    )
    assert resp.status_code == 204, resp.text


# ---- happy path and evidence -----------------------------------------------------------------


def test_approved_plan_runs_in_order_and_links_commands_and_audit(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF, AC_26])
    assert plan["status"] == "ready" and plan["can_run"] is True

    approved = _approve(client, plan)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    done = _execute(client, plan["plan_id"])
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "succeeded"
    assert body["verified"] == 2 and body["total"] == 2
    assert [r["status"] for r in body["results"]] == ["succeeded", "succeeded"]

    # Each step is a real command, linked from the plan result and from the audit trail.
    command_ids = {r["command_id"] for r in body["results"]}
    assert command_ids <= {record.id for record in _commands(client)}
    audit = client.portal.call(client.app.state.control.list_audit, HOME_ID, 300)
    actions = [event.action for event in audit]
    for action in (
        "plan.created",
        "plan.approved",
        "plan.execution.started",
        "plan.step.finished",
        "plan.execution.finished",
    ):
        assert action in actions, action


def test_planning_never_runs_anything_until_approval(client: TestClient) -> None:
    _create(client, [LIGHT_OFF])
    assert _commands(client) == []


# ---- approval binding ------------------------------------------------------------------------


def test_approval_must_echo_the_stored_digest(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    refused = _approve(client, plan, digest="0" * 64)
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "PLAN_MODIFIED"
    assert _execute(client, plan["plan_id"]).json()["detail"]["code"] == "PLAN_NOT_APPROVED"
    assert _commands(client) == []


def test_a_plan_cannot_run_before_approval(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    resp = _execute(client, plan["plan_id"])
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "PLAN_NOT_APPROVED"
    assert _commands(client) == []


def test_only_the_creator_can_approve_or_run(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    other = _approve(client, plan, user=OWNER)
    assert other.status_code == 403
    assert other.json()["detail"]["code"] == "PLAN_NOT_OWNER"
    assert _approve(client, plan, user=MEMBER).status_code == 200
    assert (
        _execute(client, plan["plan_id"], user=OWNER).json()["detail"]["code"] == "PLAN_NOT_OWNER"
    )


def test_reject_is_final(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    rejected = client.post(f"{PLANS}/{plan['plan_id']}/reject", headers=MEMBER)
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert _approve(client, plan).json()["detail"]["code"] == "PLAN_NOT_PENDING"
    # Withdrawn plans get their own code (PLAN_WITHDRAWN, V6 lifecycle); still refused with 409.
    executed = _execute(client, plan["plan_id"])
    assert executed.status_code == 409
    assert executed.json()["detail"]["code"] == "PLAN_WITHDRAWN"
    assert _commands(client) == []


# ---- replay, expiry ----------------------------------------------------------------------------


def test_a_plan_runs_once(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    _approve(client, plan)
    assert _execute(client, plan["plan_id"]).status_code == 200
    commands_after_first_run = len(_commands(client))

    again = _execute(client, plan["plan_id"])
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "PLAN_ALREADY_EXECUTED"
    assert len(_commands(client)) == commands_after_first_run


def test_an_expired_plan_cannot_be_approved(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _create(client, [LIGHT_OFF])
    control = client.app.state.control
    later = control.now() + timedelta(minutes=11)
    monkeypatch.setattr(control, "now", lambda: later)

    resp = _approve(client, plan)
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "PLAN_EXPIRED"
    fetched = client.get(f"{PLANS}/{plan['plan_id']}", headers=MEMBER).json()
    assert fetched["status"] == "expired"
    assert _commands(client) == []


def test_a_plan_approved_but_not_started_in_time_expires_before_running(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _create(client, [LIGHT_OFF])
    assert _approve(client, plan).status_code == 200
    control = client.app.state.control
    later = control.now() + timedelta(minutes=11)
    monkeypatch.setattr(control, "now", lambda: later)

    resp = _execute(client, plan["plan_id"])
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "PLAN_EXPIRED"
    assert _commands(client) == []


# ---- tampering and revalidation ----------------------------------------------------------------


def test_a_modified_stored_plan_is_blocked_before_any_command(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    _approve(client, plan)
    stored = client.app.state.plans._store._plans[
        (HOME_ID, plan["plan_id"])
    ]  # simulated DB tampering
    stored.steps[0] = stored.steps[0].model_copy(update={"value": True})

    resp = _execute(client, plan["plan_id"])
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "PLAN_MODIFIED"
    assert _commands(client) == []


def test_an_offline_device_blocks_the_whole_plan_before_anything_is_sent(
    client: TestClient,
) -> None:
    plan = _create(client, [LIVING_LIGHT_ON, BEDROOM_LIGHT_ON])
    _approve(client, plan)
    _simulate(client, "dev-bedroom-light", "offline")

    resp = _execute(client, plan["plan_id"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "blocked"
    assert "DEVICE_OFFLINE" in body["blocked_reason"]
    assert [r["status"] for r in body["results"]] == ["not_run", "not_run"]
    assert _commands(client) == []  # the living room light was not switched either


# ---- sensitive actions -------------------------------------------------------------------------


def test_a_plan_with_a_sensitive_step_needs_an_owner_to_approve(client: TestClient) -> None:
    plan = _create(client, [FRONT_LOCK_OPEN], user=MEMBER)
    assert plan["status"] == "needs_confirmation"
    refused = _approve(client, plan, user=MEMBER)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "OWNER_REQUIRED"


def test_a_sensitive_step_still_waits_for_owner_confirmation_and_stops_the_plan(
    client: TestClient,
) -> None:
    plan = _create(client, [FRONT_LOCK_OPEN], user=OWNER)
    _approve(client, plan, user=OWNER)

    body = _execute(client, plan["plan_id"], user=OWNER).json()
    assert body["status"] == "stopped"
    assert body["results"][0]["status"] == "awaiting_confirmation"
    assert body["results"][0]["reason"] == "CONFIRMATION_REQUIRED"
    commands = _commands(client)
    assert len(commands) == 1
    assert commands[0].status.value == "awaiting_confirmation"  # the lock has not moved


def test_a_model_proposed_unlock_before_a_safe_step_stops_the_plan_and_runs_nothing_after(
    client: TestClient,
) -> None:
    # The model may put the unlock first and a harmless step after it; the stop must cover both.
    plan = _create(client, [FRONT_LOCK_OPEN, LIVING_LIGHT_ON], user=OWNER)
    _approve(client, plan, user=OWNER)

    body = _execute(client, plan["plan_id"], user=OWNER).json()
    assert body["status"] == "stopped"
    assert [r["status"] for r in body["results"]] == ["awaiting_confirmation", "not_run"]
    commands = _commands(client)
    assert [c.device_id for c in commands] == ["dev-front-lock"]
    assert commands[0].status.value == "awaiting_confirmation"


# ---- partial failure ---------------------------------------------------------------------------


def test_an_unverified_step_stops_the_run_and_reports_the_rest_as_not_run(
    client: TestClient,
) -> None:
    plan = _create(client, [LIVING_LIGHT_ON, BEDROOM_LIGHT_ON, CURTAIN_50])
    _approve(client, plan)
    _simulate(client, "dev-bedroom-light", "silent")

    body = _execute(client, plan["plan_id"]).json()
    assert body["status"] == "stopped"
    assert [r["status"] for r in body["results"]] == ["succeeded", "stopped", "not_run"]
    assert body["results"][1]["reason"] == "NOT_VERIFIED"
    assert body["verified"] == 1 and body["total"] == 3
    assert all(r.device_id != "dev-living-curtain" for r in _commands(client))


# ---- unit-level guarantees -------------------------------------------------------------------


def test_digest_does_not_depend_on_the_timezone_used_to_write_expiry() -> None:
    from datetime import UTC, datetime, timedelta, timezone

    from smarthome.control.plans import PlanStep

    steps = [PlanStep(device_id="d", device_name="n", capability="on_off", value=True)]
    instant = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    same_instant = instant.astimezone(timezone(timedelta(hours=7)))
    assert plan_digest("p", "h", "u", instant, steps) == plan_digest(
        "p", "h", "u", same_instant, steps
    )


def test_memory_store_compare_and_set_refuses_a_stale_status() -> None:
    import asyncio
    from datetime import UTC, datetime

    from smarthome.control.plans import PlanStatus, PlanStep, StoredPlan

    now = datetime(2026, 12, 9, tzinfo=UTC)
    step = PlanStep(device_id="d", device_name="n", capability="on_off", value=True)
    plan = StoredPlan(
        id="p1",
        home_id=HOME_ID,
        status=PlanStatus.APPROVED,
        created_by="u",
        created_at=now,
        expires_at=now,
        steps=[step],
        digest="0" * 64,
    )

    async def run() -> tuple[bool, bool]:
        store = MemoryPlanStore()
        await store.create(plan)
        executing = plan.model_copy(update={"status": PlanStatus.EXECUTING})
        first = await store.save_if(executing, PlanStatus.APPROVED)
        second = await store.save_if(executing, PlanStatus.APPROVED)  # already moved on
        return first, second

    assert asyncio.run(run()) == (True, False)


# ---- state-aware execution (V6 CP1) ----------------------------------------------------------

FRONT_LOCK_LOCKED = {"device_id": "dev-front-lock", "capability": "lock", "value": "locked"}


def test_a_step_reached_in_the_requested_state_is_not_sent(client: TestClient) -> None:
    plan = _create(client, [LIGHT_OFF])
    assert _approve(client, plan).status_code == 200
    # Someone else dims the light to the approved value before the plan runs.
    set_resp = client.post(
        f"{BASE}/commands",
        json={"device_id": "dev-living-light", "capability": "brightness", "value": 40},
        headers=OWNER,
    )
    assert set_resp.status_code == 202, set_resp.text
    # While that command is in progress the device is busy, so the plan must wait for it to finish.
    _wait_until_settled(client, set_resp.json()["id"])
    commands_before = len(_commands(client))

    body = _execute(client, plan["plan_id"]).json()

    assert body["status"] == "succeeded", body["results"]
    assert body["results"][0]["status"] == "already_satisfied"
    assert body["results"][0]["command_id"] is None
    assert len(_commands(client)) == commands_before  # no command was created for the step


def test_a_mixed_plan_stores_only_the_steps_that_change_state(client: TestClient) -> None:
    plan = _create(client, [FRONT_LOCK_LOCKED, LIGHT_OFF])
    assert plan["can_run"] is True
    flags = {step["device_id"]: step["already_satisfied"] for step in plan["steps"]}
    assert flags == {"dev-front-lock": True, "dev-living-light": False}

    assert _approve(client, plan).status_code == 200
    body = _execute(client, plan["plan_id"]).json()

    assert [result["position"] for result in body["results"]] == [1]
    assert body["results"][0]["status"] == "succeeded"
    assert body["results"][0]["command_id"] is not None


def test_a_request_that_is_already_satisfied_is_never_stored_as_a_plan(client: TestClient) -> None:
    reply = _create_raw(client, [FRONT_LOCK_LOCKED])
    assert reply["status"] == "answered" and reply["digest"] is None
    assert reply["steps"][0]["already_satisfied"] is True


def _create_raw(client: TestClient, steps: list[dict[str, Any]]) -> dict:
    _use_plan_steps(client, steps)
    resp = client.post(PLANS, json={"message": EXAMPLE}, headers=MEMBER)
    assert resp.status_code == 200, resp.text
    return resp.json()
