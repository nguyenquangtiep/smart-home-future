"""Structured device plan (P0-15A): the LLM's proposal and its deterministic checks.

The model proposes a ``Proposal``. ``check_proposal`` then decides, step by step, with the same
``policy.evaluate`` that guards real commands, so planning and execution cannot disagree. Nothing
here touches a device: a plan is only a preview that a person may later run.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from smarthome.control.policy import Actor, CommandRequest, Origin, Outcome, evaluate
from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.models import Device
from smarthome.domain.state import DeviceView

MAX_STEPS = 8
MAX_QUESTIONS = 3


class ProposalStatus(StrEnum):
    PLAN = "plan"
    CLARIFY = "clarify"
    UNSUPPORTED = "unsupported"
    # The latest turn withdraws the request ("thôi", "hủy"). No step; recorded as unsupported
    # because the registry's status set (migration 0006) has no separate value for it.
    CANCEL = "cancel"


class PlanStatus(StrEnum):
    READY = "ready"  # every step is allowed
    NEEDS_CONFIRMATION = "needs_confirmation"  # allowed once the owner confirms
    REJECTED = "rejected"  # at least one step is denied; nothing in it may run
    CLARIFY = "clarify"  # the request is ambiguous; the user must answer first
    UNSUPPORTED = "unsupported"  # the request is outside what devices can do here
    LLM_UNAVAILABLE = "llm_unavailable"  # no provider configured, or the call failed
    INVALID_OUTPUT = "invalid_output"  # the model's answer did not match the schema


class ProposedStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(max_length=64)
    capability: CapabilityKind
    value: CommandValue
    why: str = Field(default="", max_length=200)


class Proposal(BaseModel):
    """What the model is asked to return. Anything outside this schema is rejected whole."""

    model_config = ConfigDict(extra="forbid")

    status: ProposalStatus
    summary: str = Field(default="", max_length=300)
    steps: list[ProposedStep] = Field(default_factory=list, max_length=MAX_STEPS)
    questions: list[str] = Field(default_factory=list, max_length=MAX_QUESTIONS)


class CheckedStep(BaseModel):
    device_id: str
    device_name: str | None
    capability: CapabilityKind
    value: CommandValue
    why: str
    outcome: str  # "allow" | "require_confirmation" | "deny"
    reason_code: str | None = None
    reason_message: str | None = None


class PlanResult(BaseModel):
    plan_id: str
    status: PlanStatus
    summary: str
    steps: list[CheckedStep]
    questions: list[str]
    # True when a person could approve and run it later. Planning itself never runs anything.
    can_run: bool
    provider: str | None
    model: str | None
    latency_ms: int
    # Set only when the plan was stored for approval: the approval must echo this digest.
    expires_at: datetime | None = None
    digest: str | None = None
    # True when the person withdrew the request in this turn (V5.0.3). Nothing is planned; the
    # client then withdraws any plan of the conversation still waiting for approval.
    cancelled: bool = False


UNKNOWN_DEVICE_MESSAGE = "Không tìm thấy thiết bị này trong nhà của bạn."
DUPLICATE_STEP_MESSAGE = "Bước này lặp lại một thao tác đã có trong kế hoạch."


def _deny(step: ProposedStep, device_name: str | None, code: str, message: str) -> CheckedStep:
    return CheckedStep(
        device_id=step.device_id,
        device_name=device_name,
        capability=step.capability,
        value=step.value,
        why=step.why,
        outcome=Outcome.DENY.value,
        reason_code=code,
        reason_message=message,
    )


def check_proposal(
    proposal: Proposal,
    actor: Actor,
    devices: Sequence[Device],
    views: Mapping[str, DeviceView],
) -> tuple[PlanStatus, list[CheckedStep], list[str]]:
    """Return the plan status, the checked steps and the questions for a proposal.

    ``devices`` and ``views`` are only the actor's own home. A device ID outside them is
    reported as unknown, which is also how a hallucinated device is handled.
    """
    if proposal.status is ProposalStatus.CLARIFY:
        questions = proposal.questions or ["Bạn muốn điều khiển thiết bị nào?"]
        return PlanStatus.CLARIFY, [], questions
    if proposal.status in (ProposalStatus.UNSUPPORTED, ProposalStatus.CANCEL) or not proposal.steps:
        return PlanStatus.UNSUPPORTED, [], []

    # The policy sees the request as coming from the agent: agent proposals never bypass the
    # confirmation rules that apply to people pressing buttons.
    agent_actor = actor.model_copy(update={"origin": Origin.AGENT})
    by_id = {device.id: device for device in devices}
    seen: set[tuple[str, CapabilityKind]] = set()
    checked: list[CheckedStep] = []
    for step in proposal.steps:
        device = by_id.get(step.device_id)
        if device is None:
            checked.append(_deny(step, None, "UNKNOWN_DEVICE", UNKNOWN_DEVICE_MESSAGE))
            continue
        key = (step.device_id, step.capability)
        if key in seen:
            checked.append(_deny(step, device.name, "DUPLICATE_STEP", DUPLICATE_STEP_MESSAGE))
            continue
        seen.add(key)
        decision = evaluate(
            agent_actor,
            device,
            CommandRequest(device_id=step.device_id, capability=step.capability, value=step.value),
            views[device.id],
        )
        reason = decision.reasons[0] if decision.reasons else None
        checked.append(
            CheckedStep(
                device_id=step.device_id,
                device_name=device.name,
                capability=step.capability,
                value=step.value,
                why=step.why,
                outcome=decision.outcome.value,
                reason_code=reason.code if reason else None,
                reason_message=reason.message if reason else None,
            )
        )

    outcomes = {step.outcome for step in checked}
    if Outcome.DENY.value in outcomes:
        status = PlanStatus.REJECTED
    elif Outcome.REQUIRE_CONFIRMATION.value in outcomes:
        status = PlanStatus.NEEDS_CONFIRMATION
    else:
        status = PlanStatus.READY
    return status, checked, []
