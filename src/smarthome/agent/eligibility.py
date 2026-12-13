"""Independent action eligibility for model-generated runnable plans (V6, final gate).

A live model may declare ``intent: act`` or ``agree`` for a message that only asks a question or
expresses a need. The declared intent is therefore never enough. A model plan may become runnable
(READY or NEEDS_CONFIRMATION) only when one of two things holds, decided here without any model
call and without trusting free text:

1. The message is an explicit request to change named devices now, and the plan changes only
   devices that request names (``requested_devices``).
2. The message is a short acceptance and the signed context holds an offer from the previous
   reply, and the plan's steps are exactly that offer.

Anything else is blocked: the plan's steps are dropped and the person is asked a safe question.
This gate grants nothing by itself. The exact-plan approval, the policy and the sensitive-action
confirmation still apply to every plan that passes it.
"""

import re
from collections.abc import Iterable

from smarthome.agent.context import ConversationContext, OfferStep
from smarthome.agent.plan import CheckedStep
from smarthome.agent.recommend import Snapshot
from smarthome.agent.router import requested_devices

EXPLICIT_REQUEST = "EXPLICIT_REQUEST"
ACCEPTED_OFFER = "ACCEPTED_OFFER"
BLOCKED = "ELIGIBILITY_BLOCKED"

# Affirmative replies that accept an offer. Short, normalised, and never a question.
_ACCEPTANCE = frozenset(
    {
        "ừ",
        "ok",
        "oke",
        "okay",
        "được",
        "được rồi",
        "đồng ý",
        "vâng",
        "có",
        "đúng",
        "đúng rồi",
        "làm đi",
        "ừ làm đi",
        "ok làm đi",
        "oke làm đi",
        "vâng làm đi",
        "đồng ý làm đi",
        "ừ đi",
        "ừ được",
        "có làm đi",
    }
)
_PUNCTUATION = re.compile(r"[^\w\s]")
# Outcomes a person can accept: an allowed step, or one that needs the owner's own confirmation.
OFFERABLE_OUTCOMES = frozenset({"allow", "require_confirmation"})


def is_acceptance(text: str) -> bool:
    # A question is never an acceptance, even when its words match: "Được?" asks, it does not agree.
    if "?" in text or "？" in text:
        return False
    words = " ".join(_PUNCTUATION.sub(" ", text.lower()).split())
    return words in _ACCEPTANCE


def _value_key(value: object) -> object:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    return float(value)  # type: ignore[arg-type]  # numbers compare by value, not by type


def _steps_key(pairs: Iterable[tuple[str, str, object]]) -> list[tuple[str, str, str]]:
    return sorted(
        (device, capability, repr(_value_key(value))) for device, capability, value in pairs
    )


def _same_steps(steps: list[CheckedStep], offer: list[OfferStep]) -> bool:
    plan = _steps_key((s.device_id, s.capability.value, s.value) for s in steps)
    accepted = _steps_key((o.device_id, o.capability.value, o.value) for o in offer)
    return plan == accepted


def accepted_offer(message: str, context: ConversationContext, steps: list[CheckedStep]) -> bool:
    """True when the message accepts the offer the server holds, for exactly these steps."""
    return (
        bool(steps)
        and is_acceptance(message)
        and bool(context.offer)
        and _same_steps(steps, context.offer)
    )


def decide(
    message: str, snap: Snapshot, context: ConversationContext, steps: list[CheckedStep]
) -> str | None:
    """The reason a model plan may run, or None when it must be blocked."""
    if not steps:
        return None
    named = requested_devices(message, snap)
    if named is not None:
        # Only the devices the wording names; any other device is an action nobody asked for.
        return EXPLICIT_REQUEST if {s.device_id for s in steps} <= named and named else None
    if is_acceptance(message) and context.offer and _same_steps(steps, context.offer):
        return ACCEPTED_OFFER
    return None


def offer_from(steps: list[CheckedStep]) -> list[OfferStep]:
    """The steps a reply offers for acceptance: the offerable ones, checked by the policy."""
    return [
        OfferStep(device_id=step.device_id, capability=step.capability, value=step.value)
        for step in steps
        if step.outcome in OFFERABLE_OUTCOMES and not step.already_satisfied
    ]


def _phrase(step: CheckedStep) -> str:
    name = step.device_name or "thiết bị"
    capability = step.capability.value
    if capability == "on_off":
        return f"{'bật' if step.value else 'tắt'} {name}"
    if isinstance(step.value, (int, float)) and not isinstance(step.value, bool):
        if capability == "brightness":
            return f"{name} sang độ sáng {step.value:g}%"
        if capability == "target_temperature":
            return f"{name} ở {step.value:g} độ"
    return f"{name}: {capability} {step.value}"


def describe(steps: list[CheckedStep]) -> str:
    """A plain, server-written description of an offer, built from checked steps only."""
    return ", ".join(
        _phrase(step)
        for step in steps
        if step.outcome in OFFERABLE_OUTCOMES and not step.already_satisfied
    )
