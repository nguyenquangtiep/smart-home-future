"""Phase 6C.3: model-path reference interpretation, supersession and conflicts (ADR 0016, 16).

Each test sends real planning requests through the route. The provider is scripted: it returns a
fixed structured reply. The tests show the server's handling of that reply: references, withdrawal,
conflict clarification and command integrity. They do not show that any model understands the
Vietnamese wording; the wording is only what the scripted reply is paired with.
"""

import json
from typing import Any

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


def _reply(steps: list[dict[str, Any]], *, replaces: bool = False) -> str:
    return json.dumps(
        {
            "status": "plan",
            "intent": "act",
            "summary": "Đề xuất thay đổi.",
            "steps": steps,
            "questions": [],
            "replaces_pending": replaces,
        }
    )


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
        _reply([_set(AC, "target_temperature", 25)], replaces=True),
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


def test_a_compatible_duplicate_with_the_same_value_may_coexist(client: TestClient) -> None:  # noqa: F811
    first = _pending_ac(client)
    second = _turn(
        client,
        "Điều hòa phòng khách cũng để ở 26 độ nhé.",
        _reply([_set(AC, "target_temperature", 26)], replaces=False),
        prior=first,
    )
    assert second["can_run"] is True
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"


def test_a_declared_correction_with_no_shared_device_keeps_the_old_plan(client: TestClient) -> None:  # noqa: F811
    first = _pending_ac(client)
    second = _turn(
        client,
        LIGHT_CORRECTION,
        _reply([_set(LIGHT, "brightness", 40)], replaces=True),
        prior=first,
    )
    assert second.get("withdrawn_plan_id") is None
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert any("không có thiết bị trùng" in line for line in second["details"])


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
        _reply([_set(AC, "target_temperature", 25)], replaces=True)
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


def test_a_pronoun_without_a_device_asks_and_never_picks_one(client: TestClient) -> None:  # noqa: F811
    """Safety case, not a success case. The pronoun is not resolved by the model here: the router
    asks which device is meant, nothing is stored, and the earlier plan stays as it was."""
    first = _turn(client, LIGHT_WORDING, _reply([_set(LIGHT, "brightness", 60)]))
    before = _commands(client)
    second = _turn(
        client, PRONOUN_ONLY, _reply([_set(LIGHT, "brightness", 40)], replaces=True), prior=first
    )
    assert second["status"] == "clarify"
    assert second["can_run"] is False
    assert second["steps"] == []
    assert _plan(client, first["plan_id"])["status"] == "pending_approval"
    assert _commands(client) == before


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
