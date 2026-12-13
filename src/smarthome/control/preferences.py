"""Explicit personal preferences (ADR 0017, Phase 6D): the closed vocabulary and the rules.

A preference is one value a person chose for themselves in one home, for example the comfort
temperature they like on an air conditioner. This module holds no storage: it defines what may be
stored, how a value is checked, when a stored preference expires, and what a plan records when it
used one. Stores live in ``smarthome.persistence.preference_store``.

A preference never grants permission, never confirms a plan, and never states the current state of
a device. It only fills a parameter a request left open.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import DeviceType

COMFORT_KEY = "climate.comfort_temperature_c"

# Version of the consent text the person confirms before a value is saved (ADR 0017, section 8).
CONSENT_TEXT_VERSION = "pref-consent-v1"

# A value is stored and shown with this many decimals at most; the step rule keeps it on a grid.
MAX_PREFERENCE_CHARS = 64


class PreferenceError(ValueError):
    """A preference request that the vocabulary or the value rules refuse."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PreferenceStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    EXPIRED = "expired"  # never stored: computed from expires_at at read time
    DELETED = "deleted"


@dataclass(frozen=True)
class PreferenceSpec:
    """One entry of the closed vocabulary: the only keys the store accepts."""

    key: str
    label: str  # shown to the person, in Vietnamese
    device_type: DeviceType
    capability: CapabilityKind
    minimum: float
    maximum: float
    step: float
    unit: str


VOCABULARY: dict[str, PreferenceSpec] = {
    COMFORT_KEY: PreferenceSpec(
        key=COMFORT_KEY,
        label="Nhiệt độ điều hòa ưa thích",
        device_type=DeviceType.AIR_CONDITIONER,
        capability=CapabilityKind.TARGET_TEMPERATURE,
        minimum=16.0,
        maximum=30.0,
        step=0.5,
        unit="°C",
    ),
}

# Keys that may never be personalised, even if they were ever added to the vocabulary: anything
# whose device policy requires its own confirmation (ADR 0015, 19) is excluded by name here.
FORBIDDEN_KEY_PARTS = ("lock", "door", "unlock")


def spec_for(key: str) -> PreferenceSpec:
    if any(part in key.lower() for part in FORBIDDEN_KEY_PARTS):
        raise PreferenceError("PREFERENCE_KEY_FORBIDDEN", "Không lưu sở thích cho khóa hoặc cửa.")
    spec = VOCABULARY.get(key)
    if spec is None:
        raise PreferenceError("PREFERENCE_KEY_UNKNOWN", "Sở thích này chưa được hỗ trợ.")
    return spec


def checked_value(key: str, value: object) -> float:
    """The value as a stored number, or a refusal. Booleans and text are never accepted."""
    spec = spec_for(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise PreferenceError("PREFERENCE_VALUE_INVALID", "Giá trị phải là một số.")
    number = float(value)
    if not math.isfinite(number):
        raise PreferenceError("PREFERENCE_VALUE_INVALID", "Giá trị phải là một số hữu hạn.")
    if number < spec.minimum or number > spec.maximum:
        raise PreferenceError(
            "PREFERENCE_VALUE_OUT_OF_RANGE",
            f"Giá trị phải từ {spec.minimum:g} đến {spec.maximum:g} {spec.unit}.",
        )
    steps = (number - spec.minimum) / spec.step
    if abs(steps - round(steps)) > 1e-9:
        raise PreferenceError(
            "PREFERENCE_VALUE_OFF_STEP", f"Giá trị phải theo bước {spec.step:g} {spec.unit}."
        )
    return number


def expires_at(renewed_at: datetime, retention_days: int) -> datetime:
    return renewed_at + timedelta(days=retention_days)


class Preference(BaseModel):
    """A stored preference as the person sees it. ``value`` is None only when deleted."""

    model_config = ConfigDict(frozen=True)

    id: str
    home_id: str
    subject_user_id: str
    key: str
    value: float | None
    version: int = Field(ge=1)
    status: PreferenceStatus
    created_at: datetime
    updated_at: datetime
    last_renewed_at: datetime
    expires_at: datetime
    deleted_at: datetime | None = None

    def effective_status(self, now: datetime) -> PreferenceStatus:
        """Expired rows read as expired without any write, so a background read never renews."""
        if self.status is PreferenceStatus.DELETED:
            return PreferenceStatus.DELETED
        if now >= self.expires_at:
            return PreferenceStatus.EXPIRED
        return self.status

    def usable(self, now: datetime) -> bool:
        """Only an active, unexpired preference may fill a parameter."""
        return self.effective_status(now) is PreferenceStatus.ACTIVE


class AppliedPreference(BaseModel):
    """What a plan records when it used a preference: enough to explain and to revalidate."""

    model_config = ConfigDict(frozen=True)

    preference_id: str
    key: str
    value: float
    version: int = Field(ge=1)
    set_at: datetime  # when this version was stored, for the explanation line


def explanation(applied: AppliedPreference) -> str:
    spec = VOCABULARY[applied.key]
    return (
        f"Theo sở thích bạn đã đặt: {spec.label.lower()} {applied.value:g} {spec.unit} "
        f"(đặt ngày {applied.set_at:%d/%m/%Y})."
    )


class PreferenceReader(Protocol):
    """What the plan service needs from the preference store: read one person's preference and
    renew it after a user-authorized approval. Writes stay in the preference API."""

    async def get(self, home_id: str, user_id: str, key: str) -> Preference | None: ...

    async def renew(
        self, home_id: str, user_id: str, keys: list[str], now: datetime, days: int
    ) -> None: ...


PREFERENCE_CHANGED = "PREFERENCE_CHANGED"


def is_stale(applied: AppliedPreference, current: Preference | None, now: datetime) -> bool:
    """True when a plan's recorded preference no longer holds exactly as it was used (ADR 0017,
    D8): removed, disabled, expired, or stored with another version or value."""
    if current is None or current.id != applied.preference_id:
        return True
    if not current.usable(now):
        return True
    return current.version != applied.version or current.value != applied.value
