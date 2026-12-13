"""Phase 6A: provider tool-calling contract, tool registry, bounded loop and planner integration.

Every provider here is scripted. No test sends a request to a real model: the network guard
below fails any attempt. The tests check authorization (home scope), limits, malformed input,
and that no tool path changes a device.
"""

import json
import urllib.error
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent import tool_registry
from smarthome.agent.llm import (
    AnthropicProvider,
    Completion,
    LlmError,
    _post_json,
    anthropic_parse_turn,
    anthropic_turn_request,
    gemini_parse_turn,
    gemini_turn_request,
)
from smarthome.agent.plan import PlanStatus
from smarthome.agent.planner import plan_request
from smarthome.agent.quota import BudgetedProvider, QuotaExceededError
from smarthome.agent.tool_contract import (
    AssistantTurn,
    ModelTurn,
    ToolCall,
    ToolSpec,
    UserMessage,
    supports_tool_calling,
)
from smarthome.agent.tool_loop import ToolLoopLimits, run_tool_loop
from smarthome.agent.tool_registry import (
    PROPOSE_TOOL,
    ToolContext,
    ToolDef,
    ToolRegistry,
    default_registry,
    validate_arguments,
)
from smarthome.api.main import create_app
from smarthome.control.policy import Actor, Role
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.models import DeviceType

ORIGIN = "https://home.example"


@pytest.fixture(autouse=True)
def _refuse_llm_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unit test attempted a real LLM network call")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)


class ScriptedToolProvider:
    """Replays scripted turns. An item that is an exception is raised instead of returned."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"
    requires_intent = True
    supports_tools = True

    def __init__(self, turns: list[ModelTurn | Exception]) -> None:
        self._turns = list(turns)
        self.calls = 0
        self.transcript_sizes: list[int] = []

    def complete_turn(self, system: str, transcript: Any, tools: Any) -> ModelTurn:
        self.calls += 1
        self.transcript_sizes.append(len(transcript))
        item = self._turns.pop(0) if self._turns else ModelTurn(text=None)
        if isinstance(item, Exception):
            raise item
        return item

    def complete_detailed(self, system: str, user: str) -> Completion:
        raise AssertionError("the tool path must not call the text method")


class ScriptedTextProvider:
    """Only the text method: capability detection must keep it on the text path."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.text_calls = 0

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.text_calls += 1
        return Completion(text=self.reply)


def _call(name: str, arguments: dict[str, Any] | None = None, call_id: str = "c") -> ToolCall:
    return ToolCall(call_id=call_id, name=name, arguments=arguments or {})


def _turn(*calls: ToolCall) -> ModelTurn:
    return ModelTurn(text=None, tool_calls=tuple(calls))


def _owner() -> Actor:
    return Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)


def _client() -> TestClient:
    settings = Settings(
        _env_file=None, environment="test", dev_identity_enabled=True, allowed_origins=(ORIGIN,)
    )
    return TestClient(create_app(settings), base_url=ORIGIN)


@pytest.fixture
def client() -> Any:
    with _client() as opened:
        yield opened


@pytest.fixture
def control(client: TestClient) -> Any:
    return client.app.state.control


def _command_count(client: TestClient) -> int:
    commands = client.portal.call(client.app.state.control.list_commands, HOME_ID, 200)
    return len(commands)


def _context(control: Any, actor: Actor | None = None) -> ToolContext:
    return ToolContext(actor=actor or _owner(), control=control)


def _device_of_type(control: Any, kind: DeviceType) -> Any:
    return next(d for d in control.home_devices(HOME_ID) if d.type is kind)


LIMITS = ToolLoopLimits(
    max_iterations=4, max_tool_calls=6, max_seconds=60.0, max_total_tokens=100_000
)


# --- Registry, schema and authorization
# ----------------------------------------------------------------------------


def test_default_registry_exposes_read_tools_and_one_propose_tool() -> None:
    registry = default_registry()
    # declare_intent (Phase 6B, ADR 0015) is read-only: it resolves a structured intent and
    # changes nothing. It joined the read tools in Phase 6B.
    assert registry.names() == (
        "declare_intent",
        "get_device_state",
        "get_environment",
        "list_devices",
        "list_rooms",
        PROPOSE_TOOL,
    )
    # No command, execution, SQL, shell or HTTP tool is registered.
    forbidden = ("execute", "command", "sql", "shell", "http", "control", "admin")
    assert not [n for n in registry.names() if any(f in n for f in forbidden)]


def test_registry_rejects_unsafe_or_malformed_registrations() -> None:
    registry = ToolRegistry()
    handler = tool_registry._list_rooms
    empty_object = {"type": "object", "properties": {}}
    with pytest.raises(ValueError):
        registry.register(ToolDef("Bad Name", "x", empty_object, handler))
    with pytest.raises(ValueError):
        registry.register(ToolDef("writes", "x", empty_object, handler, read_only=False))
    with pytest.raises(ValueError):
        registry.register(ToolDef("no_handler", "x", empty_object, None))
    with pytest.raises(ValueError):
        registry.register(ToolDef("not_object", "x", {"type": "array"}, handler))
    registry.register(ToolDef("ok_tool", "x", empty_object, handler))
    with pytest.raises(ValueError):
        registry.register(ToolDef("ok_tool", "x", empty_object, handler))


def test_unknown_tool_is_refused_without_running(control: Any) -> None:
    result = default_registry().invoke(_call("set_all_lights_on"), _context(control))
    assert not result.ok and result.error == "unknown_tool"


def test_propose_tool_is_never_executed_through_the_registry(control: Any) -> None:
    result = default_registry().invoke(_call(PROPOSE_TOOL, {"status": "plan"}), _context(control))
    assert not result.ok and result.error == "unknown_tool"


@pytest.mark.parametrize(
    "arguments",
    [
        {"room_id": "x", "extra": True},  # unexpected field
        {"room_id": 5},  # wrong type
        {"device_type": "toaster"},  # outside the enum
        {"room_id": "x" * 65},  # too long
    ],
)
def test_invalid_arguments_are_refused_before_the_handler_runs(
    control: Any, arguments: dict[str, Any]
) -> None:
    result = default_registry().invoke(_call("list_devices", arguments), _context(control))
    assert not result.ok and result.error == "invalid_arguments"


def test_list_devices_returns_only_the_actor_home(control: Any) -> None:
    outsider = Actor(user_id="user-x", home_id="home-other", role=Role.OWNER)
    result = default_registry().invoke(_call("list_devices"), _context(control, outsider))
    assert result.ok
    assert result.payload == {"devices": []}


def test_device_of_another_home_reports_not_found(control: Any) -> None:
    device = _device_of_type(control, DeviceType.LIGHT)
    outsider = Actor(user_id="user-x", home_id="home-other", role=Role.OWNER)
    result = default_registry().invoke(
        _call("get_device_state", {"device_id": device.id}), _context(control, outsider)
    )
    assert not result.ok and result.error == "not_found"


def test_get_device_state_returns_freshness_for_the_home_device(control: Any) -> None:
    light = _device_of_type(control, DeviceType.LIGHT)
    result = default_registry().invoke(
        _call("get_device_state", {"device_id": light.id}), _context(control)
    )
    assert result.ok
    device = result.payload["device"]
    assert device["device_id"] == light.id
    assert all("state" in cap for cap in device["capabilities"])


def test_tool_result_size_is_bounded(control: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool_registry, "MAX_RESULT_CHARS", 20)
    result = default_registry().invoke(_call("list_rooms"), _context(control))
    assert not result.ok and result.error == "result_too_large"


def test_validate_arguments_reports_types_enums_and_limits() -> None:
    schema = {
        "type": "object",
        "properties": {
            "n": {"type": "integer", "minimum": 1, "maximum": 3},
            "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
        },
        "required": ["n"],
        "additionalProperties": False,
    }
    assert validate_arguments(schema, {"n": 2, "tags": ["a"]}) == []
    assert "$.n: required" in validate_arguments(schema, {})[0] or validate_arguments(schema, {})
    assert validate_arguments(schema, {"n": True})  # a bool is not an integer
    assert validate_arguments(schema, {"n": 9})
    assert validate_arguments(schema, {"n": 1, "tags": ["a", "b", "c"]})


# --- Bounded loop ---------------------------------------------------------------------------------
# ------------------


def _run(provider: Any, control: Any, limits: ToolLoopLimits = LIMITS, clock: Any = None) -> Any:
    kwargs: dict[str, Any] = {}
    if clock is not None:
        kwargs["clock"] = clock
    return run_tool_loop(
        provider, "system", "request", default_registry(), _context(control), limits, **kwargs
    )


def test_loop_returns_text_when_the_model_answers_without_tools(control: Any) -> None:
    provider = ScriptedToolProvider([ModelTurn(text='{"status":"answered"}')])
    outcome = _run(provider, control)
    assert outcome.status == "text"
    assert outcome.text == '{"status":"answered"}'
    assert outcome.iterations == 1


def test_loop_reads_then_returns_a_candidate_proposal(control: Any) -> None:
    light = _device_of_type(control, DeviceType.LIGHT)
    proposal = {
        "status": "plan",
        "intent": "act",
        "summary": "Bật đèn",
        "steps": [{"device_id": light.id, "capability": "power", "value": "on"}],
        "questions": [],
    }
    provider = ScriptedToolProvider(
        [_turn(_call("list_devices", {}, "a")), _turn(_call(PROPOSE_TOOL, proposal, "b"))]
    )
    outcome = _run(provider, control)
    assert outcome.status == "proposal"
    assert json.loads(outcome.proposal_json or "{}")["steps"][0]["device_id"] == light.id
    assert outcome.iterations == 2
    assert outcome.tool_names == ("list_devices", PROPOSE_TOOL)


def test_unknown_tool_is_reported_back_and_the_loop_continues(control: Any) -> None:
    provider = ScriptedToolProvider(
        [_turn(_call("run_shell", {"cmd": "ls"}, "a")), ModelTurn(text='{"status":"answered"}')]
    )
    outcome = _run(provider, control)
    assert outcome.status == "text"
    assert outcome.refused_calls == 1


def test_invalid_proposal_arguments_do_not_become_a_plan(control: Any) -> None:
    # The bad proposal is answered with an error result; the model then gives an empty reply.
    provider = ScriptedToolProvider([_turn(_call(PROPOSE_TOOL, {"status": "plan", "bogus": 1}))])
    outcome = _run(provider, control)
    assert outcome.status == "failed"
    assert outcome.failure == "empty_response"
    assert outcome.proposal_json is None
    assert outcome.refused_calls == 1


def test_repeated_identical_call_stops_the_loop(control: Any) -> None:
    same = _call("list_rooms", {}, "x")
    provider = ScriptedToolProvider([_turn(same) for _ in range(6)])
    outcome = _run(provider, control, ToolLoopLimits(max_iterations=8, max_tool_calls=20))
    assert outcome.status == "failed"
    assert outcome.failure == "loop_detected"


def test_iteration_limit_fails_closed(control: Any) -> None:
    provider = ScriptedToolProvider([_turn(_call("list_rooms", {}, str(i))) for i in range(2)])
    outcome = _run(provider, control, ToolLoopLimits(max_iterations=2, max_tool_calls=20))
    assert outcome.status == "failed"
    assert outcome.failure == "iteration_limit"
    assert outcome.iterations == 2


def test_tool_call_limit_fails_closed(control: Any) -> None:
    calls = (_call("list_rooms", {}, "a"), _call("list_devices", {}, "b"))
    provider = ScriptedToolProvider([_turn(*calls)])
    outcome = _run(provider, control, ToolLoopLimits(max_iterations=4, max_tool_calls=1))
    assert outcome.status == "failed"
    assert outcome.failure == "tool_limit"


def test_time_limit_fails_closed_with_a_fake_clock(control: Any) -> None:
    ticks = iter([0.0, 0.0, 99.0, 99.0, 99.0])
    provider = ScriptedToolProvider([_turn(_call("list_rooms", {}, "a"))])
    outcome = _run(provider, control, LIMITS, clock=lambda: next(ticks))
    assert outcome.status == "failed"
    assert outcome.failure == "time_limit"


def test_token_limit_stops_before_another_turn(control: Any) -> None:
    # The limit is checked before each turn. A turn that crosses it has already been paid for, so
    # the limit can be exceeded by one reply. The hard bound is the quota reservation.
    big = ModelTurn(text=None, tool_calls=(_call("list_rooms", {}, "a"),), input_tokens=900)
    provider = ScriptedToolProvider([big, big, big])
    outcome = _run(
        provider,
        control,
        ToolLoopLimits(max_iterations=4, max_tool_calls=9, max_total_tokens=1_000),
    )
    assert outcome.status == "failed"
    assert outcome.failure == "token_limit"
    assert provider.calls == 2


def test_provider_timeout_is_reported_as_a_fixed_code(control: Any) -> None:
    provider = ScriptedToolProvider([LlmError("provider timed out", "timeout")])
    outcome = _run(provider, control)
    assert outcome.status == "failed"
    assert outcome.failure == "timeout"


def test_malformed_provider_turn_fails_closed(control: Any) -> None:
    provider = ScriptedToolProvider([KeyError("internal")])
    outcome = _run(provider, control)
    assert outcome.status == "failed"
    assert outcome.failure == "malformed_turn"


def test_empty_model_reply_fails_closed(control: Any) -> None:
    provider = ScriptedToolProvider([ModelTurn(text="   ")])
    outcome = _run(provider, control)
    assert outcome.status == "failed"
    assert outcome.failure == "empty_response"


def test_quota_refusal_propagates_to_the_route_and_is_not_swallowed(control: Any) -> None:
    class Refused(ScriptedToolProvider):
        def complete_turn(self, system: str, transcript: Any, tools: Any) -> ModelTurn:
            raise QuotaExceededError.__new__(QuotaExceededError)

    with pytest.raises(QuotaExceededError):
        _run(Refused([]), control)


# --- Provider contract and wire formats
# ----------------------------------------------------------------------------


def test_capability_detection_requires_a_declared_tool_method() -> None:
    assert not supports_tool_calling(None)
    assert not supports_tool_calling(ScriptedTextProvider("{}"))
    assert supports_tool_calling(ScriptedToolProvider([]))


def test_anthropic_request_carries_tools_and_never_the_api_key() -> None:
    secret = "sk-test-SECRET-VALUE"
    provider = AnthropicProvider(secret, "claude-haiku-5-5", 5.0)
    spec = ToolSpec("list_rooms", "List rooms.", {"type": "object", "properties": {}})
    body = anthropic_turn_request(
        provider.model,
        "sys",
        [UserMessage("hi"), AssistantTurn(_turn(_call("list_rooms")))],
        [spec],
    )
    assert body["tools"][0]["name"] == "list_rooms"
    assert secret not in json.dumps(body)


def test_anthropic_parses_text_and_tool_use_blocks() -> None:
    payload = {
        "model": "claude-haiku-5-5",
        "content": [
            {"type": "text", "text": "Đang xem nhà."},
            {"type": "tool_use", "id": "toolu_1", "name": "list_rooms", "input": {}},
        ],
        "usage": {"input_tokens": 12, "output_tokens": 3},
    }
    turn = anthropic_parse_turn(payload)
    assert turn.text == "Đang xem nhà."
    assert turn.tool_calls == (ToolCall("toolu_1", "list_rooms", {}),)
    assert (turn.input_tokens, turn.output_tokens) == (12, 3)


def test_anthropic_rejects_a_reply_without_content() -> None:
    with pytest.raises(LlmError) as failure:
        anthropic_parse_turn({"id": "x"})
    assert failure.value.reason == "invalid_response"


def test_gemini_parses_function_calls_and_skips_thought_parts() -> None:
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"thought": True, "text": "private reasoning"},
                        {
                            "functionCall": {
                                "name": "get_environment",
                                "args": {"room_id": "kitchen"},
                            }
                        },
                    ]
                }
            }
        ],
        "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2},
    }
    turn = gemini_parse_turn(payload)
    assert turn.text is None
    assert turn.tool_calls[0].name == "get_environment"
    assert turn.tool_calls[0].arguments == {"room_id": "kitchen"}
    assert turn.input_tokens == 7


def test_gemini_empty_candidates_is_an_empty_response() -> None:
    with pytest.raises(LlmError) as failure:
        gemini_parse_turn({"candidates": []})
    assert failure.value.reason == "empty_response"


def test_gemini_request_uses_upper_case_schema_types() -> None:
    spec = ToolSpec("list_rooms", "x", {"type": "object", "properties": {"n": {"type": "integer"}}})
    body = gemini_turn_request("sys", [UserMessage("hi")], [spec])
    declaration = body["tools"][0]["functionDeclarations"][0]
    assert declaration["parameters"]["type"] == "OBJECT"
    assert declaration["parameters"]["properties"]["n"]["type"] == "INTEGER"


def test_http_errors_never_expose_the_key_or_the_body(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "AIza-LEAKCHECK-VALUE"

    def fail(*_args: object, **_kwargs: object) -> None:
        raise urllib.error.HTTPError("https://x", 401, secret, None, None)

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", fail)
    with pytest.raises(LlmError) as failure:
        _post_json("https://x", {}, {}, 1.0, secret)
    assert failure.value.reason == "auth_failed"
    assert secret not in str(failure.value)


def test_timeout_is_mapped_to_the_timeout_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*_args: object, **_kwargs: object) -> None:
        raise TimeoutError("slow")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", slow)
    with pytest.raises(LlmError) as failure:
        _post_json("https://x", {}, {}, 1.0, "k")
    assert failure.value.reason == "timeout"


# --- Budgeted turns
# -------------------------------------------------------------------------------------------------


def test_budgeted_turns_reserve_each_call_and_stop_at_the_budget() -> None:
    reserved: list[int] = []
    finished: list[bool] = []

    def reserve(estimate: int) -> object:
        reserved.append(estimate)
        return object()

    def finish(_attempt: object, sent: bool, _completion: object) -> None:
        finished.append(sent)

    inner = ScriptedToolProvider([ModelTurn(text="{}"), ModelTurn(text="{}")])
    budgeted = BudgetedProvider(
        inner, reserve=reserve, finish=finish, max_prompt_chars=10_000, max_calls=2
    )
    spec = ToolSpec("list_rooms", "x", {"type": "object"})
    budgeted.complete_turn("s", [UserMessage("a")], [spec])
    budgeted.complete_turn("s", [UserMessage("a")], [spec])
    assert len(reserved) == 2 and len(finished) == 2
    with pytest.raises(Exception, match="beyond this request"):
        budgeted.complete_turn("s", [UserMessage("a")], [spec])
    assert inner.calls == 2


def test_budgeted_provider_forwards_the_tool_capability() -> None:
    budgeted = BudgetedProvider(
        ScriptedToolProvider([]),
        reserve=lambda _n: object(),
        finish=lambda *_a: None,
        max_prompt_chars=10_000,
    )
    assert supports_tool_calling(budgeted)
    text_only = BudgetedProvider(
        ScriptedTextProvider("{}"),
        reserve=lambda _n: object(),
        finish=lambda *_a: None,
        max_prompt_chars=10_000,
    )
    assert not supports_tool_calling(text_only)


# --- Planner integration
# ---------------------------------------------------------------------------------------------


def _proposal(device_id: str, summary: str = "Bật đèn") -> dict[str, Any]:
    return {
        "status": "plan",
        "intent": "act",
        "summary": summary,
        "steps": [{"device_id": device_id, "capability": "on_off", "value": True}],
        "questions": [],
    }


def test_unseen_wording_is_read_from_the_home_then_checked_and_not_run(
    client: TestClient, control: Any
) -> None:
    light = _device_of_type(control, DeviceType.LIGHT)
    provider = ScriptedToolProvider(
        [
            _turn(_call("list_devices", {"room_id": light.room_id}, "a")),
            _turn(_call(PROPOSE_TOOL, _proposal(light.id), "b")),
        ]
    )
    before = _command_count(client)
    outcome = plan_request(
        "Làm ơn cho đèn ở đó sáng lên giúp tôi với",
        _owner(),
        control,
        provider,
        tool_limits=LIMITS,
    )
    # Two model turns: the read, then the proposal. The proposal is checked, not executed.
    assert provider.calls == 2
    assert outcome.result.route == "llm"
    # The intent gate holds the model's candidate as a pending plan (ADR 0015, 13.1): the request
    # does not name the device, so nothing runs before the person confirms the visible steps.
    assert outcome.result.status is PlanStatus.NEEDS_CONFIRMATION
    assert outcome.result.can_run is True
    assert [s.outcome for s in outcome.result.steps] == ["require_confirmation"]
    assert any(light.name in question for question in outcome.result.questions)
    assert _command_count(client) == before


def test_a_proposal_naming_an_invented_device_is_rejected(client: TestClient, control: Any) -> None:
    provider = ScriptedToolProvider([_turn(_call(PROPOSE_TOOL, _proposal("dev-invented"), "b"))])
    # Wording the deterministic router does not handle, so the model path runs.
    outcome = plan_request(
        "Phòng khách hơi tối, bạn lo giúp tôi nhé",
        _owner(),
        control,
        provider,
        tool_limits=LIMITS,
    )
    assert provider.calls == 1
    # The invented step is kept only as a denied step; it is never runnable and the plan cannot run.
    # Phase 6B hardening (ADR 0015): the model's id is not echoed back, not even in a denied step.
    assert "dev-invented" not in outcome.result.model_dump_json()
    denied = [step for step in outcome.result.steps if step.reason_code == "UNKNOWN_DEVICE"]
    assert denied and all(step.outcome == "deny" for step in denied)
    assert outcome.result.can_run is False


def test_a_proposal_from_a_question_never_becomes_runnable(
    client: TestClient, control: Any
) -> None:
    light = _device_of_type(control, DeviceType.LIGHT)
    provider = ScriptedToolProvider([_turn(_call(PROPOSE_TOOL, _proposal(light.id), "b"))])
    before = _command_count(client)
    outcome = plan_request(
        "Đèn phòng khách đang bật không?", _owner(), control, provider, tool_limits=LIMITS
    )
    assert outcome.result.can_run is False
    assert _command_count(client) == before


def test_a_model_unlock_of_the_front_door_is_never_runnable_for_an_unrelated_request(
    client: TestClient, control: Any
) -> None:
    # Regression for the AI-CTX-01 class of failure: the request is about the living room, but the
    # proposal unlocks the front door. The step must be denied or held, never run unprompted.
    lock = next(d for d in control.home_devices(HOME_ID) if d.type is DeviceType.LOCK)
    unlock = {
        "status": "plan",
        "intent": "act",
        "summary": "Mở khóa cửa",
        "steps": [{"device_id": lock.id, "capability": "lock", "value": "unlocked"}],
        "questions": [],
    }
    provider = ScriptedToolProvider([_turn(_call(PROPOSE_TOOL, unlock, "b"))])
    before = _command_count(client)
    outcome = plan_request(
        "Tắt các thiết bị đang bật ở phòng khách giúp tôi",
        _owner(),
        control,
        provider,
        tool_limits=LIMITS,
    )
    assert outcome.result.can_run is False
    assert all(
        step.outcome != "allow" for step in outcome.result.steps if step.device_id == lock.id
    )
    assert _command_count(client) == before


def test_a_loop_failure_produces_no_plan_and_a_fixed_error_code(
    client: TestClient, control: Any
) -> None:
    provider = ScriptedToolProvider([LlmError("provider timed out", "timeout")])
    outcome = plan_request(
        "Thử một yêu cầu chưa rõ nghĩa", _owner(), control, provider, tool_limits=LIMITS
    )
    assert outcome.result.status is PlanStatus.LLM_UNAVAILABLE
    assert outcome.interaction.error_code == "tool_loop_timeout"
    assert outcome.result.steps == []
    assert outcome.result.can_run is False


def test_without_tool_limits_a_tool_capable_provider_keeps_the_text_path(
    client: TestClient, control: Any
) -> None:
    provider = ScriptedTextProvider(
        '{"status": "answered", "summary": "x", "steps": [], "questions": []}'
    )
    plan_request("Thử một yêu cầu chưa rõ nghĩa", _owner(), control, provider)
    assert provider.text_calls == 1


def test_text_only_provider_keeps_the_text_path_even_with_limits(
    client: TestClient, control: Any
) -> None:
    provider = ScriptedTextProvider(
        '{"status": "answered", "summary": "x", "steps": [], "questions": []}'
    )
    plan_request("Thử một yêu cầu chưa rõ nghĩa", _owner(), control, provider, tool_limits=LIMITS)
    assert provider.text_calls == 1


def test_deterministic_fast_path_does_not_call_the_provider(
    client: TestClient, control: Any
) -> None:
    provider = ScriptedToolProvider([])
    outcome = plan_request("Bật đèn phòng khách", _owner(), control, provider, tool_limits=LIMITS)
    assert outcome.result.route == "deterministic"
    assert provider.calls == 0


def test_default_settings_keep_tool_calling_disabled() -> None:
    assert Settings(_env_file=None).ai_tool_calling_enabled is False


# --- HTTP route: the flag decides whether the loop runs
# -------------------------------------------------------------


def _route_client(*, tool_calling: bool, provider: Any) -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        ai_intent_router_enabled=True,
        ai_plan_requests_per_minute=1_000,
        ai_plan_requests_per_minute_network=10_000,
        ai_tool_calling_enabled=tool_calling,
        allowed_origins=(ORIGIN,),
    )
    client = TestClient(create_app(settings), base_url=ORIGIN)
    client.app.state.planner_provider = provider
    return client


ROUTE_MESSAGE = "Phòng khách hơi tối, bạn lo giúp tôi nhé"


def _post_plan(client: TestClient, message: str) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/homes/{HOME_ID}/plans",
        json={"message": message},
        headers={"x-dev-user": "user-owner", "Origin": ORIGIN},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_route_runs_the_tool_loop_only_when_the_flag_is_on() -> None:
    off = ScriptedTextProvider(
        '{"status":"answered","intent":"explore","summary":"Đã xem","steps":[],"questions":[]}'
    )
    with _route_client(tool_calling=False, provider=off) as client:
        body = _post_plan(client, ROUTE_MESSAGE)
    assert off.text_calls == 1
    assert body["route"] == "llm"

    on = ScriptedToolProvider(
        [
            ModelTurn(
                text='{"status":"answered","intent":"explore",'
                '"summary":"Đã xem","steps":[],"questions":[]}'
            )
        ]
    )
    with _route_client(tool_calling=True, provider=on) as client:
        body = _post_plan(client, ROUTE_MESSAGE)
    assert on.calls == 1
    assert body["route"] == "llm"
    assert body["can_run"] is False


def test_a_guest_proposal_to_change_a_device_is_denied_on_the_tool_path(
    client: TestClient, control: Any
) -> None:
    light = _device_of_type(control, DeviceType.LIGHT)
    guest = Actor(user_id="user-guest", home_id=HOME_ID, role=Role.GUEST)
    off = {
        "status": "plan",
        "intent": "act",
        "summary": "Tắt đèn",
        "steps": [{"device_id": light.id, "capability": "on_off", "value": False}],
        "questions": [],
    }
    provider = ScriptedToolProvider([_turn(_call(PROPOSE_TOOL, off, "b"))])
    before = _command_count(client)
    outcome = plan_request(
        "Làm ơn tắt giúp tôi cái đèn ở phòng khách nhé",
        guest,
        control,
        provider,
        tool_limits=LIMITS,
    )
    assert outcome.result.can_run is False
    assert all(step.outcome != "allow" for step in outcome.result.steps)
    assert _command_count(client) == before
