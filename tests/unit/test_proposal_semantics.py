"""V6 semantic consistency of model proposals: a reply must agree with its own status.

A plan without steps is malformed output (``invalid_output``). It must never become runnable, and it
must not be reported as ``unsupported``, which means the request itself is outside the devices.

The replies are scripted. They show how the application handles each shape, not how a real model
behaves; the real-model run is recorded in the V6 QA report.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from tests.unit import test_conversational_contract as contract
from tests.unit.test_conversational_contract import OWNER, PLANS, ScriptedProvider

from smarthome.agent.plan import Proposal, ProposalStatus
from smarthome.agent.planner import SYSTEM_PROMPT
from smarthome.agent.response_schema import proposal_response_schema

client = contract.client

LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
# The light has no target temperature: an unsupported capability for this device.
LIVING_LIGHT_TEMPERATURE = {
    "device_id": "dev-living-light",
    "capability": "target_temperature",
    "value": 25,
}
GHOST_DEVICE = {"device_id": "dev-ghost-99", "capability": "on_off", "value": True}
MODEL_REQUEST = "Tôi thấy nóng quá."

# The exact reply of the real evaluation (gemini-3.5-flash-lite, 1484 input tokens, 56 output
# tokens, 1970 ms). Valid JSON, status "plan", and no steps at all.
REAL_PLAN_WITHOUT_STEPS = json.dumps(
    {
        "status": "plan",
        "summary": "Phòng khách hiện đang khá nóng ở mức 30.5°C. "
        "Tôi đề xuất bật điều hòa phòng khách và hạ nhiệt độ xuống 26°C nhé ạ.",
    },
    ensure_ascii=False,
)


def _reply(**fields: Any) -> str:
    """A complete reply with every field of the contract, as the schema now requires."""
    base: dict[str, Any] = {"summary": "Trả lời thử", "steps": [], "questions": []}
    return json.dumps({**base, **fields}, ensure_ascii=False)


def _say(client: TestClient, message: str = MODEL_REQUEST) -> dict[str, Any]:
    resp = client.post(PLANS, json={"message": message, "history": []}, headers=OWNER)
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _commands(client: TestClient) -> list[Any]:
    listed = client.portal.call(client.app.state.control.list_commands, "home-demo", 200)
    return list(listed)


# ---- the proposal contract (no HTTP) ---------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        REAL_PLAN_WITHOUT_STEPS,  # the real reply: no steps key
        _reply(status="plan", steps=[]),  # an empty steps array
    ],
)
def test_a_plan_without_steps_is_not_a_valid_proposal(raw: str) -> None:
    with pytest.raises(ValidationError, match="at least one step"):
        Proposal.model_validate_json(raw)


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (_reply(status="answer", summary="Phòng đang 30,5 °C."), ProposalStatus.ANSWER),
        (
            _reply(status="clarify", summary="Cần biết phòng nào.", questions=["Phòng nào?"]),
            ProposalStatus.CLARIFY,
        ),
        (
            _reply(status="plan", summary="Bật đèn.", steps=[LIVING_LIGHT_ON]),
            ProposalStatus.PLAN,
        ),
        (
            _reply(status="advisory", summary="Chuẩn bị lúc 19 giờ.", steps=[LIVING_LIGHT_ON]),
            ProposalStatus.ADVISORY,
        ),
        (_reply(status="advisory", summary="Chuẩn bị lúc 19 giờ."), ProposalStatus.ADVISORY),
        (_reply(status="unsupported", summary="Không đo được độ ẩm."), ProposalStatus.UNSUPPORTED),
        (_reply(status="cancel", summary="Đã hủy yêu cầu."), ProposalStatus.CANCEL),
    ],
)
def test_consistent_replies_of_every_kind_are_valid(raw: str, status: ProposalStatus) -> None:
    assert Proposal.model_validate_json(raw).status is status


def test_an_unknown_capability_is_not_a_valid_proposal() -> None:
    raw = _reply(status="plan", steps=[{**LIVING_LIGHT_ON, "capability": "teleport"}])
    with pytest.raises(ValidationError):
        Proposal.model_validate_json(raw)


# ---- the application's handling of each reply ------------------------------------------------


def test_the_real_plan_without_steps_is_invalid_output_not_unsupported(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(REAL_PLAN_WITHOUT_STEPS)
    body = _say(client)
    assert body["status"] == "invalid_output"
    assert body["status"] != "unsupported"
    assert body["can_run"] is False
    assert body["digest"] is None and body["steps"] == []
    assert _commands(client) == []


def test_a_plan_with_an_empty_steps_array_is_invalid_output(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(_reply(status="plan", summary="Bật."))
    body = _say(client)
    assert body["status"] == "invalid_output" and body["can_run"] is False
    assert _commands(client) == []


def test_valid_conversational_advice_is_answered_without_steps(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="answer", summary="Bạn có thể mở cửa sổ hoặc bật quạt cho thoáng.")
    )
    body = _say(client)
    assert body["status"] == "answered" and body["can_run"] is False
    assert body["steps"] == []
    assert _commands(client) == []


def test_a_valid_executable_plan_is_runnable_but_creates_no_command(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="plan", summary="Bật đèn phòng khách.", steps=[LIVING_LIGHT_ON])
    )
    body = _say(client, "Bật đèn phòng khách giúp tôi.")
    assert body["status"] in {"ready", "needs_confirmation"}
    assert body["can_run"] is True
    assert _commands(client) == []


def test_a_valid_clarification_asks_and_runs_nothing(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="clarify", summary="Cần thêm thông tin.", questions=["Bạn ở phòng nào?"])
    )
    body = _say(client)
    assert body["status"] == "clarify" and body["can_run"] is False
    assert body["questions"] == ["Bạn ở phòng nào?"]
    assert _commands(client) == []


@pytest.mark.parametrize(
    "steps",
    [[], [LIVING_LIGHT_ON]],
    ids=["advice_without_steps", "advice_with_steps_for_review"],
)
def test_a_future_advisory_is_never_runnable(client: TestClient, steps: list[Any]) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="advisory", summary="Chuẩn bị đèn lúc 19 giờ.", steps=steps)
    )
    body = _say(client)
    assert body["status"] == "advisory" and body["can_run"] is False
    assert body["digest"] is None
    assert _commands(client) == []


def test_a_plan_with_an_unsupported_capability_is_rejected(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="plan", summary="Hạ nhiệt độ.", steps=[LIVING_LIGHT_TEMPERATURE])
    )
    body = _say(client)
    assert body["status"] == "rejected" and body["can_run"] is False
    assert body["steps"][0]["reason_code"] == "UNSUPPORTED_CAPABILITY"
    assert _commands(client) == []


def test_a_plan_with_an_invented_device_is_rejected(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status="plan", summary="Bật thiết bị.", steps=[GHOST_DEVICE])
    )
    body = _say(client)
    assert body["status"] == "rejected" and body["can_run"] is False
    assert body["steps"][0]["reason_code"] == "UNKNOWN_DEVICE"
    assert _commands(client) == []


@pytest.mark.parametrize(
    "raw",
    [
        _reply(status="plan", summary="Bật đèn.", steps=[{**LIVING_LIGHT_ON, "value": ["x"]}]),
        _reply(status="plan", summary="Bật đèn.", steps=[{**LIVING_LIGHT_ON, "capability": "x"}]),
        _reply(status="plan", summary="Bật đèn.", steps=[LIVING_LIGHT_ON] * 9),
    ],
    ids=["value_type", "invented_capability", "too_many_steps"],
)
def test_a_malformed_executable_proposal_is_invalid_output_and_creates_nothing(
    client: TestClient, raw: str
) -> None:
    client.app.state.planner_provider = ScriptedProvider(raw)
    body = _say(client)
    assert body["status"] == "invalid_output" and body["can_run"] is False
    assert _commands(client) == []


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("answer", "answered"),
        ("clarify", "clarify"),
        ("unsupported", "unsupported"),
        ("cancel", "cancelled"),
    ],
)
def test_non_executable_kinds_with_steps_keep_the_steps_out_of_commands(
    client: TestClient, status: str, expected: str
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(status=status, summary="Trả lời.", steps=[LIVING_LIGHT_ON], questions=["?"])
    )
    body = _say(client)
    assert body["status"] == expected and body["can_run"] is False
    assert _commands(client) == []


def test_the_prompt_states_the_status_invariants(client: TestClient) -> None:
    provider = ScriptedProvider(_reply(status="answer", summary="Đã rõ."))
    client.app.state.planner_provider = provider
    _say(client)
    system, _user = provider.prompts[0]
    assert system == SYSTEM_PROMPT
    # Line wrapping in the prompt is not part of the rule: compare on normalized whitespace.
    flat = " ".join(system.split())
    assert 'a plan needs intent "act" or "agree"' in flat
    assert "Never empty steps." in flat
    assert "is not authorizing an action" in flat


# ---- intent: exploration and advice are not authorization ------------------------------------


@pytest.mark.parametrize("intent", ["explore", "advise"])
def test_a_plan_whose_intent_is_not_an_action_is_not_a_valid_proposal(intent: str) -> None:
    raw = _reply(status="plan", intent=intent, steps=[LIVING_LIGHT_ON])
    with pytest.raises(ValidationError, match="explicit request to act"):
        Proposal.model_validate_json(raw)


@pytest.mark.parametrize("intent", ["act", "agree"])
def test_a_plan_with_an_action_or_agreement_intent_is_valid(intent: str) -> None:
    raw = _reply(status="plan", intent=intent, steps=[LIVING_LIGHT_ON])
    assert Proposal.model_validate_json(raw).intent is not None


def test_an_exploratory_plan_creates_no_command(client: TestClient) -> None:
    # The confirmed defect: "Vậy 27 độ thì sao?" turned into a runnable plan.
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            status="plan",
            intent="explore",
            summary="Đặt 27 độ.",
            steps=[{"device_id": "dev-living-ac", "capability": "target_temperature", "value": 27}],
        )
    )
    body = _say(client, "Vậy 27 độ thì sao?")
    assert body["status"] == "invalid_output" and body["can_run"] is False
    assert _commands(client) == []


def test_an_agreement_to_a_proposal_is_runnable_but_creates_no_command(client: TestClient) -> None:
    # The first reply offers its checked steps; only an acceptance that carries the server's offer
    # makes them runnable, and planning still sends no command.
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            status="plan", intent="act", summary="Bật đèn phòng khách.", steps=[LIVING_LIGHT_ON]
        ),
        _reply(
            status="plan", intent="agree", summary="Bật đèn phòng khách.", steps=[LIVING_LIGHT_ON]
        ),
    )
    offered = _say(client, "Phòng khách hơi tối, tôi muốn đọc sách.")
    # The first reply is a pending plan: stored for approval, with the steps shown (ADR 0015, 13.1).
    assert offered["status"] == "needs_confirmation" and offered["digest"]
    assert offered["context"]["offer"]
    resp = client.post(
        PLANS,
        json={
            "message": "Ừ, làm đi.",
            "history": [],
            "context": offered["context"],
            "context_token": offered["context_token"],
        },
        headers=OWNER,
    )
    body = resp.json()
    assert body["status"] in {"ready", "needs_confirmation"} and body["can_run"] is True
    assert _commands(client) == []


def test_the_schema_intent_is_the_backend_enum() -> None:
    from smarthome.agent.plan import Intent

    intent = proposal_response_schema()["properties"]["intent"]
    assert set(intent["enum"]) == {item.value for item in Intent}
    assert set(intent["enum"]) == {"explore", "advise", "agree", "act"}
