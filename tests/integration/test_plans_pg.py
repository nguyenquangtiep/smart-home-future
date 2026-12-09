"""Plan approval and execution over PostgreSQL (P0-15B).

A stored plan survives a restart and is still approved against the same digest; a demoted member
loses the right to run it on the very next request; the database refuses a stale status change;
and a plan cut off by a restart is closed as interrupted. Needs SMARTHOME_TEST_DATABASE_URL.
"""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from auth_helpers import SECOND_HOME, Stack, add_second_home
from test_auth_api import PASSWORDS, World, email_of

from smarthome.agent.llm import Completion
from smarthome.control.plans import PlanStatus, PlanStep, PlanStepResult, StoredPlan, plan_digest
from smarthome.demo_home import HOME_ID
from smarthome.persistence.plan_store import PostgresPlanStore

H = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{H}/plans"
NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)
LIGHT_OFF = {"device_id": "dev-living-light", "capability": "on_off", "value": False}


class ScriptedProvider:
    # Production provider metadata: the registry accepts only anthropic or gemini.
    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self.complete(system, user))

    def complete(self, system: str, user: str) -> str:
        return json.dumps({"status": "plan", "summary": "Thử", "steps": [LIGHT_OFF]})


@pytest.fixture
def plan_stack(stack: Stack) -> Iterator[Stack]:
    add_second_home(stack.dsn)
    for role in ("owner", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role)
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    yield stack


def _create(world: World, role: str = "member") -> dict[str, Any]:
    world.app.state.planner_provider = ScriptedProvider()
    resp = world.api(role).post(PLANS, json={"message": "Tắt đèn phòng khách"})
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def test_a_stored_plan_is_approved_after_a_restart_against_the_same_digest(
    plan_stack: Stack,
) -> None:
    first = World(plan_stack).start()
    try:
        created = _create(first)
        plan_id, digest = created["plan_id"], created["digest"]
    finally:
        first.stop()

    second = World(plan_stack).start()
    try:
        member = second.api("member")
        assert member.get(f"{PLANS}/{plan_id}").json()["status"] == "pending_approval"
        approved = member.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest})
        assert approved.status_code == 200, approved.text
        done = member.post(f"{PLANS}/{plan_id}/execute")
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "succeeded"
        again = member.post(f"{PLANS}/{plan_id}/execute")
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "PLAN_ALREADY_EXECUTED"
    finally:
        second.stop()


def test_a_member_demoted_after_approval_cannot_read_or_run_the_plan(plan_stack: Stack) -> None:
    world = World(plan_stack).start()
    try:
        created = _create(world)
        plan_id, digest = created["plan_id"], created["digest"]
        member = world.api("member")
        assert member.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}).status_code == 200

        member_id = plan_stack.rows("SELECT id FROM users WHERE email = %s", email_of("member"))[0][
            "id"
        ]
        changed = world.api("owner").request(
            "PATCH", f"{H}/members/{member_id}", json={"role": "guest"}
        )
        assert changed.status_code == 200, changed.text

        run = member.post(f"{PLANS}/{plan_id}/execute")
        assert run.status_code == 403
        assert run.json()["detail"]["code"] == "FORBIDDEN_ROLE"
        assert member.get(f"{PLANS}/{plan_id}").status_code == 403
        # Nothing was sent: the owner's view of the plan is still approved, with no results.
        assert world.api("owner").get(f"{PLANS}/{plan_id}").json()["status"] == "approved"
    finally:
        world.stop()


def test_the_database_refuses_a_stale_status_change_and_closes_executing_plans(
    plan_stack: Stack,
) -> None:
    async def scenario() -> None:
        store = await PostgresPlanStore.open(plan_stack.dsn)
        try:
            steps = [
                PlanStep(
                    device_id="dev-living-light",
                    device_name="Đèn",
                    capability="on_off",
                    value=False,
                )
            ]
            digest = plan_digest(
                "plan-pg-1", HOME_ID, "user-owner", NOW + timedelta(minutes=10), steps
            )
            plan = StoredPlan(
                id="plan-pg-1",
                home_id=HOME_ID,
                status=PlanStatus.APPROVED,
                created_by="user-owner",
                created_at=NOW,
                expires_at=NOW + timedelta(minutes=10),
                steps=steps,
                digest=digest,
                results=[PlanStepResult(position=1)],
            )
            await store.create(plan)
            loaded = await store.get(HOME_ID, "plan-pg-1")
            assert loaded is not None
            # The digest recomputed from the database row matches the one approved earlier.
            assert (
                plan_digest(
                    loaded.id, loaded.home_id, loaded.created_by, loaded.expires_at, loaded.steps
                )
                == digest
            )

            executing = loaded.model_copy(update={"status": PlanStatus.EXECUTING})
            assert await store.save_if(executing, PlanStatus.APPROVED) is True
            assert await store.save_if(executing, PlanStatus.APPROVED) is False

            assert "plan-pg-1" in await store.interrupt_executing(NOW)
            closed = await store.get(HOME_ID, "plan-pg-1")
            assert closed is not None and closed.status is PlanStatus.INTERRUPTED
        finally:
            await store.close()

    asyncio.run(scenario())
