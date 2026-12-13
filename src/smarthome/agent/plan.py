"""Structured device plan (P0-15A): the LLM's proposal and its deterministic checks.

The model proposes a ``Proposal``. ``check_proposal`` then decides, step by step, with the same
``policy.evaluate`` that guards real commands, so planning and execution cannot disagree. Nothing
here touches a device: a plan is only a preview that a person may later run.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from smarthome.agent.context import EMPTY_CONTEXT, ConversationContext, Temporal
from smarthome.control.policy import Actor, CommandRequest, Origin, Outcome, evaluate
from smarthome.control.preferences import AppliedPreference
from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.models import Device
from smarthome.domain.relative import apply_relative
from smarthome.domain.satisfaction import requested_state_holds
from smarthome.domain.state import DeviceView, DisplayStatus

MAX_STEPS = 8
MAX_QUESTIONS = 3
# Long enough for a short conversational answer or a piece of household advice.
MAX_SUMMARY = 600


class ProposalStatus(StrEnum):
    PLAN = "plan"  # an executable device plan, checked step by step
    # A conversational reply: an answer, a state explanation, advice or a trade-off.
    # It never carries steps and never changes a device.
    ANSWER = "answer"
    # A suggestion for a later or conditional time. It may show steps, but none is runnable now.
    ADVISORY = "advisory"
    CLARIFY = "clarify"
    UNSUPPORTED = "unsupported"
    # The latest turn withdraws the request ("thôi", "hủy"). No step.
    CANCEL = "cancel"


class Intent(StrEnum):
    """What the latest message asks for. The model generates it; it is not independent proof that
    the person authorized anything.

    Only ``ACT`` (an explicit request to do something now) and ``AGREE`` (the person accepts an
    action the assistant just proposed) may yield a plan. An explanation, advice or a question
    about a value ("27 độ thì sao?") is not authorization, whatever the history says. Authorization
    is enforced by the rest of the chain: the policy, the stored exact plan, and the approval that
    a person gives before any command is created."""

    EXPLORE = "explore"  # a question about a state or a value; no action is requested
    ADVISE = "advise"  # the person asks what to do, or for an opinion
    AGREE = "agree"  # the person accepts the assistant's latest proposal
    ACT = "act"  # the person asks for a device action now


class PlanStatus(StrEnum):
    READY = "ready"  # every step is allowed
    NEEDS_CONFIRMATION = "needs_confirmation"  # allowed once the owner confirms
    REJECTED = "rejected"  # at least one step is invalid for this home or device; nothing may run
    # C-6B-11 (Phase 6B): a denial by authorization or by policy has its own outcome, so it is not
    # shown as a generic rejection. Both are denials: nothing in the plan may run.
    AUTHORIZATION_DENIED = "authorization_denied"  # the role or the home does not allow the step
    POLICY_DENIED = "policy_denied"  # a control policy rule denies the step (for example read-only)
    CLARIFY = "clarify"  # the request is ambiguous; the user must answer first
    UNSUPPORTED = "unsupported"  # the request is outside what devices can do here
    LLM_UNAVAILABLE = "llm_unavailable"  # no provider configured, or the call failed
    INVALID_OUTPUT = "invalid_output"  # the model's answer did not match the schema
    # V5.0.3 (migration 0008). None of these can be run.
    ADVISORY = "advisory"  # a recommendation for later (a future or conditional intent)
    ANSWERED = "answered"  # an informational reply, such as current device status
    CANCELLED = "cancelled"  # the person withdrew the request


class RelativeOp(BaseModel):
    """A relative change the model expresses instead of an absolute value (ADR 0016, 15).

    The server reads the device's current value and does the arithmetic (domain/relative.py)."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["increase", "decrease"]
    delta: float = Field(gt=0, le=1000)
    unit: str | None = Field(default=None, max_length=8)


class ProposedStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(max_length=64)
    capability: CapabilityKind
    # Exactly one of ``value`` (an absolute target) or ``relative`` (a change from the current).
    value: CommandValue | None = None
    relative: RelativeOp | None = None
    why: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _value_or_relative(self) -> "ProposedStep":
        if (self.value is None) == (self.relative is None):
            raise ValueError("a step needs exactly one of value or relative")
        return self


class CorrectionRef(BaseModel):
    """A step of the offered plan that the latest request corrects (ADR 0016, 20). It names the
    device and capability the person means. The server accepts it only when it matches a step of
    the held plan; the model cannot name a device outside that plan."""

    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=1, max_length=64)
    capability: CapabilityKind


class Proposal(BaseModel):
    """What the model is asked to return. Anything outside this schema is rejected whole."""

    model_config = ConfigDict(extra="forbid")

    status: ProposalStatus
    # None for deterministic proposals and historical scripted replies. A live provider's plan
    # without ACT or AGREE is rejected by the planner (``LlmProvider.requires_intent``); nothing
    # infers a missing intent.
    intent: Intent | None = None
    summary: str = Field(default="", max_length=MAX_SUMMARY)
    steps: list[ProposedStep] = Field(default_factory=list, max_length=MAX_STEPS)
    questions: list[str] = Field(default_factory=list, max_length=MAX_QUESTIONS)
    # True when the latest message clearly corrects or replaces the plan the person was offered
    # (ADR 0016, 16). The server acts on it only with a verified reference to a live pending plan
    # that shares a device and capability with these steps. The model's claim alone is not enough.
    replaces_pending: bool = False
    # ADR 0016, 20: the offered-plan steps this request corrects. Required, with replaces_pending,
    # before the server holds or supersedes a plan.
    corrects: list[CorrectionRef] = Field(default_factory=list, max_length=MAX_STEPS)

    @model_validator(mode="after")
    def _replies_are_consistent(self) -> "Proposal":
        """A reply must agree with its own status. A mismatch is malformed output (invalid_output),
        never a request the backend cannot handle (unsupported).

        - An answer or a suggestion must say something.
        - A plan is executable only with at least one step. Without steps it is rejected here, so
          it cannot become runnable and is not mistaken for an unsupported request."""
        if (
            self.status in (ProposalStatus.ANSWER, ProposalStatus.ADVISORY)
            and not self.summary.strip()
        ):
            raise ValueError("an answer or advisory reply needs a summary")
        if self.status is ProposalStatus.PLAN and not self.steps:
            raise ValueError("a plan needs at least one step")
        if self.status is ProposalStatus.PLAN and self.intent in (Intent.EXPLORE, Intent.ADVISE):
            raise ValueError("a plan needs an explicit request to act or an agreement")
        return self


class CheckedStep(BaseModel):
    device_id: str
    device_name: str | None
    capability: CapabilityKind
    value: CommandValue
    why: str
    outcome: str  # "allow" | "require_confirmation" | "deny"
    reason_code: str | None = None
    reason_message: str | None = None
    # The device already holds the requested state on trustworthy data: nothing to send.
    already_satisfied: bool = False
    # The device policy itself asked for confirmation of this step (lock, door, other sensitive
    # capabilities). Recorded before any planner relabelling, so it stays a policy fact.
    policy_confirmation: bool = False
    # Relative change provenance (ADR 0016, 15): the authoritative base the server calculated from.
    relative_base: float | None = None
    relative_operation: str | None = None
    relative_delta: float | None = None
    relative_unit: str | None = None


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
    # True when the person withdrew the request in this turn (V5.0.3). Nothing is planned.
    cancelled: bool = False
    # Set only when the server withdrew a stored plan in this turn, after it confirmed the
    # withdrawal. The client shows a plan as withdrawn only when this is set (or on reload).
    withdrawn_plan_id: str | None = None
    # ADR 0016, 19. Set only when the server put the referenced pending plan on hold
    # (awaiting_replacement) in this turn. The plan is unchanged and cannot run.
    held_plan_id: str | None = None
    # V5.0.3. How the request was handled: by the deterministic router (no model call) or the model.
    route: Literal["deterministic", "llm"] | None = None
    # Personal preferences used to fill open parameters, with their versions (ADR 0017). Only the
    # deterministic goal route uses them; the model path never receives them.
    applied_preferences: list[AppliedPreference] = Field(default_factory=list)
    # Extra lines: device status answers, notes about skipped devices, advisory explanations.
    details: list[str] = Field(default_factory=list)
    # A goal-oriented recommendation (present goals are runnable plans; future ones advisory).
    recommendation: bool = False
    # The temporal intent; ``future`` is never executed now.
    temporal: Temporal | None = None
    # Fixed guardrail codes applied to this request (for example TEMPORAL_ADVISORY).
    guardrails: list[str] = Field(default_factory=list)
    # Structured context for the next turn, and its signature binding it to this household and
    # session. The client sends both back unchanged; anything else is discarded.
    context: ConversationContext = EMPTY_CONTEXT
    context_token: str | None = None


UNKNOWN_DEVICE_MESSAGE = "Không tìm thấy thiết bị này trong nhà của bạn."
DUPLICATE_STEP_MESSAGE = "Bước này lặp lại một thao tác đã có trong kế hoạch."


UNKNOWN_DEVICE_ID = "unknown-device"  # a placeholder: the model's id is never shown


_RELATIVE_NOT_SUPPORTED = "thiết bị không có khả năng này nên không tính được thay đổi tương đối"


def _placeholder(step: ProposedStep) -> CommandValue:
    """A value to carry a refused step. It is never sent: a denied step is not runnable."""
    return step.value if step.value is not None else 0.0


def _resolve_relative(
    step: ProposedStep, device: Device, view: DeviceView
) -> tuple[ProposedStep, dict[str, object], tuple[str, str] | None]:
    """Turn a relative step into a checked absolute value, from the authoritative reading.

    Returns the step (with its computed value), the provenance to store, and a refusal (code,
    message) when the change cannot be calculated. A refused step carries a placeholder value.
    """
    if step.relative is None:
        return step, {}, None
    placeholder = step.model_copy(update={"value": 0.0})
    capability = next((c for c in device.capabilities if c.kind == step.capability), None)
    if capability is None:
        return placeholder, {}, ("RELATIVE_NOT_SUPPORTED", _RELATIVE_NOT_SUPPORTED)
    reading = next((c for c in view.capabilities if c.kind == step.capability), None)
    result = apply_relative(
        capability,
        base_value=reading.value if reading is not None else None,
        base_status=reading.status if reading is not None else DisplayStatus.UNKNOWN,
        operation=step.relative.operation,
        delta=step.relative.delta,
        unit=step.relative.unit,
    )
    if not result.ok or result.refusal is not None:
        code = f"RELATIVE_{result.refusal.value}" if result.refusal else "RELATIVE_INVALID"
        return placeholder, {}, (code, result.detail or code)
    resolved = step.model_copy(update={"value": result.value})
    provenance: dict[str, object] = {
        "relative_base": result.base,
        "relative_operation": step.relative.operation,
        "relative_delta": step.relative.delta,
        "relative_unit": step.relative.unit,
    }
    return resolved, provenance, None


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
    if proposal.status is ProposalStatus.ANSWER:
        # A reply changes nothing: any steps the model listed are dropped, not executed.
        return PlanStatus.ANSWERED, [], []
    if proposal.status is ProposalStatus.CLARIFY:
        # A clarification without a question gets a safe fallback from the planner (it knows the
        # context); this function only reports what the proposal contains.
        return PlanStatus.CLARIFY, [], list(proposal.questions)
    if proposal.status is ProposalStatus.CANCEL:
        return PlanStatus.CANCELLED, [], []
    if proposal.status is ProposalStatus.UNSUPPORTED:
        return PlanStatus.UNSUPPORTED, [], []
    if not proposal.steps:
        # Proposal rejects a plan without steps, so only an advisory reply without steps reaches
        # here. It has nothing to run and is shown as advice.
        return PlanStatus.ADVISORY, [], []

    # The policy sees the request as coming from the agent: agent proposals never bypass the
    # confirmation rules that apply to people pressing buttons.
    agent_actor = actor.model_copy(update={"origin": Origin.AGENT})
    by_id = {device.id: device for device in devices}
    seen: set[tuple[str, CapabilityKind]] = set()
    checked: list[CheckedStep] = []
    for proposed in proposal.steps:
        device = by_id.get(proposed.device_id)
        if device is None:
            # The id may come from another home or from nowhere: it is never echoed back.
            hidden = proposed.model_copy(
                update={"device_id": UNKNOWN_DEVICE_ID, "value": _placeholder(proposed)}
            )
            checked.append(_deny(hidden, None, "UNKNOWN_DEVICE", UNKNOWN_DEVICE_MESSAGE))
            continue
        step, relative, refusal = _resolve_relative(proposed, device, views[device.id])
        if refusal is not None:
            checked.append(_deny(step, device.name, refusal[0], refusal[1]))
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
        satisfied = decision.outcome is not Outcome.DENY and requested_state_holds(
            views[device.id], step.capability, step.value
        )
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
                already_satisfied=satisfied,
                policy_confirmation=decision.outcome is Outcome.REQUIRE_CONFIRMATION,
                **relative,
            )
        )

    if proposal.status is ProposalStatus.ADVISORY:
        # Shown for review only: an advisory plan is never runnable, whatever its steps say.
        return PlanStatus.ADVISORY, checked, []
    return _plan_status(checked), checked, []


# Policy engine codes (control/policy.py), grouped by the kind of refusal they represent.
AUTHORIZATION_DENIAL_CODES = frozenset({"FORBIDDEN_ROLE", "WRONG_HOME"})
POLICY_DENIAL_CODES = frozenset({"READ_ONLY"})


def _denial_status(checked: list[CheckedStep]) -> PlanStatus:
    """The most specific status for the denied steps (C-6B-11).

    Authorization wins over policy, and policy over validation: a plan denied for the person's role
    is reported as that, not as a generic rejection, even when another step is also invalid.
    """
    codes = {step.reason_code for step in checked if step.outcome == Outcome.DENY.value}
    if codes & AUTHORIZATION_DENIAL_CODES:
        return PlanStatus.AUTHORIZATION_DENIED
    if codes & POLICY_DENIAL_CODES:
        return PlanStatus.POLICY_DENIED
    return PlanStatus.REJECTED


def _plan_status(checked: list[CheckedStep]) -> PlanStatus:
    """A denied step rejects the plan. Steps already in the requested state are not runnable:
    when nothing else is left, the request is answered instead of planned."""
    if Outcome.DENY.value in {step.outcome for step in checked}:
        return _denial_status(checked)
    runnable = [step for step in checked if not step.already_satisfied]
    if not runnable:
        return PlanStatus.ANSWERED
    if Outcome.REQUIRE_CONFIRMATION.value in {step.outcome for step in runnable}:
        return PlanStatus.NEEDS_CONFIRMATION
    return PlanStatus.READY
