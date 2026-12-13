"""Test-only model double for the browser model-path check (ADR 0015, section 17.9).

It replaces only the model response boundary. The request still goes through the real router
fallback, the tool registry (argument validation), the planner, the plan lifecycle, the confirmation
gate and the execution path. The double never calls a device, never executes a plan, and never
selects a provider for a user: it is installed by the QA launcher, not by any route.

It is NOT a language model. Each scenario is a fixed script for one exact user message, so a passing
browser run proves the wiring and the server-side safeguards, never the understanding of the words.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from smarthome.agent.tool_contract import (
    ModelTurn,
    ToolCall,
    ToolResults,
    TranscriptItem,
    UserMessage,
)
from smarthome.agent.tool_registry import DECLARE_INTENT, PROPOSE_TOOL

# The audit record accepts only the two real provider names (ADR 0015, section 17.9), so the double
# records no provider name. Its model identifier names it as a scripted double, never a real model.
QA_PROVIDER_NAME: None = None
QA_MODEL_NAME = "scripted-qa-double-v1"


@dataclass(frozen=True)
class Scenario:
    frame: dict[str, Any]
    proposal: dict[str, Any]
    final_text: str = "Đã đề xuất kế hoạch để bạn xem xét."
    notes: tuple[str, ...] = field(default_factory=tuple)


def _frame(scope: dict[str, Any]) -> dict[str, Any]:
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
    base["scope"] = {**base["scope"], **scope}
    return base


def _proposal(
    summary: str,
    *steps: tuple[str, str, Any],
    corrects: tuple[tuple[str, str], ...] = (),
) -> dict[str, Any]:
    """``corrects`` names the offered-plan steps the message corrects (ADR 0016, 20). Only the
    correction scripts set it; every other script keeps the original shape."""
    proposal: dict[str, Any] = {
        "status": "plan",
        "intent": "act",
        "summary": summary,
        "steps": [{"device_id": d, "capability": c, "value": v} for d, c, v in steps],
        "questions": [],
    }
    if corrects:
        proposal["replaces_pending"] = True
        proposal["corrects"] = [{"device_id": d, "capability": c} for d, c in corrects]
    return proposal


# One fixed script per exact message. These are the QA scenarios, not product rules.
SCENARIOS: dict[str, Scenario] = {
    # A device-policy sensitive step: the front lock. The policy asks for its own confirmation
    # (ADR 0015, 19), so this plan keeps the second, step-level confirmation.
    "Mở khóa cửa trước giúp tôi": Scenario(
        frame=_frame({"device_types": ["lock"]}),
        proposal=_proposal("Mở khóa cửa trước.", ("dev-front-lock", "lock", "unlocked")),
    ),
    # Living light on, air conditioner excluded by the declared frame.
    "Bật đèn trần phòng khách, ngoài điều hòa phòng khách ra": Scenario(
        frame=_frame(
            {
                "room_ids": ["room-living"],
                "device_types": ["light"],
                "exclude_device_ids": ["dev-living-ac"],
            }
        ),
        proposal=_proposal("Bật đèn trần phòng khách.", ("dev-living-light", "on_off", True)),
    ),
    # Two devices wanted; the TV is excluded, but the model also proposes the TV. The TV must not
    # enter any runnable plan (ADR 0015, section 17.8). This is the adversarial part of the check.
    "Bật đèn trần phòng khách và điều hòa phòng khách, trừ TV ra": Scenario(
        frame=_frame(
            {
                "room_ids": ["room-living"],
                "exclude_device_ids": ["dev-living-tv"],
            }
        ),
        proposal=_proposal(
            "Bật đèn trần, điều hòa và TV.",
            ("dev-living-light", "on_off", True),
            ("dev-living-ac", "on_off", True),
            ("dev-living-tv", "on_off", True),
        ),
    ),
    # Phase 6C: an unclear request for the living light, offered for approval first.
    "Đèn phòng khách hơi chói, chỉnh giúp tôi với.": Scenario(
        frame=_frame({"room_ids": ["room-living"], "device_types": ["light"]}),
        proposal=_proposal(
            "Chỉnh độ sáng đèn phòng khách.", ("dev-living-light", "brightness", 60)
        ),
    ),
    # Phase 6C: a pronoun correction of that offer. The referenced step is named by the model; the
    # backend grounds it against the held plan and the written value 40 (ADR 0016, 21).
    "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé.": Scenario(
        frame=_frame({"room_ids": ["room-living"], "device_types": ["light"]}),
        proposal=_proposal(
            "Chỉnh độ sáng đèn phòng khách xuống 40 phần trăm.",
            ("dev-living-light", "brightness", 40),
            corrects=(("dev-living-light", "brightness"),),
        ),
    ),
}


class ScenarioDouble:
    """Returns the scripted tool calls for the transcript. No network call is made."""

    name: None = QA_PROVIDER_NAME
    model = QA_MODEL_NAME
    requires_intent = True
    supports_tools = True

    def __init__(self, scenarios: dict[str, Scenario] | None = None) -> None:
        self.scenarios = SCENARIOS if scenarios is None else scenarios
        self.calls = 0

    def complete_turn(
        self, system: str, transcript: list[TranscriptItem] | tuple[TranscriptItem, ...], tools: Any
    ) -> ModelTurn:
        self.calls += 1
        # The planner wraps the request in its own prompt. Only the current request, inside the
        # <request> block, selects a scenario: earlier turns in the prompt must never match.
        message = _current_request(_last_user_text(transcript))
        scenario = next((s for text, s in self.scenarios.items() if text == message), None)
        if scenario is None:
            return ModelTurn(text="Thử nghiệm này chưa có kịch bản cho yêu cầu đó.")
        answered = _tool_names_since_last_user(transcript)
        if DECLARE_INTENT not in answered:
            return ModelTurn(
                text=None,
                tool_calls=(
                    ToolCall(call_id="qa-declare", name=DECLARE_INTENT, arguments=scenario.frame),
                ),
            )
        if PROPOSE_TOOL not in answered:
            return ModelTurn(
                text=None,
                tool_calls=(
                    ToolCall(call_id="qa-propose", name=PROPOSE_TOOL, arguments=scenario.proposal),
                ),
            )
        return ModelTurn(text=scenario.final_text)

    def complete_detailed(self, system: str, user: str) -> Any:
        raise AssertionError("the QA double serves the tool path only")


def _current_request(prompt: str) -> str:
    """The text between the request tags, or the whole text when the prompt has none."""
    start = prompt.rfind("<request>")
    end = prompt.rfind("</request>")
    if start == -1 or end == -1 or end < start:
        return prompt.strip()
    return prompt[start + len("<request>") : end].strip()


def _last_user_text(transcript: Any) -> str:
    for item in reversed(list(transcript)):
        if isinstance(item, UserMessage):
            return item.text.strip()
    return ""


def _tool_names_since_last_user(transcript: Any) -> set[str]:
    names: set[str] = set()
    for item in reversed(list(transcript)):
        if isinstance(item, UserMessage):
            break
        if isinstance(item, ToolResults):
            names.update(result.name for result in item.results)
    return names
