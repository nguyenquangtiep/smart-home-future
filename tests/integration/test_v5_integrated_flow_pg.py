"""V5 integrated flow over PostgreSQL: Vietnamese request -> plan -> digest-bound approval
-> execution -> verified simulator state -> command history and audit -> persistent AI record
-> governance metric.

Uses real login and a deterministic scripted planner (no live LLM). Synthetic household data only.
Needs SMARTHOME_TEST_DATABASE_URL.
"""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from auth_helpers import SECOND_HOME, Stack, add_second_home
from test_auth_api import PASSWORDS, World, email_of

from smarthome.agent.llm import Completion
from smarthome.control.policy import POLICY_VERSION
from smarthome.demo_home import HOME_ID

H = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{H}/plans"
MESSAGE_SINGLE = "Bật đèn phòng khách giúp tôi"
MESSAGE_MULTI = "Bật đèn phòng khách và đèn phòng ngủ"
SECRET_MARKER = "MARKER-RAW-PROMPT-5521"
REPLY_SUMMARY = "Bật hai đèn trong nhà"


class ScriptedPlanner:
    """Stands in for the model: returns a fixed, schema-valid proposal. No network."""

    name = "gemini"  # production metadata: the registry accepts only anthropic or gemini
    model = "gemini-3.5-flash-lite"

    def __init__(self, steps: list[dict[str, Any]]) -> None:
        self._steps = steps

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self.complete(system, user))

    def complete(self, system: str, user: str) -> str:
        payload = {"status": "plan", "summary": REPLY_SUMMARY, "steps": self._steps}
        return json.dumps(payload)


LIVING_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
BEDROOM_ON = {"device_id": "dev-bedroom-light", "capability": "on_off", "value": True}
LOCK_OPEN = {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}


@pytest.fixture
def flow_stack(stack: Stack) -> Iterator[Stack]:
    add_second_home(stack.dsn)
    for role in ("owner", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role)
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    yield stack


def _plan(world: World, message: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    world.app.state.planner_provider = ScriptedPlanner(steps)
    resp = world.api("member").post(PLANS, json={"message": message})
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _capability_value(world: World, device_id: str, kind: str) -> object:
    device = world.api("owner").get(f"{H}/devices/{device_id}").json()
    for capability in device["capabilities"]:
        if capability["kind"] == kind:
            return capability["value"]
    raise AssertionError(f"no {kind} capability on {device_id}")


def _device_on_off(world: World, device_id: str) -> object:
    return _capability_value(world, device_id, "on_off")


def test_single_device_request_is_approved_executed_and_recorded(flow_stack: Stack) -> None:
    world = World(flow_stack).start()
    try:
        before = _device_on_off(world, "dev-living-light")
        created = _plan(world, MESSAGE_SINGLE, [LIVING_ON])
        assert created["status"] == "ready", created
        plan_id, digest = created["plan_id"], created["digest"]

        member = world.api("member")
        approved = member.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest})
        assert approved.status_code == 200, approved.text
        done = member.post(f"{PLANS}/{plan_id}/execute")
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "succeeded"

        assert before is False
        assert _device_on_off(world, "dev-living-light") is True  # verified simulator state
        again = member.post(f"{PLANS}/{plan_id}/execute")
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "PLAN_ALREADY_EXECUTED"
    finally:
        world.stop()


def test_multi_device_request_runs_every_step_only_after_approval(flow_stack: Stack) -> None:
    world = World(flow_stack).start()
    try:
        created = _plan(world, MESSAGE_MULTI, [LIVING_ON, BEDROOM_ON])
        plan_id, digest = created["plan_id"], created["digest"]
        assert len(created["steps"]) == 2
        # Nothing has changed until a person approves and runs the plan.
        assert _device_on_off(world, "dev-bedroom-light") is False

        member = world.api("member")
        assert member.post(f"{PLANS}/{plan_id}/execute").status_code != 200  # not approved yet
        assert member.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}).status_code == 200
        done = member.post(f"{PLANS}/{plan_id}/execute")
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "succeeded"
        assert _device_on_off(world, "dev-living-light") is True
        assert _device_on_off(world, "dev-bedroom-light") is True
    finally:
        world.stop()


def test_wrong_digest_cannot_approve_a_plan(flow_stack: Stack) -> None:
    world = World(flow_stack).start()
    try:
        created = _plan(world, MESSAGE_SINGLE, [LIVING_ON])
        forged = "0" * 64
        resp = world.api("member").post(
            f"{PLANS}/{created['plan_id']}/approve", json={"digest": forged}
        )
        assert resp.status_code in (409, 422), resp.text
        assert _device_on_off(world, "dev-living-light") is False
    finally:
        world.stop()


def test_sensitive_lock_action_is_not_run_without_confirmation(flow_stack: Stack) -> None:
    world = World(flow_stack).start()
    try:
        created = _plan(world, "Mở khóa cửa trước", [LOCK_OPEN])
        # The policy marks lock changes as needing confirmation; the plan must not be "ready".
        assert created["status"] == "needs_confirmation", created
        plan_id = created["plan_id"]
        run = world.api("member").post(f"{PLANS}/{plan_id}/execute")
        assert run.status_code != 200 or run.json()["status"] != "succeeded", run.text
        assert _capability_value(world, "dev-front-lock", "lock") == "locked"
        assert world.api("owner").get(f"{PLANS}/{plan_id}").json()["status"] != "succeeded"
    finally:
        world.stop()


def test_records_reach_history_audit_and_governance_without_raw_text(flow_stack: Stack) -> None:
    world = World(flow_stack).start()
    try:
        created = _plan(world, f"{MESSAGE_MULTI} {SECRET_MARKER}", [LIVING_ON, BEDROOM_ON])
        plan_id, digest = created["plan_id"], created["digest"]
        member = world.api("member")
        member.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest})
        assert member.post(f"{PLANS}/{plan_id}/execute").status_code == 200

        owner = world.api("owner")
        history = owner.get(f"{H}/command-history?limit=50").json()
        commands = [
            item
            for item in history["items"]
            if item["device_id"] in ("dev-living-light", "dev-bedroom-light")
        ]
        assert len(commands) >= 2
        assert all(item["status"] == "succeeded" for item in commands)

        audit = owner.get(f"{H}/audit").json()
        assert any(event["command_id"] for event in audit)

        listing = owner.get(f"{H}/ai-interactions").json()["items"]
        linked = [item for item in listing if item["plan_id"] == plan_id]
        assert len(linked) == 1
        assert linked[0]["policy_version"] == POLICY_VERSION

        rows = flow_stack.rows("SELECT * FROM ai_interactions WHERE plan_id = %s", plan_id)
        assert len(rows) == 1
        raw = json.dumps(rows[0], default=str, ensure_ascii=False)
        assert SECRET_MARKER not in raw  # the request text is never stored
        assert REPLY_SUMMARY not in raw  # nor the model reply

        summary = owner.get(f"{H}/ai-interactions/summary").json()
        assert summary["stored_plan_count"] == 1
        outcomes = {row["status"]: row["count"] for row in summary["stored_plan_outcomes"]}
        assert outcomes.get("succeeded") == 1
        assert summary["retention_enforcement"] == "manual"
        assert SECRET_MARKER not in json.dumps(summary)
    finally:
        world.stop()
