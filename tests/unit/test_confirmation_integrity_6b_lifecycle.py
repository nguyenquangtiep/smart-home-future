"""Confirmation integrity for server-held plans (ADR 0015, sections 13.1 and 15.8).

Each test goes through the normal application entry points (the plans API or the chat planner)
and checks two things: the refused action sends no device command, and the stored plan keeps its
lifecycle status. Concurrency here is proven only for the in-memory store on one event loop. A
PostgreSQL conditional update is not exercised by these tests; that proof is a release blocker
(see the Phase 6B evaluation report, section 14.11).
"""

import asyncio
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_plan_execution import (  # noqa: F401 - shared helpers and fixture
    BASE,
    LIGHT_OFF,
    MEMBER,
    OWNER,
    PLANS,
    _approve,
    _commands,
    _create,
    _execute,
    _use_plan_steps,
    client,
)

from smarthome.control import plans as plans_module
from smarthome.control.plans import plan_digest
from smarthome.control.policy import Actor, Outcome, Role
from smarthome.demo_home import HOME_ID


def _plan_body(client: TestClient, plan_id: str) -> dict[str, Any]:  # noqa: F811
    return client.get(f"{PLANS}/{plan_id}", headers=OWNER).json()


def _actor(role: Role, user_id: str = "user-member") -> Actor:
    return Actor(user_id=user_id, home_id=HOME_ID, role=role)


def test_a_replayed_approval_after_a_successful_run_is_refused_and_sends_nothing(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    assert _execute(client, plan["plan_id"], user=MEMBER).status_code == 200
    commands_after_run = len(_commands(client))

    replay = _approve(client, plan, user=MEMBER)

    assert replay.status_code == 409, replay.text
    assert replay.json()["detail"]["code"] == "PLAN_NOT_PENDING"
    assert len(_commands(client)) == commands_after_run
    assert _plan_body(client, plan["plan_id"])["status"] == "succeeded"


def test_a_duplicate_approval_of_a_pending_plan_is_refused_and_the_plan_runs_once(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))

    second = _approve(client, plan, user=MEMBER)
    assert second.status_code == 409, second.text
    assert second.json()["detail"]["code"] == "PLAN_NOT_PENDING"
    assert len(_commands(client)) == before  # the second approval sent nothing

    assert _execute(client, plan["plan_id"], user=MEMBER).status_code == 200
    assert len(_commands(client)) == before + 1  # one step, one command


def test_concurrent_runs_of_one_approved_plan_send_one_command_per_step(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))
    plans = client.app.state.plans
    actor = _actor(Role.MEMBER)

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                *(plans.execute(actor, plan["plan_id"]) for _ in range(3)),
                return_exceptions=True,
            )
        )

    outcomes = client.portal.call(race)

    succeeded = [o for o in outcomes if not isinstance(o, Exception)]
    refused = [o for o in outcomes if isinstance(o, Exception)]
    assert len(succeeded) == 1  # exactly one claim wins
    assert all(
        getattr(e, "code", "") in {"PLAN_IN_PROGRESS", "PLAN_ALREADY_EXECUTED", "PLAN_NOT_APPROVED"}
        for e in refused
    )
    assert len(_commands(client)) == before + 1  # one step sent once, never three times


def test_the_owner_cannot_approve_a_pending_plan_created_by_a_member(client: TestClient) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    before = len(_commands(client))

    response = _approve(client, plan, user=OWNER)

    assert response.status_code in (403, 404), response.text
    assert _plan_body(client, plan["plan_id"])["status"] == "pending_approval"
    assert len(_commands(client)) == before


def test_a_plan_of_another_home_cannot_be_approved_or_run_through_this_home(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    before = len(_commands(client))
    other = f"/api/v1/homes/home-other/plans/{plan['plan_id']}"

    approve = client.post(f"{other}/approve", json={"digest": plan["digest"]}, headers=OWNER)
    run = client.post(f"{other}/execute", headers=OWNER)

    assert approve.status_code in (403, 404), approve.text
    assert run.status_code in (403, 404), run.text
    assert _plan_body(client, plan["plan_id"])["status"] == "pending_approval"
    assert len(_commands(client)) == before


def test_an_approval_with_a_digest_of_altered_steps_is_refused(client: TestClient) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    altered = [{**step, "value": 10} for step in plan["steps"]]
    stale_digest = plan_digest(
        plan["plan_id"],
        HOME_ID,
        "user-member",
        datetime.fromisoformat(plan["expires_at"]),
        plan_steps_from(altered),
        None,
    )
    before = len(_commands(client))

    response = _approve(client, plan, user=MEMBER, digest=stale_digest)

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "PLAN_MODIFIED"
    assert _plan_body(client, plan["plan_id"])["status"] == "pending_approval"
    assert len(_commands(client)) == before


def test_an_approval_with_a_digest_of_added_exclusion_notes_is_refused(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    # The stored plan has no notes. A digest that covers a note the person never saw (an exclusion
    # or warning added on the client side) must not match, so approval is refused (ADR 0015, 4.3).
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    steps = plan_steps_from(plan["steps"])
    digest_with_extra_note = plan_digest(
        plan["plan_id"],
        HOME_ID,
        "user-member",
        datetime.fromisoformat(plan["expires_at"]),
        steps,
        ["Không tắt đèn phòng ngủ."],
    )
    assert digest_with_extra_note != plan["digest"]
    before = len(_commands(client))

    response = _approve(client, plan, user=MEMBER, digest=digest_with_extra_note)

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "PLAN_MODIFIED"
    assert _plan_body(client, plan["plan_id"])["status"] == "pending_approval"
    assert len(_commands(client)) == before


def test_a_member_whose_role_is_lowered_after_approval_cannot_run_the_plan(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    # The actor is resolved for each request, so the role used at run time is the current role.
    # Membership storage needs PostgreSQL; here the change is applied to the actor the service uses.
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))
    plans = client.app.state.plans

    async def run_as_guest() -> object:
        return await plans.execute(_actor(Role.GUEST), plan["plan_id"])

    with pytest.raises(Exception) as refused:  # noqa: PT011 - the refusal type is the contract
        client.portal.call(run_as_guest)

    assert getattr(refused.value, "http_status", 403) in (403, 409)
    assert len(_commands(client)) == before
    assert _plan_body(client, plan["plan_id"])["status"] in ("blocked", "approved")


def test_a_policy_that_denies_a_step_at_run_time_blocks_the_whole_plan(  # noqa: F811
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))

    def deny_everything(actor: object, device: object, request: object, view: object) -> object:
        reason = SimpleNamespace(code="POLICY_CHANGED", message="policy changed")
        return SimpleNamespace(outcome=Outcome.DENY, reasons=[reason])

    # A policy changed after approval: the run calls the policy again and must refuse.
    monkeypatch.setattr(plans_module, "evaluate", deny_everything)

    body = _execute(client, plan["plan_id"], user=MEMBER)

    assert body.status_code == 200, body.text
    assert body.json()["status"] == "blocked"
    assert body.json()["blocked_reason"] == "POLICY_CHANGED"
    assert len(_commands(client)) == before  # nothing was sent


def test_confirmation_without_an_offer_creates_no_plan_and_sends_nothing(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    # Nothing was offered, so an acceptance such as "yes, do it" has nothing to confirm.
    _use_plan_steps(client, [LIGHT_OFF])
    before = len(_commands(client))

    response = client.post(PLANS, json={"message": "Có, làm đi."}, headers=MEMBER)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] != "ready"
    assert body["digest"] is None
    assert body["can_run"] is False
    assert len(_commands(client)) == before


def plan_steps_from(steps: list[dict[str, Any]]) -> list[Any]:
    """Rebuild the stored step objects from API rows, for digest comparisons in the tests."""
    from smarthome.control.plans import PlanStep

    return [PlanStep.model_validate(step) for step in steps]
