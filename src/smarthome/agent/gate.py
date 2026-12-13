"""Intent-grounded validation and risk-based confirmation (Phase 6B, ADR 0015).

Replaces the wording gate for requests that carry an intent frame. Every decision here is
deterministic:

1. Each step must be on a device the resolver found (no plan expansion, no excluded device).
2. Each step must pass the existing checks (``check_proposal``): existence, capability, range, role
and policy.
3. A step may run without a further confirmation only when the person named the device by its
registered name, the
   request is a command, and the device is not security-sensitive. Everything else is offered, with
   the exact steps and
   the exclusions, and runs only after the person accepts that same plan
   (``eligibility._same_steps``).

No verb list and no phrase rule is used. Device names come from the household registry.
"""

import re
import unicodedata
from dataclasses import dataclass

from smarthome.agent import eligibility
from smarthome.agent.intent import Basis, IntentFrame, RequestKind
from smarthome.agent.plan import CheckedStep, PlanStatus
from smarthome.agent.recommend import Snapshot
from smarthome.agent.resolver import (
    ALREADY_SATISFIED,
    INSUFFICIENT_DATA,
    REASON_TEXT,
    UNSUPPORTED_CAPABILITY,
    Resolution,
)
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device, DeviceType

EXPLICIT_NAMED = "EXPLICIT_NAMED_DEVICE"
SENSITIVE_CAPABILITIES = frozenset({CapabilityKind.LOCK})
SENSITIVE_TYPES = frozenset({DeviceType.LOCK})


def normalize(text: str) -> str:
    """Lower case, no Vietnamese diacritics, single spaces. Used only to compare names."""
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "d"))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def named_device_ids(message: str, snap: Snapshot) -> frozenset[str]:
    """Devices the message names unambiguously.

    A device is named when its full registered name appears, when its type word and its room name
    both appear and exactly one device of that type sits in that room ("đèn phòng khách" in a house
    with one such light), or when its type word alone matches exactly one device in the home and
    the wording is not a group ("tắt TV" with one TV). ADR 0015, section 17.10. Type words come
    from the router's own vocabulary, so the gate and the router agree on what a type is.
    """
    from smarthome.agent.router import _ALL, _TYPE_WORDS  # noqa: PLC0415 - vocabulary only

    haystack = f" {normalize(message)} "
    raw = message.lower()
    group_wording = _ALL.search(raw) is not None or "trong nhà" in raw
    found = set()
    for device in snap.devices:
        name = normalize(device.name)
        if name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", haystack):
            found.add(device.id)
            continue
        type_word = any(
            kind is device.type and pattern.search(raw) for pattern, kind, _ in _TYPE_WORDS
        )
        if not type_word:
            continue
        room = snap.rooms.get(device.room_id, "").lower()
        if room and room in raw:
            # A type and a room name one device when exactly one of that type sits in the room.
            same_kind = [
                other
                for other in snap.devices
                if other.room_id == device.room_id and other.type is device.type
            ]
        elif not group_wording:
            # A type alone names one device when it is the only one of its type in the home
            # ("tắt TV" with one TV). A group wording ("hết", "trong nhà") is never a named device:
            # it is confirmed under SCO-07 whatever the count.
            same_kind = [other for other in snap.devices if other.type is device.type]
        else:
            continue
        if len(same_kind) == 1:
            found.add(device.id)
    return frozenset(found)


def is_explicit_single_command(
    message: str, snap: Snapshot, steps: list[CheckedStep], *, answers_clarification: bool = False
) -> bool:
    """True when the steps change exactly one device the person identified (ADR 0015, C-6B-17).

    The device is identified when the wording names it, or when the message answers a question the
    server asked (a missing room or device). Several steps on that one device (power and
    temperature) are still one device. A group resolved from a type or a room ("đóng hết rèm trong
    nhà") is not identified by the wording, so it is confirmed. The deterministic router and the
    model path both use this rule.
    """
    devices = {step.device_id for step in steps}
    if len(devices) != 1:
        return False
    return answers_clarification or devices <= named_device_ids(message, snap)


def is_sensitive(device: Device, capability: CapabilityKind) -> bool:
    return capability in SENSITIVE_CAPABILITIES or device.type in SENSITIVE_TYPES


def may_run_now(
    frame: IntentFrame, message: str, snap: Snapshot, steps: list[CheckedStep]
) -> str | None:
    """``EXPLICIT_NAMED_DEVICE`` when the steps may take the usual policy path.

    None means the steps must be offered for confirmation first.
    """
    if frame.request_kind is not RequestKind.COMMAND or frame.basis is not Basis.EXPLICIT:
        return None
    if len(steps) != 1:
        # Multi-device plans need confirmation even when every device is named (owner decision).
        return None
    named = named_device_ids(message, snap)
    devices = {device.id: device for device in snap.devices}
    for step in steps:
        if step.device_id not in named:
            return None
        device = devices.get(step.device_id)
        if device is not None and is_sensitive(device, step.capability):
            # A security-sensitive step is never run on the strength of the wording alone.
            return None
    return EXPLICIT_NAMED


@dataclass(frozen=True)
class FrameOutcome:
    status: PlanStatus | None  # None: keep the status computed by the caller
    steps: list[CheckedStep]
    questions: list[str]
    notes: list[str]
    summary: str | None = None


def _deny(step: CheckedStep, code: str) -> CheckedStep:
    return step.model_copy(
        update={"outcome": "deny", "reason_code": code, "reason_message": REASON_TEXT[code]}
    )


def _exclusion_notes(snap: Snapshot, resolution: Resolution) -> list[str]:
    names = {device.id: device.name for device in snap.devices}
    return [
        f"Không gồm {names.get(left.device_id, 'thiết bị')}: {REASON_TEXT[left.reason]}."
        for left in resolution.left_out
    ]


def apply_frame(
    frame: IntentFrame,
    resolution: Resolution,
    snap: Snapshot,
    steps: list[CheckedStep],
) -> FrameOutcome:
    """Enforce the resolved scope on the checked steps and set the status the frame implies."""
    notes = _exclusion_notes(snap, resolution)
    if frame.conditional and steps:
        # A future or conditional request is advice. Nothing runs now.
        return FrameOutcome(PlanStatus.ADVISORY, [], [], notes)
    if frame.request_kind is RequestKind.UNSUPPORTED:
        return FrameOutcome(PlanStatus.UNSUPPORTED, [], [], notes)
    if frame.request_kind is RequestKind.UNCLEAR:
        question = frame.clarification or "Bạn muốn điều khiển thiết bị hoặc phòng nào?"
        return FrameOutcome(PlanStatus.CLARIFY, [], [question], notes)
    if frame.request_kind is not RequestKind.COMMAND:
        return FrameOutcome(PlanStatus.ANSWERED, [], [], notes)
    if resolution.reason == UNSUPPORTED_CAPABILITY:
        return FrameOutcome(PlanStatus.UNSUPPORTED, [], [], notes)
    if resolution.reason == ALREADY_SATISFIED:
        return FrameOutcome(
            PlanStatus.ANSWERED,
            [],
            [],
            notes,
            summary="Các thiết bị bạn nêu đã ở trạng thái đó rồi, tôi không cần thay đổi gì.",
        )
    if resolution.reason == INSUFFICIENT_DATA:
        return FrameOutcome(
            PlanStatus.CLARIFY,
            [],
            [
                "Tôi chưa xác nhận được trạng thái hiện tại của các thiết bị này nên chưa đề xuất "
                "an toàn được. Bạn thử lại khi thiết bị đã báo trạng thái nhé?"
            ],
            notes,
        )
    if resolution.reason is not None:
        question = frame.clarification or (
            "Tôi không tìm thấy thiết bị nào khớp phạm vi bạn nêu. Bạn nêu rõ phòng hoặc thiết bị"
            " giúp tôi?"
        )
        return FrameOutcome(PlanStatus.CLARIFY, [], [question], notes)

    allowed = resolution.candidate_set
    left = {item.device_id: item.reason for item in resolution.left_out}
    checked: list[CheckedStep] = []
    for step in steps:
        if step.device_id in allowed:
            checked.append(step)
        elif left.get(step.device_id) is not None:
            checked.append(_deny(step, left[step.device_id]))
        else:
            checked.append(_deny(step, "outside_resolved_scope"))
    for part in resolution.clauses:
        # Coverage (ADR 0015, 13.2): every clause that has devices needs an allowed step of its own.
        # A missing step is a silent drop, so the request is not run; the person is asked instead.
        # A step the person can accept covers the clause: an allowed step, or a sensitive one that
        # waits for the owner's own confirmation (ADR 0015, 13.1). Satisfied devices need no step.
        covered = any(
            step.outcome in eligibility.OFFERABLE_OUTCOMES and step.device_id in part.candidate_set
            for step in checked
        ) or set(part.candidates) <= set(part.satisfied)
        if part.candidates and not covered:
            question = (
                "Tôi chưa đề xuất đủ thao tác cho mọi phần bạn nêu. Bạn nhắc lại phần còn thiếu"
                " giúp tôi nhé?"
            )
            return FrameOutcome(PlanStatus.CLARIFY, [], [question], notes)
    return FrameOutcome(None, checked, [], notes)


_EXCLUSION_WORDS = ("không", "trừ", "đừng", "chớ")
_EXCLUSION_WORD = re.compile(
    r"(?<!\w)(?:" + "|".join(unicodedata.normalize("NFC", w) for w in _EXCLUSION_WORDS) + r")(?!\w)"
)


def declares_exclusion(frame: IntentFrame) -> bool:
    """True when the frame declares a device or room exclusion, request-wide or per clause."""
    return bool(frame.scope.exclude_device_ids or frame.scope.exclude_room_ids) or any(
        clause.scope.exclude_device_ids or clause.scope.exclude_room_ids for clause in frame.clauses
    )


def exclusion_unverified(message: str, frame: IntentFrame) -> bool:
    """True when the wording contains an exclusion word but the frame declares no exclusion.

    The wording alone never decides an exclusion (ADR 0015, 13.3). It is a trigger: the request then
    fails closed and asks which devices are meant to be left out. The declared exclusions are the
    only thing enforced.
    """
    text = unicodedata.normalize("NFC", message).lower()
    if not _EXCLUSION_WORD.search(text):
        return False
    return not declares_exclusion(frame)
