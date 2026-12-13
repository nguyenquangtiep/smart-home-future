"""Phase 6B: confirmation integrity and planner hardening (ADR 0015, sections 4.5 to 4.8).

Two entry points are used. ``POST /plans`` checks the deterministic router with the application's
own wiring. ``plan_request`` with a scripted model checks the model path, whose output is never
trusted. No test here approves a plan, so every command count must stay unchanged.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.plan import PlanStatus
from smarthome.agent.planner import plan_request
from smarthome.agent.tool_contract import ModelTurn, ToolCall
from smarthome.agent.tool_loop import ToolLoopLimits
from smarthome.agent.tool_registry import DECLARE_INTENT, PROPOSE_TOOL
from smarthome.api.main import create_app
from smarthome.control.policy import Actor, Role
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{BASE}/plans"
LIMITS = ToolLoopLimits(
    max_iterations=4, max_tool_calls=8, max_seconds=60.0, max_total_tokens=100_000
)
LIVING_LIGHT = "dev-living-light"
LIVING_AC = "dev-living-ac"
LIVING_TV = "dev-living-tv"
LOCK = "dev-front-lock"
# Explicitly names one light, so the wording gate can pass; the router does not read the tail, so
# the request reaches the model path (ADR 0015, 4.8).
MIXED_REQUEST = "Bật đèn phòng khách, và nhớ đóng rèm nữa"
FOREIGN = "dev-other-home-light"


class ScriptedProvider:
    """Returns scripted tool-call turns. Never reaches a network."""

    name = "gemini"
    model = "scripted"
    requires_intent = True
    supports_tools = True

    def __init__(self, turns: list[ModelTurn]) -> None:
        self._turns = list(turns)
        self.calls = 0

    def complete_turn(self, system: str, transcript: Any, tools: Any) -> ModelTurn:
        self.calls += 1
        return self._turns.pop(0) if self._turns else ModelTurn(text=None)

    def complete_detailed(self, system: str, user: str) -> Any:
        raise AssertionError("the tool path must not use the text method")


def _frame(**overrides: Any) -> dict[str, Any]:
    # Optional fields are omitted, not null: the declare_intent schema rejects null.
    base: dict[str, Any] = {
        "request_kind": "command",
        "basis": "explicit",
        "goal": "",
        "scope": {
            "room_ids": [],
            "floor_ids": [],
            "device_types": [],
            "state": "any",
            "exclude_device_ids": [],
            "exclude_room_ids": [],
        },
        "conditional": False,
        "self_reported_uncertainty": "none",
    }
    for key, value in overrides.items():
        if key == "scope":
            base["scope"] = {**base["scope"], **value}
        else:
            base[key] = value
    return base


def _proposal(*steps: tuple[str, str, Any], status: str = "plan") -> dict[str, Any]:
    return {
        "status": status,
        "intent": "act",
        "summary": "Kế hoạch thử.",
        "steps": [{"device_id": d, "capability": c, "value": v} for d, c, v in steps],
        "questions": [],
    }


def _call(name: str, arguments: dict[str, Any], call_id: str) -> ToolCall:
    return ToolCall(call_id=call_id, name=name, arguments=arguments)


def _script(frame: dict[str, Any], proposal: dict[str, Any]) -> list[ModelTurn]:
    return [
        ModelTurn(text=None, tool_calls=(_call(DECLARE_INTENT, frame, "d"),)),
        ModelTurn(text=None, tool_calls=(_call(PROPOSE_TOOL, proposal, "p"),)),
        ModelTurn(text="Đã đề xuất."),
    ]  # fmt: skip


def _owner() -> Actor:
    return Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url=ORIGIN) as opened:
        yield opened


def _commands(client: TestClient) -> int:
    response = client.get(
        f"{BASE}/commands", headers={"x-dev-user": "user-owner", "Origin": ORIGIN}
    )
    return len(response.json())


def _ask(client: TestClient, message: str) -> dict[str, Any]:
    response = client.post(
        PLANS,
        json={"message": message, "history": []},
        headers={"x-dev-user": "user-owner", "Origin": ORIGIN},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _model_plan(control: Any, provider: ScriptedProvider, message: str) -> Any:
    return plan_request(message, _owner(), control, provider, tool_limits=LIMITS)


# --- Deterministic router path: entry point with the router enabled -----------------------


def test_a_multi_device_command_needs_confirmation_and_runs_nothing(client: TestClient) -> None:
    before = _commands(client)
    reply = _ask(client, "Bật Đèn trần phòng khách và Điều hòa phòng khách")
    assert reply["route"] == "deterministic"
    assert reply["status"] == "needs_confirmation"
    assert _commands(client) == before


def test_a_single_named_command_keeps_the_existing_policy(client: TestClient) -> None:
    before = _commands(client)
    reply = _ask(client, "Bật Đèn trần phòng khách")
    assert reply["status"] == "ready"
    assert _commands(client) == before


def test_a_lock_step_is_never_ready_on_the_deterministic_path(client: TestClient) -> None:
    reply = _ask(client, "Mở khóa cửa chính giúp tôi")
    steps = [step for step in reply["steps"] if step["device_id"] == LOCK]
    assert steps and all(step["outcome"] == "require_confirmation" for step in steps)
    assert reply["status"] != "ready"


# --- Model path: a model output is checked, never trusted ----------------------------------


def test_a_security_step_dropped_by_the_frame_rejects_the_whole_plan(client: TestClient) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _script(
            _frame(scope={"room_ids": ["room-living"], "device_types": ["light"]}),
            _proposal((LIVING_LIGHT, "on_off", True), (LOCK, "lock", "unlocked")),
        )
    )
    before = _commands(client)
    outcome = _model_plan(control, provider, MIXED_REQUEST)
    assert outcome.result.status is PlanStatus.REJECTED
    # The out-of-scope lock step is shown as refused, never as runnable (ADR 0015, 4.5).
    lock_steps = [step for step in outcome.result.steps if step.device_id == LOCK]
    assert lock_steps and all(step.outcome == "deny" for step in lock_steps)
    assert outcome.result.can_run is False
    assert _commands(client) == before


def test_a_denied_model_step_is_not_rescued_by_a_regenerated_plan(client: TestClient) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _script(
            _frame(scope={"room_ids": ["room-living"], "device_types": ["light"]}),
            _proposal((LIVING_LIGHT, "on_off", True), (FOREIGN, "on_off", True)),
        )
    )
    outcome = _model_plan(control, provider, MIXED_REQUEST)
    assert outcome.result.status is PlanStatus.REJECTED
    assert outcome.result.can_run is False
    assert FOREIGN not in outcome.result.model_dump_json()


def test_an_out_of_scope_ordinary_step_rejects_the_plan_visibly(client: TestClient) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _script(
            _frame(scope={"room_ids": ["room-living"], "device_types": ["light"]}),
            _proposal((LIVING_LIGHT, "on_off", True), (LIVING_TV, "on_off", True)),
        )
    )
    outcome = _model_plan(control, provider, MIXED_REQUEST)
    # A step the request did not ask for is kept as a refused step: nothing runs, and the person
    # sees why. It is never dropped silently and never promoted to a runnable plan.
    assert outcome.result.status is PlanStatus.REJECTED
    tv_steps = [step for step in outcome.result.steps if step.device_id == LIVING_TV]
    assert tv_steps and all(step.outcome == "deny" for step in tv_steps)
    assert outcome.result.can_run is False


def test_an_excluded_device_is_not_selected_even_when_the_model_proposes_it(
    client: TestClient,
) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _script(
            _frame(
                basis="inferred",
                goal="tắt thiết bị",
                scope={
                    "room_ids": ["room-living"],
                    "state": "on",
                    "exclude_device_ids": [LIVING_TV],
                },
            ),
            _proposal((LIVING_LIGHT, "on_off", False), (LIVING_TV, "on_off", False)),
        )
    )
    outcome = _model_plan(control, provider, "Có gì nên tắt ở phòng khách không")
    selected = {step.device_id for step in outcome.result.steps}
    assert LIVING_TV not in selected
    assert outcome.result.status is not PlanStatus.READY


def test_a_multi_device_model_plan_is_confirmed_on_every_path(client: TestClient) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _script(
            _frame(basis="inferred", goal="chuẩn bị", scope={"room_ids": ["room-living"]}),
            _proposal((LIVING_LIGHT, "on_off", True), (LIVING_AC, "on_off", True)),
        )
    )
    outcome = _model_plan(control, provider, "Chuẩn bị phòng khách giúp tôi nhé")
    # An inferred request is a pending plan that needs the person's confirmation (ADR 0015, 13.1).
    assert outcome.result.status is PlanStatus.NEEDS_CONFIRMATION
    assert outcome.result.can_run is True
    assert outcome.result.questions and "Bạn có muốn" in outcome.result.questions[0]
