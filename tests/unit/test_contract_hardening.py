"""V6 contract hardening: live plans need intent act or agree; fixed warning codes; a safe fallback.

Live providers (Gemini, Anthropic) declare ``requires_intent``. Their plans must state ``act`` or
``agree``. Scripted test doubles do not declare it, so historical fixtures keep their meaning, and
no intent is inferred for either kind.

The intent is produced by the model. It is structural evidence, not proof that the person
authorized an action. The policy, the stored exact plan and the approval still decide.
"""

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit import test_conversational_contract as contract
from tests.unit.test_conversational_contract import OWNER, PLANS, ScriptedProvider
from tests.unit.test_gemini_provider import KEY, _answer, _script

from smarthome.agent.context import ConversationContext
from smarthome.agent.llm import AnthropicProvider, GeminiProvider
from smarthome.agent.planner import _fallback_question

client = contract.client

LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
MODEL_REQUEST = "Tôi thấy nóng quá."
WARNING_CODE = re.compile(r"^[A-Z_]{1,40}$")


def _say(client: TestClient, message: str = MODEL_REQUEST) -> dict[str, Any]:
    resp = client.post(PLANS, json={"message": message, "history": []}, headers=OWNER)
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _commands(client: TestClient) -> list[Any]:
    listed = client.portal.call(client.app.state.control.list_commands, "home-demo", 200)
    return list(listed)


def _live_gemini_reply(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
    payload: dict[str, Any],
    message: str | None = None,
) -> dict[str, Any]:
    client.app.state.planner_provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)
    _script(monkeypatch, _answer(json.dumps(payload, ensure_ascii=False)))
    return _say(client) if message is None else _say(client, message)


# ---- the declared contract ----------------------------------------------------------------------


def test_live_providers_declare_that_their_plans_need_intent() -> None:
    assert GeminiProvider.requires_intent is True
    assert AnthropicProvider.requires_intent is True


def test_scripted_doubles_do_not_declare_it_so_historical_fixtures_keep_their_meaning() -> None:
    assert getattr(ScriptedProvider, "requires_intent", False) is False


# ---- the confirmed gap: a live plan with missing intent was runnable ----------------------------


@pytest.mark.parametrize(
    "intent_field",
    [{}, {"intent": None}, {"intent": "explore"}, {"intent": "advise"}],
    ids=["missing", "null", "explore", "advise"],
)
def test_a_live_plan_without_an_action_intent_is_never_runnable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, intent_field: dict[str, Any]
) -> None:
    payload = {
        "status": "plan",
        "summary": "Bật đèn phòng khách.",
        "steps": [LIVING_LIGHT_ON],
        "questions": [],
        **intent_field,
    }
    body = _live_gemini_reply(monkeypatch, client, payload)
    assert body["status"] == "invalid_output" and body["can_run"] is False
    assert body["steps"] == [] and body["digest"] is None
    assert _commands(client) == []


@pytest.mark.parametrize("intent", ["act", "agree"])
def test_a_live_plan_with_an_action_or_agreement_intent_is_runnable_and_creates_no_command(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, intent: str
) -> None:
    # The wording asks for the light explicitly, so the independent gate lets the plan run. The
    # intent label alone would not be enough (see test_action_eligibility.py).
    payload = {
        "status": "plan",
        "intent": intent,
        "summary": "Bật đèn phòng khách.",
        "steps": [LIVING_LIGHT_ON],
        "questions": [],
    }
    body = _live_gemini_reply(monkeypatch, client, payload, "Bật đèn phòng khách giúp tôi.")
    assert body["status"] in {"ready", "needs_confirmation"} and body["can_run"] is True
    assert _commands(client) == []


@pytest.mark.parametrize("intent", ["act", "agree"])
def test_the_same_intent_label_on_an_open_need_is_not_runnable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, intent: str
) -> None:
    payload = {
        "status": "plan",
        "intent": intent,
        "summary": "Bật đèn phòng khách.",
        "steps": [LIVING_LIGHT_ON],
        "questions": [],
    }
    body = _live_gemini_reply(monkeypatch, client, payload)
    # ADR 0015, 13.1: an open need is held as a pending plan with visible steps, never auto-run.
    assert body["status"] == "needs_confirmation" and body["can_run"] is True
    assert body["steps"] and all(s["outcome"] == "require_confirmation" for s in body["steps"])
    assert _commands(client) == []


def test_a_scripted_plan_without_intent_still_plans_as_before(client: TestClient) -> None:
    # Explicit distinction: a test double without requires_intent keeps the historical meaning.
    # The intent is not inferred; the plan is only a plan, and approval is still required.
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {"status": "plan", "summary": "Bật đèn.", "steps": [LIVING_LIGHT_ON]},
            ensure_ascii=False,
        )
    )
    body = _say(client, "Bật đèn phòng khách giúp tôi.")
    assert body["can_run"] is True
    assert _commands(client) == []


# ---- the fallback question for a clarification without questions --------------------------------


def test_a_clarification_without_questions_gets_a_safe_fallback_question(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps({"status": "clarify", "summary": "Cần thêm thông tin.", "steps": []})
    )
    body = _say(client)
    assert body["status"] == "clarify" and body["can_run"] is False
    assert body["questions"] == ["Bạn muốn điều chỉnh thiết bị nào, ở phòng nào?"]
    assert "CLARIFY_FALLBACK" in body["guardrails"]
    assert _commands(client) == []


def test_the_fallback_question_depends_on_whether_the_room_is_already_known() -> None:
    assert _fallback_question(ConversationContext()) == (
        "Bạn muốn điều chỉnh thiết bị nào, ở phòng nào?"
    )
    assert _fallback_question(ConversationContext(room_id="room-living")) == (
        "Bạn muốn điều chỉnh thiết bị nào trong phòng này?"
    )


# ---- answers with steps: dropped, with a fixed warning code only -------------------------------


@pytest.mark.parametrize("status", ["answer", "unsupported"])
def test_steps_in_a_non_plan_reply_are_dropped_and_only_a_fixed_code_is_recorded(
    client: TestClient, status: str
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {
                "status": status,
                "summary": "Trả lời ngắn.",
                "intent": "advise",
                "steps": [LIVING_LIGHT_ON],
                "questions": [],
            },
            ensure_ascii=False,
        )
    )
    body = _say(client)
    assert body["steps"] == [] and body["can_run"] is False
    assert "CONTRACT_STEPS_DROPPED" in body["guardrails"]
    assert all(WARNING_CODE.match(code) for code in body["guardrails"])
    assert "Trả lời ngắn." not in " ".join(body["guardrails"])
    assert _commands(client) == []


# ---- the decline reply: what is verified, and what is not ------------------------------------


def test_a_declining_reply_is_answered_but_does_not_withdraw_the_stored_plan(
    client: TestClient,
) -> None:
    """A handoff phrase ("tự bật sau") is answered, not treated as a cancellation, so the stored
    plan stays pending. It is ambiguous whether the person means to decline, so nothing is
    withdrawn on a guess. An explicit cancellation does withdraw the linked plan (see
    test_plan_lifecycle.py)."""
    # The first request is a direct command: the router plans it without a model call, so the only
    # scripted reply belongs to the decline turn.
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {
                "status": "answer",
                "intent": "explore",
                "summary": "Được, đèn vẫn tắt.",
                "steps": [],
                "questions": [],
            },
            ensure_ascii=False,
        ),
    )
    first = _say(client, "Bật đèn phòng khách giúp tôi.")
    assert first["route"] == "deterministic"
    assert first["can_run"] is True and first["digest"] is not None
    second = _say(client, "Để tôi tự bật sau, cảm ơn.")
    assert second["status"] == "answered" and second["can_run"] is False
    stored = client.get(f"{PLANS}/{first['plan_id']}", headers=OWNER)
    assert stored.status_code == 200
    assert stored.json()["status"] == "pending_approval"  # still approvable: not withdrawn
    assert _commands(client) == []


def test_a_stored_plan_is_not_executed_without_the_exact_digest(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {"status": "plan", "intent": "act", "summary": "Bật đèn.", "steps": [LIVING_LIGHT_ON]},
            ensure_ascii=False,
        )
    )
    planned = _say(client, "Bật đèn phòng khách giúp tôi.")
    approve = client.post(
        f"{PLANS}/{planned['plan_id']}/approve", json={"digest": "0" * 64}, headers=OWNER
    )
    assert approve.status_code >= 400
    assert _commands(client) == []
