"""Gemini structured output (V6): the request schema, the real malformed reply, and the reply kinds.

The provider is replaced at the urlopen boundary (request shape) or by a scripted provider
(planning).
Scripted replies test how the application handles a reply. They do not show that a real
model produces that reply; that needs the owner's real-model evaluation.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit import test_conversational_contract as contract
from tests.unit.test_conversational_contract import OWNER, PLANS, ScriptedProvider
from tests.unit.test_gemini_provider import KEY, _answer, _script

from smarthome.agent.llm import GeminiProvider
from smarthome.agent.plan import MAX_QUESTIONS, MAX_STEPS, ProposalStatus
from smarthome.agent.response_schema import proposal_response_schema
from smarthome.domain.capabilities import CapabilityKind

client = contract.client

LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
# A request that the router sends to the model (not a deterministic command or arrival advisory).
MODEL_REQUEST = "Tôi thấy nóng quá."

# The exact reply Gemini gave in the real evaluation (gemini-3.5-flash-lite, 1412 input
# tokens, 82 output tokens, 1075 ms). The application answered invalid_output: "status" is an
# object here.
REAL_MALFORMED_REPLY = json.dumps(
    {
        "status": {
            "answer": "Phòng khách hiện đang ở mức 30.5°C và độ ẩm 70%. "
            "Bạn có muốn tôi bật điều hòa phòng khách không?"
        },
        "summary": "Nhiệt độ phòng khách khá cao (30.5°C), cần xác nhận có bật điều hòa không.",
    },
    ensure_ascii=False,
)


def _say(client: TestClient, message: str) -> dict[str, Any]:
    resp = client.post(PLANS, json={"message": message, "history": []}, headers=OWNER)
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _commands(client: TestClient) -> list[Any]:
    listed = client.portal.call(client.app.state.control.list_commands, "home-demo", 200)
    return list(listed)


# ---- request shape ----------------------------------------------------------------------------


def test_the_request_carries_the_proposal_schema_and_json_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _script(monkeypatch, _answer('{"status": "answer", "summary": "ok"}'))
    GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("rules", "request")
    config = json.loads(sent["body"])["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"] == proposal_response_schema()
    assert KEY.encode() not in sent["body"]


def test_the_schema_status_is_a_string_enum_of_the_backend_statuses() -> None:
    schema = proposal_response_schema()
    status = schema["properties"]["status"]
    assert status["type"] == "STRING"
    assert set(status["enum"]) == {item.value for item in ProposalStatus}
    assert set(status["enum"]) == {"plan", "answer", "advisory", "clarify", "unsupported", "cancel"}
    # Every field is required, so a missing "steps" list cannot be read as an empty plan.
    assert schema["required"] == ["status", "intent", "summary", "steps", "questions"]


def test_the_schema_does_not_drift_from_the_code() -> None:
    schema = proposal_response_schema()
    step = schema["properties"]["steps"]["items"]
    assert set(step["properties"]["capability"]["enum"]) == {kind.value for kind in CapabilityKind}
    # A step needs its target and capability. Exactly one of "value" (absolute) or "relative"
    # (a change from the current reading) is required; the backend enforces that exclusive choice.
    assert step["required"] == ["device_id", "capability"]
    relative = step["properties"]["relative"]
    assert relative["required"] == ["operation", "delta"]
    assert relative["properties"]["operation"]["enum"] == ["increase", "decrease"]
    assert schema["properties"]["steps"]["maxItems"] == str(MAX_STEPS)
    assert schema["properties"]["questions"]["maxItems"] == str(MAX_QUESTIONS)


def test_value_types_are_the_same_three_json_types_as_the_backend() -> None:
    value = proposal_response_schema()["properties"]["steps"]["items"]["properties"]["value"]
    assert {option["type"] for option in value["anyOf"]} == {"BOOLEAN", "NUMBER", "STRING"}


# ---- the real malformed reply -----------------------------------------------------------------


def test_the_real_malformed_reply_is_rejected_and_creates_nothing(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(REAL_MALFORMED_REPLY)
    result = _say(client, "Tôi thấy nóng quá.")
    assert result["status"] == "invalid_output"
    assert result["can_run"] is False
    assert result["digest"] is None
    assert _commands(client) == []


# ---- valid reply kinds ------------------------------------------------------------------------


def test_a_valid_answer_is_text_only(client: TestClient) -> None:
    reply = json.dumps({"status": "answer", "summary": "Đèn phòng khách đang tắt."})
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, MODEL_REQUEST)
    assert result["status"] == "answered" and result["can_run"] is False
    assert _commands(client) == []


def test_a_valid_clarification_asks_questions_and_runs_nothing(client: TestClient) -> None:
    reply = json.dumps(
        {"status": "clarify", "summary": "Cần thêm thông tin.", "questions": ["Bạn ở phòng nào?"]}
    )
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, MODEL_REQUEST)
    assert result["status"] == "clarify" and result["can_run"] is False
    assert result["questions"] == ["Bạn ở phòng nào?"]


def test_a_valid_plan_is_runnable_but_only_planned(client: TestClient) -> None:
    reply = json.dumps(
        {"status": "plan", "summary": "Bật đèn phòng khách.", "steps": [LIVING_LIGHT_ON]}
    )
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, "Bật đèn phòng khách giúp tôi.")  # an explicit request, see the gate
    assert result["can_run"] is True
    assert _commands(client) == []  # planning never creates a command


def test_a_valid_plan_for_an_indirect_need_is_not_runnable(client: TestClient) -> None:
    reply = json.dumps(
        {"status": "plan", "summary": "Bật đèn phòng khách.", "steps": [LIVING_LIGHT_ON]}
    )
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, MODEL_REQUEST)  # a need, not a request: the gate holds the plan
    # ADR 0015, 13.1: the plan is pending confirmation, with its steps shown. It is not run.
    assert result["status"] == "needs_confirmation" and result["can_run"] is True
    assert all(s["outcome"] == "require_confirmation" for s in result["steps"])
    assert _commands(client) == []


def test_a_valid_advisory_is_never_runnable(client: TestClient) -> None:
    reply = json.dumps(
        {"status": "advisory", "summary": "Chuẩn bị lúc 19:00.", "steps": [LIVING_LIGHT_ON]}
    )
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, MODEL_REQUEST)
    assert result["status"] == "advisory" and result["can_run"] is False
    assert _commands(client) == []


# ---- invalid shapes and values ----------------------------------------------------------------


@pytest.mark.parametrize(
    "reply",
    [
        {"status": {"answer": "x"}, "summary": "x"},  # status as an object (the real failure)
        {"status": ["answer"], "summary": "x"},  # status as a list
        {"status": "maybe", "summary": "x"},  # a status outside the enum
        {
            "status": "plan",
            "summary": "x",
            "steps": [{"device_id": "dev-living-light", "capability": "teleport", "value": True}],
        },
        {
            "status": "plan",
            "summary": "x",
            "steps": [{"device_id": "dev-living-light", "capability": "on_off", "value": ["yes"]}],
        },
        {"status": "answer", "summary": "x", "extra": "field"},  # a field outside the contract
    ],
)
def test_malformed_replies_are_rejected_without_a_runnable_plan(
    client: TestClient, reply: dict[str, Any]
) -> None:
    client.app.state.planner_provider = ScriptedProvider(json.dumps(reply, ensure_ascii=False))
    result = _say(client, MODEL_REQUEST)
    assert result["status"] in {"invalid_output", "rejected", "unsupported"}
    assert result["can_run"] is False
    assert _commands(client) == []


@pytest.mark.parametrize("status", ["answer", "clarify", "advisory", "cancel", "unsupported"])
def test_non_executable_kinds_with_steps_cannot_create_commands(
    client: TestClient, status: str
) -> None:
    reply = json.dumps(
        {"status": status, "summary": "Trả lời.", "steps": [LIVING_LIGHT_ON], "questions": ["?"]}
    )
    client.app.state.planner_provider = ScriptedProvider(reply)
    result = _say(client, MODEL_REQUEST)
    assert result["can_run"] is False
    assert _commands(client) == []
