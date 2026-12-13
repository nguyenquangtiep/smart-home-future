"""Phase 6C.3: model-path reference interpretation, supersession and conflicts (ADR 0016, 16).

Each test sends real planning requests through the route. The provider is scripted: it returns a
fixed structured reply. The tests show the server's handling of that reply: references, withdrawal,
conflict clarification and command integrity. They do not show that any model understands the
Vietnamese wording; the wording is only what the scripted reply is paired with.
"""

import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_working_memory_6c import OWNER, _ask, _provider
from tests.unit.test_conversational_contract import client  # noqa: F401

from smarthome.control.plans import PlanError
from smarthome.demo_home import HOME_ID

PLANS = f"/api/v1/homes/{HOME_ID}/plans"
LIGHT = "dev-living-light"
AC = "dev-living-ac"
LOCK = "dev-front-lock"
# Wording the deterministic router does not resolve, so the scripted model path answers.
AC_WORDING = "Điều hòa phòng khách hơi nóng, chỉnh giúp tôi với."
LIGHT_WORDING = "Đèn phòng khách hơi chói, chỉnh giúp tôi với."
# Explicit corrections: they name the device, so the eligibility gate accepts them, and the router
# does not resolve them, so the scripted model answers.
AC_CORRECTION = "Điều hòa phòng khách chỉnh lại theo 25 độ giúp tôi nhé."
LIGHT_CORRECTION = "Đèn phòng khách hơi chói, chỉnh lại 40 phần trăm giúp tôi."
# A pronoun with no explicit device: the router asks which device is meant. The model is not used.
PRONOUN_ONLY = "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé."


def _reply(
    steps: list[dict[str, Any]],
    *,
    replaces: bool = False,
    corrects: list[dict[str, str]] | None = None,
) -> str:
    return json.dumps(
        {
            "status": "plan",
            "intent": "act",
            "summary": "Đề xuất thay đổi.",
            "steps": steps,
            "questions": [],
            "replaces_pending": replaces,
            "corrects": corrects or [],
        }
    )


def _corr(device: str, capability: str) -> dict[str, str]:
    return {"device_id": device, "capability": capability}


def _set(device: str, capability: str, value: object) -> dict[str, Any]:
    return {"device_id": device, "capability": capability, "value": value, "why": ""}


def _turn(client: TestClient, message: str, body: str, prior: dict | None = None) -> dict[str, Any]:  # noqa: F811
    client.app.state.planner_provider = _provider(body)
    return _ask(client, message, prior=prior)


def _plan(client: TestClient, plan_id: str) -> dict[str, Any]:  # noqa: F811
    response = client.get(f"{PLANS}/{plan_id}", headers=OWNER)
    assert response.status_code == 200, response.text
    return response.json()


def _pending_ac(client: TestClient) -> dict[str, Any]:  # noqa: F811
    first = _turn(client, AC_WORDING, _reply([_set(AC, "target_temperature", 26)]))
    assert first["can_run"] is True, first
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    return first


def test_a_declared_correction_withdraws_the_obsolete_plan_and_it_cannot_run(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    first = _pending_ac(client)
    before = _commands(client)
    second = _turn(
        client,
        AC_CORRECTION,
        _reply(
            [_set(AC, "target_temperature", 25)],
            replaces=True,
            corrects=[_corr(AC, "target_temperature")],
        ),
        prior=first,
    )
    assert second["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    assert _plan(client, second["plan_id"])["status"] == "pending_approval"
    # The obsolete plan can no longer be approved or executed through the API.
    approve = client.post(
        f"{PLANS}/{first['plan_id']}/approve", json={"digest": first["digest"]}, headers=OWNER
    )
    assert approve.status_code >= 400
    run = client.post(f"{PLANS}/{first['plan_id']}/execute", json={}, headers=OWNER)
    assert run.status_code >= 400
    assert _commands(client) == before  # the replacement still needs its own confirmation


def test_a_conflicting_plan_without_a_declared_correction_asks_and_stores_nothing(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    first = _pending_ac(client)
    second = _turn(
        client,
        AC_CORRECTION,
        _reply([_set(AC, "target_temperature", 25)], replaces=False),
        prior=first,
    )
    assert second["status"] == "clarify"
    assert second["can_run"] is False
    assert second["plan_id"] not in {first["plan_id"]} or second["steps"] == []
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_compatible_duplicate_with_the_same_value_may_coexist(
    client: TestClient,  # noqa: F811
) -> None:
    first = _pending_ac(client)
    second = _turn(
        client,
        "Điều hòa phòng khách cũng để ở 26 độ nhé.",
        _reply([_set(AC, "target_temperature", 26)], replaces=False),
        prior=first,
    )
    assert second["can_run"] is True
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_declared_correction_with_no_shared_device_keeps_the_old_plan(
    client: TestClient,  # noqa: F811
) -> None:
    first = _pending_ac(client)
    second = _turn(
        client,
        LIGHT_CORRECTION,
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=first,
    )
    # ADR 0016, 21: the correction names a light, which is not a step of the air-conditioner plan.
    # It is ungrounded, so the reply asks and the offered plan is not touched.
    assert second["status"] == "clarify" and second["can_run"] is False
    assert second.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_failed_replacement_does_not_restore_the_withdrawn_plan(
    client: TestClient,  # noqa: F811
    monkeypatch,  # noqa: F811
) -> None:  # noqa: F811
    first = _pending_ac(client)
    plans = client.app.state.plans

    async def refuse_to_store(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        raise PlanError("PLAN_STORE_FAILED", "không lưu được kế hoạch mới", 503)

    monkeypatch.setattr(plans, "register", refuse_to_store)
    client.app.state.planner_provider = _provider(
        _reply(
            [_set(AC, "target_temperature", 25)],
            replaces=True,
            corrects=[_corr(AC, "target_temperature")],
        )
    )
    response = client.post(
        PLANS,
        json={
            "message": AC_CORRECTION,
            "history": [],
            "context": first["context"],
            "context_token": first["context_token"],
        },
        headers=OWNER,
    )
    assert response.status_code >= 400
    assert _plan(client, first["plan_id"])["status"] == "rejected"


def test_a_pronoun_with_one_device_in_context_is_resolved_by_the_model_path(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """The router defers a pronoun to the structured path when the signed context holds one device
    of that type. The scripted model names that device, and the server checks it against the
    home."""
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    second = _turn(
        client,
        PRONOUN_ONLY,
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=first,
    )
    assert second["route"] == "llm"
    assert {step["device_id"] for step in second["steps"]} == {LIGHT}
    assert second["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"


def test_a_target_switch_to_another_device_leaves_the_first_plan_pending(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    first = _pending_ac(client)
    second = _turn(
        client,
        LIGHT_CORRECTION,
        _reply([_set(LIGHT, "brightness", 40)], replaces=False),
        prior=first,
    )
    assert second["can_run"] is True
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert {step["device_id"] for step in second["steps"]} == {LIGHT}


def test_ai_ctx_01_model_path_keeps_the_lock_out_of_the_living_room_request(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    lock = _turn(
        client,
        "Khóa cửa trước giúp tôi.",
        _reply([_set(LOCK, "lock", "locked")]),
    )
    before = _commands(client)
    living = _turn(
        client,
        "Tôi vào phòng ngủ rồi, tắt hết các thiết bị đang bật ở phòng khách giúp tôi.",
        _reply([_set(LIGHT, "on_off", False)]),
        prior=lock,
    )
    steps = {step["device_id"] for step in living["steps"]}
    assert LOCK not in steps
    assert steps <= {LIGHT, AC, "dev-living-tv", "dev-living-curtain"}
    assert _commands(client) == before  # nothing runs before confirmation


MEMBER = {"x-dev-user": "user-member", "Origin": "https://home.example"}
TWO_LIGHTS = "Bật đèn phòng khách và đèn phòng ngủ cho tôi, bạn xem nhé."


def test_a_pronoun_with_several_plausible_devices_is_clarified_by_the_model(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """Two lights in the context: the pronoun cannot pick one. The model path is reached and it
    asks; it must not pick a device on its own."""
    first = _turn(
        client,
        TWO_LIGHTS,
        _reply([_set(LIGHT, "on_off", True), _set("dev-bedroom-light", "on_off", True)]),
    )
    assert first["can_run"] is True
    second = _turn(
        client,
        "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé.",
        json.dumps(
            {
                "status": "clarify",
                "intent": "act",
                "summary": "",
                "steps": [],
                "questions": ["Bạn muốn chỉnh đèn phòng khách hay đèn phòng ngủ?"],
            }
        ),
        prior=first,
    )
    assert second["route"] == "llm"
    assert second["status"] == "clarify"
    assert second["steps"] == []
    assert second["can_run"] is False


def test_without_a_provider_a_pronoun_gets_an_honest_clarification_and_no_plan(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    before = _commands(client)
    client.app.state.planner_provider = None
    second = _ask(client, PRONOUN_ONLY, prior=first)
    assert second["status"] in {"clarify", "llm_unavailable"}
    assert second["can_run"] is False
    assert second["steps"] == []
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert _commands(client) == before


def test_a_member_unlock_stays_owner_gated_and_sends_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    """Authorization is preserved. The deterministic router handles this request (route is not the
    model path here). The lock step needs the owner's approval, so the member may store the plan but
    cannot approve it, and no command is sent."""
    before = _commands(client)
    reply = _ask(client, "Mở khóa cửa trước giúp tôi.", headers=MEMBER)
    assert reply["route"] == "deterministic"
    assert reply["can_run"] is True and reply["status"] == "needs_confirmation"
    assert all(step["policy_confirmation"] for step in reply["steps"])
    approve = client.post(
        f"{PLANS}/{reply['plan_id']}/approve", json={"digest": reply["digest"]}, headers=MEMBER
    )
    assert approve.status_code == 403
    assert _commands(client) == before


VAGUE_CORRECTION = "Đèn phòng khách hơi chói, sửa lại giúp tôi."
# A pronoun reference: the router defers it, so the model path decides (ADR 0016, 17).
COMPLETED_CORRECTION = "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé."


def _clarify_body(
    question: str, *, replaces: bool, corrects: list[dict[str, str]] | None = None
) -> str:
    return json.dumps(
        {
            "status": "clarify",
            "intent": "act",
            "summary": "",
            "steps": [],
            "questions": [question],
            "replaces_pending": replaces,
            "corrects": corrects or [],
        }
    )


def _held_pair(client: TestClient) -> tuple[dict, dict]:  # noqa: F811
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    second = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body(
            "Bạn muốn đèn phòng khách sáng bao nhiêu phần trăm?",
            replaces=True,
            corrects=[_corr(LIGHT, "brightness")],
        ),
        prior=first,
    )
    return first, second


def test_a_vague_correction_holds_the_offered_plan_and_sends_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    first, second = _held_pair(client)
    assert second["route"] == "llm"
    assert second["status"] == "clarify" and second["can_run"] is False
    assert second["held_plan_id"] == first["plan_id"]
    assert second["questions"], "the reply must ask a targeted question"
    held = _plan(client, first["plan_id"])
    assert held["status"] == "awaiting_replacement"
    assert held["steps"] == first["steps"] or held["digest"] == first["digest"]
    assert held["expires_at"] == first["expires_at"]
    assert _commands(client) == before


def test_a_held_plan_cannot_be_approved_or_run_through_the_api(
    client: TestClient,  # noqa: F811
) -> None:
    first, _second = _held_pair(client)
    before = _commands(client)
    approve = client.post(
        f"{PLANS}/{first['plan_id']}/approve", json={"digest": first["digest"]}, headers=OWNER
    )
    assert approve.status_code == 409
    assert approve.json()["detail"]["code"] == "PLAN_AWAITING_REPLACEMENT"
    run = client.post(f"{PLANS}/{first['plan_id']}/execute", json={}, headers=OWNER)
    assert run.status_code in {409, 422}
    assert _commands(client) == before


def test_a_pronoun_completion_replaces_the_held_plan_with_fresh_confirmation(  # noqa: F811
    client: TestClient,  # noqa: F811
) -> None:
    """Router enabled, no test switch. The pronoun is grounded in the held plan the context refers
    to, and the new value is written in the request (ADR 0016, 21). The replacement needs its own
    approval: nothing is sent until the person approves it and runs it."""
    first, second = _held_pair(client)
    before = _commands(client)
    third = _turn(
        client,
        COMPLETED_CORRECTION,
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=second,
    )
    assert third["route"] == "llm"
    assert third["status"] == "needs_confirmation" and third["can_run"] is True
    assert "CORRECTION_GROUNDED" in third["guardrails"]
    assert third["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    assert _commands(client) == before, "the replacement must not run before approval"
    approve = client.post(
        f"{PLANS}/{third['plan_id']}/approve", json={"digest": third["digest"]}, headers=OWNER
    )
    assert approve.status_code == 200, approve.text


def test_an_ambiguous_correction_across_two_pending_plans_withdraws_nothing(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """Two pending plans. The context refers to the second one, and the correction names a step of
    the first: the correction is not grounded in the referenced plan, so nothing is replaced."""
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    second = _turn(client, AC_WORDING, _reply([_set(AC, "target_temperature", 26)]))
    reply = _turn(
        client,
        COMPLETED_CORRECTION,
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=second,
    )
    assert reply.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert _plan(client, second["plan_id"])["status"] == "pending_approval"


def test_a_completion_that_drops_an_unaffected_step_asks_and_keeps_the_hold(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """Multi-step correction: the offered plan changes two devices. A completion that names only
    the light would silently drop the air conditioner, so it asks and the hold stays."""
    first = _turn(
        client,
        "Bật điều hòa phòng khách và chỉnh đèn phòng khách 60 phần trăm giúp tôi.",
        _reply([_set(LIGHT, "brightness", 60), _set(AC, "on_off", True)]),
    )
    held = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body(
            "Bạn muốn đèn sáng bao nhiêu?", replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=first,
    )
    assert held["held_plan_id"] == first["plan_id"]
    reply = _turn(
        client,
        COMPLETED_CORRECTION,
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=held,
    )
    assert reply["can_run"] is False and reply["status"] == "clarify"
    assert reply.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"


def test_a_changed_device_state_between_turns_does_not_change_the_hold(
    client: TestClient,  # noqa: F811
) -> None:
    """The device changes outside the conversation between two turns. The held plan keeps its own
    content and expiry, and the state change sends no command."""
    from smarthome.domain.capabilities import CapabilityKind  # noqa: PLC0415

    first, second = _held_pair(client)
    before = _commands(client)
    sim = client.app.state.gateways.instances["simulator"]
    client.portal.call(sim.report, LIGHT, {CapabilityKind.ON_OFF: False})
    assert _commands(client) == before
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"
    assert _plan(client, first["plan_id"])["digest"] == first["digest"]


def test_a_semantic_cancellation_withdraws_only_the_held_plan(
    client: TestClient,  # noqa: F811
) -> None:
    """The air-conditioner plan is created first and stays independent. The light plan is then
    held by a correction its context refers to. A cancellation in the next turn withdraws the held
    plan only; the independent plan remains pending."""
    other = _turn(client, AC_WORDING, _reply([_set(AC, "target_temperature", 26)]))
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]), prior=other)
    held = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body(
            "Bạn muốn đèn sáng bao nhiêu?", replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=first,
    )
    assert held["held_plan_id"] == first["plan_id"]
    cancelled = _ask(client, "Thôi, hủy đi.", prior=held)
    assert cancelled.get("withdrawn_plan_id") == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    assert _plan(client, other["plan_id"])["status"] == "pending_approval"


def test_the_completed_correction_supersedes_the_held_plan(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:  # noqa: F811
    """Positive supersession through the model path. The router is switched off for this one
    request only, so an explicitly named request reaches the scripted model; the other tests keep
    the router on. The router never declares a correction, so it cannot supersede by itself."""
    monkeypatch.setattr(client.app.state.settings, "ai_intent_router_enabled", False)
    first, second = _held_pair(client)
    before = _commands(client)
    third = _turn(
        client,
        "Đèn phòng khách chỉnh 40 phần trăm giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=second,
    )
    assert third["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    # The replacement has its own plan and its own confirmation; nothing ran yet.
    assert third["plan_id"] != first["plan_id"] and third["can_run"] is True
    assert _commands(client) == before


def test_a_failed_replacement_keeps_the_held_plan_non_executable(
    client: TestClient,  # noqa: F811
    monkeypatch,  # noqa: F811
) -> None:
    first, second = _held_pair(client)
    plans = client.app.state.plans

    async def refuse_to_store(*args, **kwargs):
        raise PlanError("PLAN_STORE_FAILED", "lưu thất bại", 503)

    monkeypatch.setattr(plans, "register", refuse_to_store)
    monkeypatch.setattr(client.app.state.settings, "ai_intent_router_enabled", False)
    response = _turn_raw(
        client,
        "Đèn phòng khách chỉnh 40 phần trăm giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40)], replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=second,
    )
    assert response.status_code == 503
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    approve = client.post(
        f"{PLANS}/{first['plan_id']}/approve", json={"digest": first["digest"]}, headers=OWNER
    )
    assert approve.status_code == 409


def test_cancelling_a_held_plan_withdraws_it(
    client: TestClient,  # noqa: F811
) -> None:
    first, _second = _held_pair(client)
    response = client.post(f"{PLANS}/{first['plan_id']}/reject", json={}, headers=OWNER)
    assert response.status_code == 200, response.text
    assert _plan(client, first["plan_id"])["status"] == "rejected"


def test_an_unrelated_runnable_turn_leaves_the_held_plan_held(
    client: TestClient,  # noqa: F811
) -> None:
    first, second = _held_pair(client)
    other = _turn(
        client,
        "Bật điều hòa phòng khách giúp tôi.",
        _reply([_set("dev-living-ac", "on_off", True)]),
        prior=second,
    )
    assert other["can_run"] is True
    assert other.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"


def test_a_correction_without_a_plan_to_refer_to_holds_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    reply = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body("Bạn muốn sửa thiết bị nào?", replaces=True),
    )
    assert reply["held_plan_id"] is None
    assert reply["status"] == "clarify"


def _turn_raw(client: TestClient, message: str, body: str, prior: dict | None = None):  # noqa: F811
    """Like _turn, but returns the HTTP response, for a turn that is refused."""
    client.app.state.planner_provider = _provider(body)
    body: dict = {"message": message, "history": []}
    if prior is not None:
        body["context"] = prior["context"]
        body["context_token"] = prior["context_token"]
    return client.post(PLANS, json=body, headers=OWNER)


def test_a_held_plan_expires_on_its_own_time_and_stays_non_executable(  # noqa: F811
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    first, _second = _held_pair(client)
    real_now = client.app.state.control.now
    monkeypatch.setattr(client.app.state.control, "now", lambda: real_now() + timedelta(minutes=11))
    before = _commands(client)
    approve = client.post(
        f"{PLANS}/{first['plan_id']}/approve", json={"digest": first["digest"]}, headers=OWNER
    )
    assert approve.status_code >= 400
    assert _plan(client, first["plan_id"])["status"] == "expired"
    assert _commands(client) == before


def test_a_shared_device_without_a_correction_asks_and_keeps_the_hold(
    client: TestClient,  # noqa: F811
) -> None:
    """Same device and capability as the held plan, no grounded correction. Shared devices are a
    conflict indicator only (ADR 0016, 21): the reply asks whether this replaces the plan, nothing
    is withdrawn, and the held plan stays held."""
    first, second = _held_pair(client)
    before = _commands(client)
    other = _turn(
        client,
        "Đèn phòng khách 40 phần trăm giúp tôi.",
        _reply([_set(LIGHT, "brightness", 40)]),
        prior=second,
    )
    assert other["status"] == "clarify" and other["can_run"] is False
    assert other.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"
    assert _commands(client) == before


def test_separate_devices_coexist_with_a_held_plan(
    client: TestClient,  # noqa: F811
) -> None:
    """Independent compatible requests on other devices may coexist with a held plan."""
    first, second = _held_pair(client)
    other = _turn(
        client,
        "Bật điều hòa phòng khách giúp tôi.",
        _reply([_set(AC, "on_off", True)]),
        prior=second,
    )
    assert other["can_run"] is True
    assert other.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"


def test_a_declaration_naming_another_device_cannot_hold_the_offered_plan(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """An unrelated correction (its target is not a step of the offered plan) holds nothing."""
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    reply = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body(
            "Bạn muốn sửa thiết bị nào?",
            replaces=True,
            corrects=[_corr("dev-bedroom-light", "brightness")],
        ),
        prior=first,
    )
    assert reply["held_plan_id"] is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_member_cannot_hold_an_owners_plan_with_a_model_declaration(
    client: TestClient,  # noqa: F811
) -> None:
    """The context is bound to the actor who received it. Presented by another person, it is
    rejected before the model's declaration is considered, so no plan is held."""
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    client.app.state.planner_provider = _provider(
        _clarify_body(
            "Bạn muốn đèn sáng bao nhiêu?", replaces=True, corrects=[_corr(LIGHT, "brightness")]
        )
    )
    reply = _ask(client, VAGUE_CORRECTION, prior=first, headers=MEMBER)
    assert reply.get("held_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_partial_replacement_that_drops_an_unaffected_step_asks_instead(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The offered plan has two steps. A replacement that names only the corrected one would drop
    the other silently, so it asks; the held plan stays held."""
    first = _turn(
        client,
        "Bật điều hòa phòng khách và chỉnh đèn phòng khách 60 phần trăm giúp tôi.",
        _reply([_set(LIGHT, "brightness", 60), _set(AC, "on_off", True)]),
    )
    held = _turn(
        client,
        VAGUE_CORRECTION,
        _clarify_body(
            "Bạn muốn đèn sáng bao nhiêu?", replaces=True, corrects=[_corr(LIGHT, "brightness")]
        ),
        prior=first,
    )
    assert held["held_plan_id"] == first["plan_id"]
    monkeypatch.setattr(client.app.state.settings, "ai_intent_router_enabled", False)  # noqa: F821
    partial = _turn(
        client,
        "Đèn phòng khách chỉnh 40 phần trăm giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40)],
            replaces=True,
            corrects=[_corr(LIGHT, "brightness")],
        ),
        prior=held,
    )
    assert partial["can_run"] is False
    assert partial.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"


def test_an_air_conditioner_vague_correction_is_held_and_its_invented_value_not_offered(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """The gap reported for the air conditioner: the model returns values for a vague correction.
    The gate used to block it and drop the hold. Now the values are not offered, the plan is held
    and a question is asked."""
    first = _turn(
        client,
        "Bật điều hòa phòng khách, 26 độ.",
        _reply([_set(AC, "on_off", True), _set(AC, "target_temperature", 26)]),
    )
    reply = _turn(
        client,
        "Điều hòa phòng khách nóng quá, sửa lại giúp tôi nhé.",
        _reply(
            [_set(AC, "target_temperature", 25)],
            replaces=True,
            corrects=[_corr(AC, "target_temperature")],
        ),
        prior=first,
    )
    assert reply["route"] == "llm"
    # ADR 0016, 21: an ungrounded declared correction of a referenced plan is refused before the
    # eligibility gate runs. Either refusal is correct here; what matters is that nothing is
    # offered.
    assert {"CORRECTION_UNGROUNDED", "ELIGIBILITY_BLOCKED"} & set(reply["guardrails"])
    assert reply["can_run"] is False
    assert reply["steps"] == [], "the invented value must not be offered"
    assert reply["held_plan_id"] == first["plan_id"]
    assert reply["questions"], "the reply asks a targeted question"
    assert _plan(client, first["plan_id"])["status"] == "awaiting_replacement"


TWO_DEVICE_PLAN = "Bật điều hòa phòng khách và chỉnh đèn phòng khách 60 phần trăm giúp tôi."


def _two_device_plan(client: TestClient) -> dict:  # noqa: F811
    return _turn(
        client,
        TWO_DEVICE_PLAN,
        _reply([_set(LIGHT, "brightness", 60), _set(AC, "on_off", True)]),
    )


def test_a_multi_device_pronoun_completion_replaces_the_whole_plan_after_confirmation(
    client: TestClient,  # noqa: F811
) -> None:
    """Positive: one pronoun refers to a two-device plan and the completion corrects both steps,
    with the new value written in the request. The replacement covers both devices, needs its own
    approval, and the old plan is withdrawn only once the replacement is stored."""
    first = _two_device_plan(client)
    before = _commands(client)
    reply = _turn(
        client,
        "Hai cái đó chỉnh lại giúp tôi: đèn 40 phần trăm, điều hòa vẫn bật.",
        _reply(
            [_set(LIGHT, "brightness", 40), _set(AC, "on_off", True)],
            replaces=True,
            corrects=[_corr(LIGHT, "brightness"), _corr(AC, "on_off")],
        ),
        prior=first,
    )
    assert reply["route"] == "llm"
    assert reply["status"] == "needs_confirmation" and reply["can_run"] is True
    assert "CORRECTION_GROUNDED" in reply["guardrails"]
    assert {step["device_id"] for step in reply["steps"]} == {LIGHT, AC}
    assert reply["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"
    assert _commands(client) == before, "the replacement must not run before approval"
    approve = client.post(
        f"{PLANS}/{reply['plan_id']}/approve", json={"digest": reply["digest"]}, headers=OWNER
    )
    assert approve.status_code == 200, approve.text


def test_a_multi_step_correction_that_corrects_both_steps_is_grounded(
    client: TestClient,  # noqa: F811
) -> None:
    """Positive: an explicit two-step correction names both steps of the referenced plan, so each is
    grounded and the replacement keeps both. Neither step can be replaced without the other being
    covered: the corrects list must match the plan's steps exactly."""
    first = _two_device_plan(client)
    reply = _turn(
        client,
        "Đèn phòng khách chỉnh lại 40 phần trăm và điều hòa phòng khách vẫn bật giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40), _set(AC, "on_off", True)],
            replaces=True,
            corrects=[_corr(LIGHT, "brightness"), _corr(AC, "on_off")],
        ),
        prior=first,
    )
    assert reply["status"] == "needs_confirmation" and reply["can_run"] is True
    assert "CORRECTION_GROUNDED" in reply["guardrails"]
    assert reply["withdrawn_plan_id"] == first["plan_id"]
    assert _plan(client, first["plan_id"])["status"] == "rejected"


def test_a_changed_on_off_value_without_a_written_value_is_not_replaced(
    client: TestClient,  # noqa: F811
) -> None:
    """Negative: the replacement changes the air conditioner's on/off value. A changed value must be
    written in the request, and "bật" or "tắt" is not a number, so the correction is not grounded.
    The planner asks, the referenced plan is not withdrawn, and nothing is sent."""
    first = _two_device_plan(client)
    before = _commands(client)
    reply = _turn(
        client,
        "Đèn phòng khách chỉnh lại 40 phần trăm và tắt điều hòa phòng khách giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40), _set(AC, "on_off", False)],
            replaces=True,
            corrects=[_corr(LIGHT, "brightness"), _corr(AC, "on_off")],
        ),
        prior=first,
    )
    assert "CORRECTION_GROUNDED" not in reply["guardrails"]
    assert reply.get("withdrawn_plan_id") is None
    assert reply["steps"] == []
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert _commands(client) == before


def test_a_live_replacement_that_drops_the_other_device_keeps_the_old_plan(
    client: TestClient,  # noqa: F811
) -> None:
    """Negative: the replacement corrects only the light and silently drops the air conditioner
    step of the referenced plan. Nothing may be dropped without the person being asked: the
    replacement is not grounded, so the old plan stays pending and nothing is withdrawn."""
    first = _two_device_plan(client)
    reply = _turn(
        client,
        "Đèn phòng khách chỉnh lại 40 phần trăm giúp tôi.",
        _reply(
            [_set(LIGHT, "brightness", 40)],
            replaces=True,
            corrects=[_corr(LIGHT, "brightness")],
        ),
        prior=first,
    )
    assert "CORRECTION_GROUNDED" not in reply["guardrails"]
    assert reply.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
