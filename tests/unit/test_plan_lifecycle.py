"""V6 plan lifecycle: a cancellation withdraws the plan it references, and only that plan.

These tests check the stored plan, not only the conversational reply: after a cancellation the
plan must be refused for approval and for running, and no device command may exist. Withdrawal
is authorized by the server: the reference comes from a context token the server signed for this
household and session, never from the model or from free text.
"""

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_conversational_contract import ORIGIN, ScriptedProvider, _reply
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.plan import PlanResult
from smarthome.api.routes.plans import CANCEL_NO_TARGET, CANCEL_WITHDRAWN
from smarthome.control.plans import PlanStatus, PlanStep, PlanStore, StoredPlan
from smarthome.control.policy import Actor
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind, Role

client = _contract_client

BASE = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{BASE}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
LIVING_LIGHT = "Bật đèn phòng khách giúp tôi."
BEDROOM_LIGHT = "Bật đèn phòng ngủ giúp tôi."
CANCEL = "Thôi, hủy đi."
PRICE_QUESTION = "Nên làm gì cho đỡ bí nhỉ?"  # an open question: the model answers it
ROOM_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
BEDROOM_LIGHT_ON = {"device_id": "dev-bedroom-light", "capability": "on_off", "value": True}


def _post(client: TestClient, message: str, headers: dict[str, str], prior: dict | None = None):
    body: dict[str, Any] = {"message": message}
    if prior is not None:
        # The client sends back what the previous reply returned: its context and token.
        body["context"] = prior["context"]
        body["context_token"] = prior["context_token"]
    resp = client.post(PLANS, json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _stored(client: TestClient, plan_id: str, headers: dict[str, str] = OWNER) -> dict[str, Any]:
    resp = client.get(f"{PLANS}/{plan_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _approve(client: TestClient, plan: dict, headers=OWNER, replaces: str | None = None):
    body: dict[str, Any] = {"digest": plan["digest"]}
    if replaces is not None:
        body["replaces_plan_id"] = replaces
    return client.post(f"{PLANS}/{plan['plan_id']}/approve", json=body, headers=headers)


def _execute(client: TestClient, plan_id: str, headers=OWNER):
    return client.post(f"{PLANS}/{plan_id}/execute", headers=headers)


def _commands(client: TestClient) -> list[Any]:
    return list(client.portal.call(client.app.state.control.list_commands, HOME_ID, 200))


def _pending(client: TestClient, message: str = LIVING_LIGHT, headers=OWNER) -> dict[str, Any]:
    result = _post(client, message, headers)
    assert result["can_run"] is True and result["digest"], result
    return result


# ---- explicit cancellation of the linked plan --------------------------------------------------


def test_an_explicit_cancellation_withdraws_the_linked_plan(client: TestClient) -> None:
    plan = _pending(client)
    cancelled = _post(client, CANCEL, OWNER, prior=plan)
    assert cancelled["withdrawn_plan_id"] == plan["plan_id"]
    assert cancelled["summary"] == CANCEL_WITHDRAWN
    assert _stored(client, plan["plan_id"])["status"] == "rejected"


def test_a_withdrawn_plan_can_be_neither_approved_nor_run(client: TestClient) -> None:
    plan = _pending(client)
    _post(client, CANCEL, OWNER, prior=plan)
    approve = _approve(client, plan)
    assert approve.status_code == 409 and approve.json()["detail"]["code"] == "PLAN_NOT_PENDING"
    run = _execute(client, plan["plan_id"])
    assert run.status_code == 409 and run.json()["detail"]["code"] == "PLAN_WITHDRAWN"
    assert _stored(client, plan["plan_id"])["status"] == "rejected"
    assert _commands(client) == []  # neither the plan nor the cancellation created a command


def test_a_cancellation_without_a_linked_plan_touches_nothing_and_says_so(
    client: TestClient,
) -> None:
    plan = _pending(client)
    # No context: the cancellation has no verified reference, so nothing is guessed.
    reply = _post(client, CANCEL, OWNER)
    assert reply["withdrawn_plan_id"] is None
    assert reply["summary"] == CANCEL_NO_TARGET
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


def test_a_reference_altered_by_the_client_is_refused(client: TestClient) -> None:
    plan = _pending(client)
    other_plan_id = "0" * 32
    forged = {**plan, "context": {**plan["context"], "plan_id": other_plan_id}}
    reply = _post(client, CANCEL, OWNER, prior=forged)
    # The token no longer matches the altered context: the reference is discarded.
    assert reply["withdrawn_plan_id"] is None
    assert reply["summary"] == CANCEL_NO_TARGET
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


# ---- an answer and an unrelated request never withdraw a plan -----------------------------------


def test_an_answer_alone_keeps_the_plan_pending_and_a_later_cancellation_still_finds_it(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply("answer", "Điều hòa đang đặt 28 độ.")
    )
    plan = _pending(client)
    answer = _post(client, PRICE_QUESTION, OWNER, prior=plan)
    assert answer["status"] == "answered" and answer["withdrawn_plan_id"] is None
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"
    # The reference survived the answer, server-signed; the later cancellation finds the plan.
    cancelled = _post(client, CANCEL, OWNER, prior=answer)
    assert cancelled["withdrawn_plan_id"] == plan["plan_id"]
    assert _stored(client, plan["plan_id"])["status"] == "rejected"


def test_a_new_plan_does_not_withdraw_an_unrelated_pending_plan(client: TestClient) -> None:
    first = _pending(client, LIVING_LIGHT)
    second = _pending(client, BEDROOM_LIGHT)
    assert second["plan_id"] != first["plan_id"]
    assert _stored(client, first["plan_id"])["status"] == "pending_approval"
    # Still approvable: the person decides it on its own.
    assert _approve(client, first).status_code == 200


# ---- confirmed replacement -------------------------------------------------------------------


def test_a_confirmed_replacement_withdraws_only_the_named_plan(client: TestClient) -> None:
    old = _pending(client, LIVING_LIGHT)
    unrelated = _pending(client, BEDROOM_LIGHT)
    new = _pending(client, LIVING_LIGHT)
    approved = _approve(client, new, replaces=old["plan_id"])
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert _stored(client, old["plan_id"])["status"] == "rejected"
    assert _approve(client, old).json()["detail"]["code"] == "PLAN_NOT_PENDING"
    assert _stored(client, unrelated["plan_id"])["status"] == "pending_approval"


def test_a_refused_replacement_withdraws_nothing(client: TestClient) -> None:
    old = _pending(client, LIVING_LIGHT)
    new = _pending(client, LIVING_LIGHT)
    wrong = client.post(
        f"{PLANS}/{new['plan_id']}/approve",
        json={"digest": "0" * 64, "replaces_plan_id": old["plan_id"]},
        headers=OWNER,
    )
    assert wrong.status_code == 409 and wrong.json()["detail"]["code"] == "PLAN_MODIFIED"
    assert _stored(client, old["plan_id"])["status"] == "pending_approval"
    assert _stored(client, new["plan_id"])["status"] == "pending_approval"


def test_a_plan_cannot_replace_itself(client: TestClient) -> None:
    plan = _pending(client)
    refused = _approve(client, plan, replaces=plan["plan_id"])
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "PLAN_REPLACES_SELF"
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


def test_a_plan_of_another_member_cannot_be_replaced_by_me(client: TestClient) -> None:
    theirs = _pending(client, LIVING_LIGHT, headers=MEMBER)
    mine = _pending(client, BEDROOM_LIGHT, headers=OWNER)
    refused = _approve(client, mine, replaces=theirs["plan_id"])
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "PLAN_NOT_OWNER"
    assert _stored(client, theirs["plan_id"], MEMBER)["status"] == "pending_approval"
    assert _stored(client, mine["plan_id"])["status"] == "pending_approval"


# ---- other people, households and demo visitors ------------------------------------------------


def test_another_member_cannot_withdraw_my_plan_with_my_context(client: TestClient) -> None:
    plan = _pending(client, LIVING_LIGHT, headers=OWNER)
    # The context is bound to the owner's identity; a member presenting it gets no reference.
    reply = _post(client, CANCEL, MEMBER, prior=plan)
    assert reply["withdrawn_plan_id"] is None
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"
    direct = client.post(f"{PLANS}/{plan['plan_id']}/reject", headers=MEMBER)
    assert direct.status_code == 403 and direct.json()["detail"]["code"] == "PLAN_NOT_OWNER"


def test_a_plan_of_another_household_is_invisible_to_the_cancellation(client: TestClient) -> None:
    plans = client.app.state.plans
    other_home = Actor(user_id="user-owner", home_id="home-other", role=Role.OWNER)
    steps = [
        PlanStep(
            device_id="dev-living-light",
            device_name="Đèn",
            capability=CapabilityKind("on_off"),
            value=True,
        )
    ]
    plan = client.portal.call(
        plans.register,
        Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER),
        "a" * 32,
        steps,
    )
    with pytest.raises(Exception) as refused:
        client.portal.call(plans.reject, other_home, plan.id)
    assert getattr(refused.value, "code", None) == "NOT_FOUND"
    assert _stored(client, plan.id)["status"] == "pending_approval"


def test_a_demo_visitor_cannot_withdraw_another_visitors_plan(client: TestClient) -> None:
    plans = client.app.state.plans
    steps = [
        PlanStep(
            device_id="dev-living-light",
            device_name="Đèn",
            capability=CapabilityKind("on_off"),
            value=True,
        )
    ]
    visitor_a = Actor(
        user_id="user-owner",
        home_id=HOME_ID,
        role=Role.OWNER,
        demo_session=True,
        demo_binding="a" * 64,
    )
    visitor_b = Actor(
        user_id="user-owner",
        home_id=HOME_ID,
        role=Role.OWNER,
        demo_session=True,
        demo_binding="b" * 64,
    )
    plan = client.portal.call(plans.register, visitor_a, "b" * 32, steps)
    with pytest.raises(Exception) as refused:
        client.portal.call(plans.reject, visitor_b, plan.id)
    assert getattr(refused.value, "code", None) == "NOT_FOUND"
    still = client.portal.call(plans.get, visitor_a, plan.id)
    assert still.status is PlanStatus.PENDING_APPROVAL


# ---- states that cannot be withdrawn -----------------------------------------------------------


def test_an_approved_plan_that_has_not_run_can_be_withdrawn(client: TestClient) -> None:
    plan = _pending(client)
    assert _approve(client, plan).status_code == 200
    withdrawn = client.post(f"{PLANS}/{plan['plan_id']}/reject", headers=OWNER)
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "rejected"
    assert _execute(client, plan["plan_id"]).json()["detail"]["code"] == "PLAN_WITHDRAWN"
    assert _commands(client) == []


def test_a_running_plan_cannot_be_withdrawn(client: TestClient) -> None:
    plan = _pending(client)
    assert _approve(client, plan).status_code == 200
    store: PlanStore = client.app.state.plans._store
    running = client.portal.call(store.get, HOME_ID, plan["plan_id"])
    assert running is not None
    claimed = running.model_copy(update={"status": PlanStatus.EXECUTING})
    assert client.portal.call(store.save_if, claimed, PlanStatus.APPROVED)
    refused = client.post(f"{PLANS}/{plan['plan_id']}/reject", headers=OWNER)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "PLAN_IN_PROGRESS"
    assert _stored(client, plan["plan_id"])["status"] == "executing"


def test_an_expired_plan_is_recorded_as_expired_and_cannot_be_withdrawn_or_approved(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _pending(client)
    control = client.app.state.control
    later = control.now() + timedelta(minutes=11)
    monkeypatch.setattr(control, "now", lambda: later)  # a fixed later instant
    refused = client.post(f"{PLANS}/{plan['plan_id']}/reject", headers=OWNER)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "PLAN_EXPIRED"
    assert _stored(client, plan["plan_id"])["status"] == "expired"
    assert _approve(client, plan).json()["detail"]["code"] == "PLAN_NOT_PENDING"


def test_a_cancellation_refused_by_expiry_says_so_and_claims_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _pending(client)
    control = client.app.state.control
    later = control.now() + timedelta(minutes=11)
    monkeypatch.setattr(control, "now", lambda: later)
    reply = _post(client, CANCEL, OWNER, prior=plan)
    assert reply["withdrawn_plan_id"] is None
    assert reply["summary"].startswith("Chưa hủy được kế hoạch")


# ---- races: the store decides once --------------------------------------------------------------


def test_approval_and_withdrawal_racing_on_one_plan_have_exactly_one_winner(
    client: TestClient,
) -> None:
    plan = _pending(client)
    plans = client.app.state.plans
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                plans.approve(actor, plan["plan_id"], plan["digest"]),
                plans.reject(actor, plan["plan_id"]),
                return_exceptions=True,
            )
        )

    approve_outcome, reject_outcome = client.portal.call(race)
    # Either order is valid: a withdrawal may follow an approval, and then both succeed. What
    # must hold is that each write was decided once, and the final record matches the last winner.
    final = _stored(client, plan["plan_id"])["status"]
    if isinstance(reject_outcome, StoredPlan):
        assert final == "rejected"
    else:
        assert final == "approved" and isinstance(approve_outcome, StoredPlan)
    assert _commands(client) == []


def test_two_runs_of_one_plan_claim_it_once(client: TestClient) -> None:
    plan = _pending(client)
    assert _approve(client, plan).status_code == 200
    plans = client.app.state.plans
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                plans.execute(actor, plan["plan_id"]),
                plans.execute(actor, plan["plan_id"]),
                return_exceptions=True,
            )
        )

    outcomes = client.portal.call(race)
    refused = [o for o in outcomes if isinstance(o, Exception)]
    assert len(refused) >= 1  # the second claim never runs the plan twice
    assert all(
        getattr(e, "code", "") in {"PLAN_IN_PROGRESS", "PLAN_ALREADY_EXECUTED", "PLAN_NOT_APPROVED"}
        for e in refused
    )


def test_the_plan_result_shape_tells_the_client_what_was_withdrawn() -> None:
    assert "withdrawn_plan_id" in PlanResult.model_fields
    assert PlanResult.model_fields["withdrawn_plan_id"].default is None


# ---- CP1: an ambiguous decline asks first; the answer decides ---------------------------------


from smarthome.agent.planner import KEEP_PLAN_TEXT, WITHDRAW_QUESTION  # noqa: E402
from smarthome.api.routes.plans import CANCEL_WITHDRAWN as _WITHDRAWN  # noqa: E402

DECLINE = "Để tôi tự bật sau, cảm ơn."


def test_an_ambiguous_decline_asks_before_withdrawing(client: TestClient) -> None:
    plan = _pending(client)
    asked = _post(client, DECLINE, OWNER, prior=plan)
    assert asked["status"] == "clarify" and asked["can_run"] is False
    assert asked["questions"] == [WITHDRAW_QUESTION]
    assert asked["withdrawn_plan_id"] is None
    assert (
        asked["context"]["withdraw_question"] is True
        and asked["context"]["plan_id"] == plan["plan_id"]
    )
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"
    assert _commands(client) == []


def test_an_affirmative_answer_withdraws_the_referenced_plan_only(client: TestClient) -> None:
    unrelated = _pending(client, BEDROOM_LIGHT)
    plan = _pending(client)
    asked = _post(client, DECLINE, OWNER, prior=plan)
    confirmed = _post(client, "Có", OWNER, prior=asked)
    assert confirmed["withdrawn_plan_id"] == plan["plan_id"]
    assert confirmed["summary"] == _WITHDRAWN
    assert _stored(client, plan["plan_id"])["status"] == "rejected"
    assert _stored(client, unrelated["plan_id"])["status"] == "pending_approval"
    assert _commands(client) == []


def test_a_negative_answer_keeps_the_plan_and_it_stays_approvable(client: TestClient) -> None:
    plan = _pending(client)
    asked = _post(client, DECLINE, OWNER, prior=plan)
    kept = _post(client, "Không", OWNER, prior=asked)
    assert kept["withdrawn_plan_id"] is None and kept["summary"] == KEEP_PLAN_TEXT
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"
    assert _approve(client, plan).status_code == 200
    assert _commands(client) == []


def test_an_unrelated_reply_to_the_question_does_not_withdraw(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(_reply("answer", "Trời đang mát."))
    plan = _pending(client)
    asked = _post(client, DECLINE, OWNER, prior=plan)
    other = _post(client, "Trời hôm nay thế nào nhỉ?", OWNER, prior=asked)
    assert other["withdrawn_plan_id"] is None
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


def test_a_forged_question_flag_cannot_start_a_withdrawal(client: TestClient) -> None:
    plan = _pending(client)
    # The client adds the question flag to the plan's context without the server's signature.
    forged = {**plan, "context": {**plan["context"], "withdraw_question": True}}
    reply = _post(client, "Có", OWNER, prior=forged)
    assert reply["withdrawn_plan_id"] is None
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


def test_another_member_cannot_answer_my_withdrawal_question(client: TestClient) -> None:
    plan = _pending(client)
    asked = _post(client, DECLINE, OWNER, prior=plan)
    reply = _post(client, "Có", MEMBER, prior=asked)
    assert reply["withdrawn_plan_id"] is None
    assert _stored(client, plan["plan_id"])["status"] == "pending_approval"


# ---- CP2: replacement is one unit ----------------------------------------------------------------


def test_a_replacement_that_loses_a_race_rolls_back_both_plans(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _pending(client, LIVING_LIGHT)
    new = _pending(client, BEDROOM_LIGHT)
    store = client.app.state.plans._store
    original = store.save_all_if

    async def withdrawn_meanwhile(writes):  # someone withdraws the new plan just before the write
        racer = await store.get(HOME_ID, new["plan_id"])
        assert racer is not None
        await store.save_if(
            racer.model_copy(update={"status": PlanStatus.REJECTED}), PlanStatus.PENDING_APPROVAL
        )
        return await original(writes)

    monkeypatch.setattr(store, "save_all_if", withdrawn_meanwhile)
    refused = _approve(client, new, replaces=old["plan_id"])
    assert refused.status_code == 409
    assert _stored(client, old["plan_id"])["status"] == "pending_approval"  # not withdrawn
    assert _stored(client, new["plan_id"])["status"] == "rejected"


def test_two_replacements_of_one_plan_have_exactly_one_winner(client: TestClient) -> None:
    old = _pending(client, LIVING_LIGHT)
    first = _pending(client, BEDROOM_LIGHT)
    second = _pending(client, LIVING_LIGHT)
    plans = client.app.state.plans
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                plans.approve(
                    actor, first["plan_id"], first["digest"], replaces_plan_id=old["plan_id"]
                ),
                plans.approve(
                    actor, second["plan_id"], second["digest"], replaces_plan_id=old["plan_id"]
                ),
                return_exceptions=True,
            )
        )

    outcomes = client.portal.call(race)
    assert sum(isinstance(o, StoredPlan) for o in outcomes) == 1
    assert _stored(client, old["plan_id"])["status"] == "rejected"
    approved = [p for p in (first, second) if _stored(client, p["plan_id"])["status"] == "approved"]
    assert len(approved) == 1
    assert _commands(client) == []


def test_a_replacement_racing_a_withdrawal_of_the_old_plan_stays_consistent(
    client: TestClient,
) -> None:
    old = _pending(client, LIVING_LIGHT)
    new = _pending(client, BEDROOM_LIGHT)
    plans = client.app.state.plans
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                plans.approve(
                    actor, new["plan_id"], new["digest"], replaces_plan_id=old["plan_id"]
                ),
                plans.reject(actor, old["plan_id"]),
                return_exceptions=True,
            )
        )

    approve_outcome, reject_outcome = client.portal.call(race)
    old_status = _stored(client, old["plan_id"])["status"]
    new_status = _stored(client, new["plan_id"])["status"]
    assert old_status == "rejected"  # the old plan ends withdrawn whichever step came first
    # The new plan is approved only if the replacement went through; otherwise it still waits.
    assert new_status == (
        "approved" if isinstance(approve_outcome, StoredPlan) else "pending_approval"
    )
    assert _commands(client) == []


def test_a_replacement_that_is_refused_by_expiry_withdraws_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _pending(client, LIVING_LIGHT)
    new = _pending(client, BEDROOM_LIGHT)
    control = client.app.state.control
    later = control.now() + timedelta(minutes=11)
    monkeypatch.setattr(control, "now", lambda: later)
    refused = _approve(client, new, replaces=old["plan_id"])
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "PLAN_EXPIRED"
    # The new plan expires first and the replacement stops: the old plan is untouched.
    assert _stored(client, new["plan_id"])["status"] == "expired"
    assert _stored(client, old["plan_id"])["status"] == "pending_approval"


# ---- restoring outstanding plans after a reload ------------------------------------------------


def _outstanding(client: TestClient, headers=OWNER) -> list[dict[str, Any]]:
    resp = client.get(PLANS, headers=headers)
    assert resp.status_code == 200, resp.text
    body: list[dict[str, Any]] = resp.json()
    return body


def test_outstanding_plans_are_restored_for_their_creator_only(client: TestClient) -> None:
    mine = _pending(client, LIVING_LIGHT, headers=OWNER)
    theirs = _pending(client, BEDROOM_LIGHT, headers=MEMBER)
    ids = {item["plan"]["id"] for item in _outstanding(client, OWNER)}
    assert mine["plan_id"] in ids and theirs["plan_id"] not in ids


def test_a_restored_plan_can_be_withdrawn_with_its_restored_reference(client: TestClient) -> None:
    plan = _pending(client)
    item = next(i for i in _outstanding(client) if i["plan"]["id"] == plan["plan_id"])
    assert item["context"]["plan_id"] == plan["plan_id"]
    reply = _post(
        client,
        CANCEL,
        OWNER,
        prior={"context": item["context"], "context_token": item["context_token"]},
    )
    assert reply["withdrawn_plan_id"] == plan["plan_id"]


def test_finished_and_withdrawn_plans_are_not_restored(client: TestClient) -> None:
    withdrawn = _pending(client, LIVING_LIGHT)
    client.post(f"{PLANS}/{withdrawn['plan_id']}/reject", headers=OWNER)
    ids = {item["plan"]["id"] for item in _outstanding(client)}
    assert withdrawn["plan_id"] not in ids


def test_a_demo_visitor_restores_only_their_own_plans(client: TestClient) -> None:
    plans = client.app.state.plans
    steps = [
        PlanStep(
            device_id="dev-living-light",
            device_name="Đèn",
            capability=CapabilityKind("on_off"),
            value=True,
        )
    ]
    visitor_a = Actor(
        user_id="user-owner",
        home_id=HOME_ID,
        role=Role.OWNER,
        demo_session=True,
        demo_binding="a" * 64,
    )
    visitor_b = Actor(
        user_id="user-owner",
        home_id=HOME_ID,
        role=Role.OWNER,
        demo_session=True,
        demo_binding="b" * 64,
    )
    client.portal.call(plans.register, visitor_a, "c" * 32, steps)
    assert [p.id for p in client.portal.call(plans.list_for_actor, visitor_b)] == []
    assert [p.id for p in client.portal.call(plans.list_for_actor, visitor_a)] == ["c" * 32]


def test_a_guest_restores_nothing(client: TestClient) -> None:
    resp = client.get(PLANS, headers={"x-dev-user": "user-guest", "Origin": ORIGIN})
    assert resp.status_code == 403
