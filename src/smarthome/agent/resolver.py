"""Resolve a structured intent to concrete devices (Phase 6B, ADR 0015).

Pure and deterministic: no model call, no request text. Input is the intent frame and the actor's
own household
snapshot (``agent/recommend.py``). Output is the candidate devices and, for each device left out, a
fixed reason code.

Trust rule: a state condition is evaluated only on a fresh reading (``Snapshot.reading``). A stale,
unknown, offline or
pending value is never read as "on" or "off"; the device is left out with ``state_not_confirmed``.
"""

from dataclasses import dataclass, field

from smarthome.agent.intent import (
    Clause,
    IntentFrame,
    RequestKind,
    StateCondition,
    clause_wanted_value,
)
from smarthome.agent.recommend import Snapshot
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device
from smarthome.domain.satisfaction import requested_state_holds

OUT_OF_SCOPE = "outside_resolved_scope"
EXCLUDED = "excluded_by_request"
STATE_NOT_CONFIRMED = "state_not_confirmed"
STATE_MISMATCH = "state_mismatch"
NO_MATCH = "no_match"
# Every device in scope already has the stated state: nothing to change.
ALREADY_SATISFIED = "already_satisfied"
# Every device in scope lacks a confirmed reading: the server cannot decide safely.
INSUFFICIENT_DATA = "insufficient_data"
UNSUPPORTED_CAPABILITY = "unsupported_capability"
UNKNOWN_REFERENCE = "unknown_reference"

# The on/off state is the only predicate this phase evaluates. Other states are left out, never
# guessed.
_PREDICATE_CAPABILITY = CapabilityKind.ON_OFF

REASON_TEXT: dict[str, str] = {
    EXCLUDED: "bị loại theo yêu cầu của bạn",
    STATE_NOT_CONFIRMED: "chưa có trạng thái xác nhận nên không chắc đang bật hay tắt",
    STATE_MISMATCH: "không ở trạng thái bạn nêu",
    NO_MATCH: "không khớp phạm vi bạn nêu",
    UNSUPPORTED_CAPABILITY: "nhà này không có thiết bị nào điều khiển được việc này",
    ALREADY_SATISFIED: "đã ở trạng thái bạn muốn",
    OUT_OF_SCOPE: "nằm ngoài danh sách đã xác định",
}


@dataclass(frozen=True)
class Left:
    device_id: str
    reason: str


@dataclass(frozen=True)
class Resolution:
    candidates: tuple[str, ...]
    left_out: tuple[Left, ...]
    reason: str | None  # set when nothing can be proposed, or when a clause could not be resolved
    # One resolution per clause of a multi-clause request (ADR 0015, 13.2). Empty otherwise.
    clauses: tuple["Resolution", ...] = field(default=())
    # Candidates already in the clause's wanted state: they need no step (ADR 0015, 14.6).
    satisfied: tuple[str, ...] = field(default=())

    @property
    def candidate_set(self) -> frozenset[str]:
        return frozenset(self.candidates)


def unknown_references(frame: IntentFrame, snap: Snapshot) -> list[str]:
    """Ids in the frame that the household does not have. Any such id makes the frame invalid."""
    rooms = set(snap.rooms)
    floors = set(snap.room_floors.values())
    devices = {device.id for device in snap.devices}
    problems: list[str] = []
    scope = frame.scope
    problems += [f"room:{x}" for x in scope.room_ids + scope.exclude_room_ids if x not in rooms]
    problems += [f"floor:{x}" for x in scope.floor_ids if x not in floors]
    problems += [f"device:{x}" for x in scope.exclude_device_ids if x not in devices]
    for clause in frame.clauses:
        problems += unknown_references(
            IntentFrame(request_kind=frame.request_kind, scope=clause.scope), snap
        )
    return problems


def _has_writable(devices: tuple[Device, ...], kind: CapabilityKind) -> bool:
    return any((cap := device.capability(kind)) is not None and cap.writable for device in devices)


def _state_ok(snap: Snapshot, device: Device, state: StateCondition) -> str | None:
    """None when the state holds on a fresh reading; otherwise why the device is left out."""
    if state is StateCondition.ANY:
        return None
    value, fresh = snap.reading(device, _PREDICATE_CAPABILITY)
    if not fresh or not isinstance(value, bool):
        return STATE_NOT_CONFIRMED
    wanted = state is StateCondition.ON
    return None if value is wanted else STATE_MISMATCH


def _empty_reason(left_out: list[Left]) -> str:
    """Why nothing is left to propose. Each case gets its own answer, never a generic refusal."""
    if not left_out:
        return NO_MATCH
    reasons = {item.reason for item in left_out}
    # An unconfirmed device might be the one that needs the change, so it blocks a safe answer.
    if STATE_NOT_CONFIRMED in reasons:
        return INSUFFICIENT_DATA
    # An excluded device is set aside on purpose. The rest already in the requested
    # state is then an answer, not a missing device.
    if reasons - {EXCLUDED} == {STATE_MISMATCH}:
        return ALREADY_SATISFIED
    return NO_MATCH


def resolve(frame: IntentFrame, snap: Snapshot) -> Resolution:
    scope = frame.scope
    capability = scope.capability
    if frame.request_kind is not RequestKind.COMMAND:
        return Resolution(candidates=(), left_out=(), reason=None)
    if capability is not None and not _has_writable(snap.devices, capability):
        return Resolution(candidates=(), left_out=(), reason=UNSUPPORTED_CAPABILITY)

    candidates: list[str] = []
    left_out: list[Left] = []
    for device in snap.devices:
        if scope.room_ids and device.room_id not in scope.room_ids:
            continue
        if scope.floor_ids and not snap.on_floor(device, scope.floor_ids):
            continue
        if scope.device_types and device.type not in scope.device_types:
            continue
        if capability is not None:
            cap = device.capability(capability)
            if cap is None or not cap.writable:
                continue
        if device.id in scope.exclude_device_ids or device.room_id in scope.exclude_room_ids:
            left_out.append(Left(device.id, EXCLUDED))
            continue
        if (
            scope.state is not StateCondition.ANY
            and device.capability(_PREDICATE_CAPABILITY) is None
        ):
            # A sensor, curtain or lock has no on/off state to filter on. It is not a candidate for
            # "on" or "off", but it is not unconfirmed either, so it does not block the request.
            continue
        reason = _state_ok(snap, device, scope.state)
        if reason is not None:
            left_out.append(Left(device.id, reason))
            continue
        candidates.append(device.id)

    if not candidates:
        return Resolution(candidates=(), left_out=tuple(left_out), reason=_empty_reason(left_out))
    return Resolution(candidates=tuple(candidates), left_out=tuple(left_out), reason=None)


def _clause_frame(frame: IntentFrame, clause: Clause) -> IntentFrame:
    """The single-scope frame for one clause. Request-wide exclusions join the clause's own."""
    scope = clause.scope.model_copy(
        update={
            "exclude_device_ids": sorted(
                {*clause.scope.exclude_device_ids, *frame.scope.exclude_device_ids}
            ),
            "exclude_room_ids": sorted(
                {*clause.scope.exclude_room_ids, *frame.scope.exclude_room_ids}
            ),
        }
    )
    return IntentFrame(request_kind=frame.request_kind, scope=scope, basis=frame.basis)


def resolve_all(frame: IntentFrame, snap: Snapshot) -> Resolution:
    """Resolve a request, clause by clause when it has clauses (ADR 0015, 13.2).

    A clause that cannot be grounded (no match, unconfirmed state, unsupported capability) sets the
    reason for the whole request. The other clauses' devices are still listed, but the caller must
    not run them as if the request were fully understood.
    """
    if not frame.clauses:
        return resolve(frame, snap)
    parts = tuple(_resolve_clause(frame, clause, snap) for clause in frame.clauses)
    candidates = tuple(dict.fromkeys(d for part in parts for d in part.candidates))
    left_out = tuple(dict.fromkeys(item for part in parts for item in part.left_out))
    failed = [part.reason for part in parts if part.reason not in (None, ALREADY_SATISFIED)]
    if failed:
        reason: str | None = failed[0]
    elif candidates:
        reason = None
    elif all(part.reason == ALREADY_SATISFIED for part in parts):
        reason = ALREADY_SATISFIED
    else:
        reason = NO_MATCH
    return Resolution(candidates=candidates, left_out=left_out, reason=reason, clauses=parts)


def _resolve_clause(frame: IntentFrame, clause: Clause, snap: Snapshot) -> Resolution:
    part = resolve(_clause_frame(frame, clause), snap)
    wanted = clause_wanted_value(clause.value)
    capability = clause.scope.capability
    if wanted is None or capability is None or not part.candidates:
        return part
    satisfied = tuple(
        device_id
        for device_id in part.candidates
        if requested_state_holds(snap.views[device_id], capability, wanted)
    )
    return Resolution(
        candidates=part.candidates,
        left_out=part.left_out,
        reason=part.reason,
        clauses=part.clauses,
        satisfied=satisfied,
    )
