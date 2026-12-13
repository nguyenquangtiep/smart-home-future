"""Deterministic relative parameter changes (ADR 0016, 15).

A relative request such as "tăng thêm 20%" is interpreted by the model as a structured operation:
an operation (increase or decrease), a delta and a unit. The arithmetic is done here, never by the
model. The base value must be the authoritative reading of the device, and only a trustworthy
reading (confirmed or simulated, fresh) may serve as the base. A stale, unknown, offline or pending
reading refuses the change instead of guessing.

The result is a candidate value. It becomes a plan step only through the normal planning and
governance path. If the base value changes after a plan was offered, the plan must be renewed:
``base_changed`` tells the caller so, and nothing is recalculated silently.
"""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Literal

from smarthome.domain.capabilities import Capability, ValueType
from smarthome.domain.state import DisplayStatus

Operation = Literal["increase", "decrease"]

# Readings a relative change may start from. Anything else is not evidence of the current value.
TRUSTED_BASE: frozenset[DisplayStatus] = frozenset(
    {DisplayStatus.CONFIRMED, DisplayStatus.SIMULATED}
)
_TOLERANCE = 1e-9


class RelativeRefusal(StrEnum):
    NOT_WRITABLE = "NOT_WRITABLE"
    NOT_NUMERIC = "NOT_NUMERIC"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    STEP_INVALID = "STEP_INVALID"
    BASE_UNTRUSTED = "BASE_UNTRUSTED"
    OUT_OF_RANGE = "OUT_OF_RANGE"


@dataclass(frozen=True)
class RelativeResult:
    base: float | None
    value: float | None
    refusal: RelativeRefusal | None = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.refusal is None and self.value is not None


def apply_relative(
    capability: Capability,
    *,
    base_value: object,
    base_status: DisplayStatus,
    operation: Operation,
    delta: float,
    unit: str | None,
) -> RelativeResult:
    """The candidate value after a relative change, or the reason it cannot be calculated."""

    def refuse(reason: RelativeRefusal, detail: str) -> RelativeResult:
        base = float(base_value) if _is_number(base_value) else None
        return RelativeResult(base=base, value=None, refusal=reason, detail=detail)

    if not capability.writable:
        return refuse(RelativeRefusal.NOT_WRITABLE, "khả năng này chỉ đọc")
    if capability.value_type is not ValueType.NUMBER:
        return refuse(RelativeRefusal.NOT_NUMERIC, "khả năng này không phải số")
    if unit is not None and unit != capability.unit:
        return refuse(RelativeRefusal.UNIT_MISMATCH, f"đơn vị phải là {capability.unit}")
    if base_status not in TRUSTED_BASE or not _is_number(base_value):
        return refuse(RelativeRefusal.BASE_UNTRUSTED, "không có giá trị hiện tại đáng tin cậy")
    if not isfinite(delta) or delta <= 0:
        return refuse(RelativeRefusal.STEP_INVALID, "độ thay đổi phải là số dương")
    step = capability.step or 1.0
    steps = delta / step
    if abs(steps - round(steps)) > _TOLERANCE:
        return refuse(RelativeRefusal.STEP_INVALID, f"độ thay đổi phải là bội số của {step:g}")

    base = float(base_value)  # type: ignore[arg-type]
    raw = base + delta if operation == "increase" else base - delta
    error = capability.validate_value(raw)
    if error is not None:
        return refuse(RelativeRefusal.OUT_OF_RANGE, error)
    return RelativeResult(base=base, value=raw)


def base_changed(recorded_base: float | None, current_value: object) -> bool:
    """True when the authoritative value no longer matches the value a plan was built on.

    The caller must then renew the plan and its confirmation. It must not recalculate and run."""
    if not _is_number(current_value) or recorded_base is None:
        return True
    return abs(float(current_value) - recorded_base) > _TOLERANCE  # type: ignore[arg-type]


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and isfinite(value)
