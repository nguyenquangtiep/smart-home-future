"""Home Assistant entity → Smart Home Future capability mapping (S2-07, LLD P0-09 §6, R3).

Pure and deterministic: ``map_entity`` turns one raw HA entity revision into an
``EntityMapping`` for one *configured* device. Nothing here touches the network, the state
store or the database; ``sink.HaMappingSink`` decides what to report to ControlService.

Effective capabilities = configured capabilities (database, the single source of truth)
∩ capabilities the HA entity actually supports (runtime attributes/features)
∩ capabilities this mapper implements. A missing feature or a bad attribute disables only the
affected capability (``Issue``); nothing is inferred from ``DeviceType`` or the domain name
alone, no capability is created and no configuration is changed.

Safe subset per domain (anything else is ``UNSUPPORTED_MAPPING``):

==============  ==========================================================================
light           on_off (state on/off); brightness 0-255 → % (``round(b·100/255)``) only for
                dimmable ``supported_color_modes``; no brightness invented while off
switch          on_off; safety comes from the configured capability, never from the domain
cover           position from a valid ``current_position`` 0-100 only; writable only with
                SET_POSITION; open/closed/opening/closing never become a position
climate         hvac_mode (state, must be in ``hvac_modes`` and configured options);
                target_temperature (``temperature``, needs TARGET_TEMPERATURE) and measured
                temperature (``current_temperature``) kept apart; °F → °C with the HA unit
                system from ``get_config``; hvac_action is never a mode; no on_off
media_player    on_off: off → false; on/idle/playing/paused/buffering → true; standby and
                anything else are ambiguous; writable only with TURN_ON and TURN_OFF
sensor          temperature (°C/°F → °C), humidity (%), power (W/kW → W); device_class and
                unit both required; kWh is never power; strict finite numbers
binary_sensor   occupancy for device_class occupancy/motion/presence only
lock            locked/unlocked; transitional and jammed states are not values; writable
                descriptors only without ``code_format`` (no PIN); no latch ``open``
==============  ==========================================================================

Data quality: booleans and numbers stay distinct, numbers must be finite, conversions are
explicit, values outside the configured range are reported invalid (never clamped), and a
missing value is never replaced by a desired command value.

``ServiceDescriptor`` describes how S2-08 *would* call a service for a writable capability; it
authorizes nothing (``HomeAssistantGateway.commands_enabled`` stays False in S2-07).
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from smarthome.domain.capabilities import (
    Capability,
    CapabilityKind,
    CommandValue,
    ValueType,
)
from smarthome.domain.models import Device
from smarthome.domain.state import Connectivity
from smarthome.gateway.ha.protocol import HaEntityState

K = CapabilityKind

UNAVAILABLE = "unavailable"
UNKNOWN = "unknown"

# Feature bits of the HA entity models (constants of the documented enums, not HA Core).
COVER_SET_POSITION = 4
CLIMATE_TARGET_TEMPERATURE = 1
MEDIA_TURN_ON = 128
MEDIA_TURN_OFF = 256

DIMMABLE_COLOR_MODES = frozenset(
    {"brightness", "color_temp", "hs", "xy", "rgb", "rgbw", "rgbww", "white"}
)
MEDIA_ON_STATES = frozenset({"on", "idle", "playing", "paused", "buffering"})
OCCUPANCY_CLASSES = frozenset({"occupancy", "motion", "presence"})
LOCK_TRANSITIONAL = frozenset({"locking", "unlocking", "opening", "open"})

DOMAIN_KINDS: Mapping[str, frozenset[CapabilityKind]] = {
    "light": frozenset({K.ON_OFF, K.BRIGHTNESS}),
    "switch": frozenset({K.ON_OFF}),
    "cover": frozenset({K.POSITION}),
    "climate": frozenset({K.HVAC_MODE, K.TARGET_TEMPERATURE, K.TEMPERATURE}),
    "media_player": frozenset({K.ON_OFF}),
    "sensor": frozenset({K.TEMPERATURE, K.HUMIDITY, K.POWER}),
    "binary_sensor": frozenset({K.OCCUPANCY}),
    "lock": frozenset({K.LOCK}),
}

ALLOWED_SERVICES: frozenset[tuple[str, str]] = frozenset(
    {
        ("light", "turn_on"),
        ("light", "turn_off"),
        ("switch", "turn_on"),
        ("switch", "turn_off"),
        ("cover", "set_cover_position"),
        ("climate", "set_hvac_mode"),
        ("climate", "set_temperature"),
        ("media_player", "turn_on"),
        ("media_player", "turn_off"),
        ("lock", "lock"),
        ("lock", "unlock"),
    }
)

_NUMERIC = re.compile(r"^-?(?:\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?$")
_SENSOR_CLASS: Mapping[CapabilityKind, str] = {
    K.TEMPERATURE: "temperature",
    K.HUMIDITY: "humidity",
    K.POWER: "power",
}
_SENSOR_UNITS: Mapping[CapabilityKind, frozenset[str]] = {
    K.TEMPERATURE: frozenset({"°C", "°F"}),
    K.HUMIDITY: frozenset({"%"}),
    K.POWER: frozenset({"W", "kW"}),
}


class QualityReason(StrEnum):
    """Generic public codes (realtime contract); the detail stays internal."""

    UNTRUSTED_REPORT = "UNTRUSTED_REPORT"
    ASSUMED_REPORT = "ASSUMED_REPORT"
    INVALID_REPORT = "INVALID_REPORT"
    UNSUPPORTED_MAPPING = "UNSUPPORTED_MAPPING"


@dataclass(frozen=True)
class Issue:
    reason: QualityReason
    detail: str  # fixed internal code, e.g. "BRIGHTNESS_OUT_OF_RANGE"; never raw HA text


class MappingError(ValueError):
    """A command value cannot be turned into an allowlisted service call (fixed code)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# ---- unit conversion ------------------------------------------------------------------------


def fahrenheit_to_celsius(value: float) -> float:
    return (value - 32.0) * 5.0 / 9.0


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9.0 / 5.0 + 32.0


def to_celsius(value: float, unit: str) -> float:
    if unit == "°C":
        return float(value)
    if unit == "°F":
        return fahrenheit_to_celsius(value)
    raise MappingError("UNSUPPORTED_UNIT")


def from_celsius(value: float, unit: str) -> float:
    if unit == "°C":
        return float(value)
    if unit == "°F":
        return celsius_to_fahrenheit(value)
    raise MappingError("UNSUPPORTED_UNIT")


def kilowatts_to_watts(value: float) -> float:
    return value * 1000.0


def brightness_to_percent(value: int) -> int:
    """HA brightness 0..255 → percent; never an exact .5 for integer input, so no tie rule."""
    return round(value * 100 / 255)


# ---- service descriptors (prepared for S2-08, never executed here) -------------------------


@dataclass(frozen=True)
class ServiceCall:
    domain: str
    service: str
    entity_id: str
    data: Mapping[str, Any]


@dataclass(frozen=True)
class ServiceDescriptor:
    """How one writable capability maps to an allowlisted HA service. One target entity from
    configuration; no toggle, ``all``, area, group, script or arbitrary data."""

    kind: CapabilityKind
    domain: str
    entity_id: str
    temperature_unit: str | None = None
    minimum_c: float | None = None  # HA setpoint range converted to °C
    maximum_c: float | None = None
    allowed_modes: frozenset[str] = frozenset()

    def call(self, capability: Capability, value: object) -> ServiceCall:
        if capability.kind is not self.kind:
            raise MappingError("WRONG_CAPABILITY")
        if capability.validate_value(value) is not None:
            raise MappingError("INVALID_VALUE")
        domain, service, data = self._service(value)
        if (domain, service) not in ALLOWED_SERVICES:
            raise MappingError("SERVICE_NOT_ALLOWED")
        return ServiceCall(domain, service, self.entity_id, data)

    def _service(self, value: object) -> tuple[str, str, dict[str, Any]]:
        kind = self.kind
        if kind is K.ON_OFF:
            return self.domain, "turn_on" if value is True else "turn_off", {}
        if kind is K.BRIGHTNESS:
            assert isinstance(value, int | float)
            if not float(value).is_integer():
                raise MappingError("INVALID_VALUE")
            return "light", "turn_on", {"brightness_pct": int(value)}
        if kind is K.POSITION:
            assert isinstance(value, int | float)
            if not float(value).is_integer():
                raise MappingError("INVALID_VALUE")
            return "cover", "set_cover_position", {"position": int(value)}
        if kind is K.HVAC_MODE:
            if value not in self.allowed_modes:
                raise MappingError("MODE_NOT_SUPPORTED")
            return "climate", "set_hvac_mode", {"hvac_mode": value}
        if kind is K.TARGET_TEMPERATURE:
            assert isinstance(value, int | float) and self.temperature_unit is not None
            if (self.minimum_c is not None and value < self.minimum_c - 1e-9) or (
                self.maximum_c is not None and value > self.maximum_c + 1e-9
            ):
                raise MappingError("OUT_OF_DEVICE_RANGE")
            temperature = round(from_celsius(float(value), self.temperature_unit), 2)
            return "climate", "set_temperature", {"temperature": temperature}
        if kind is K.LOCK:
            return "lock", "lock" if value == "locked" else "unlock", {}
        raise MappingError("NOT_WRITABLE")


# ---- mapping result -------------------------------------------------------------------------


@dataclass(frozen=True)
class EntityMapping:
    """One configured device's view of one raw HA revision (or of a missing entity)."""

    device_id: str
    entity_id: str
    connectivity: Connectivity
    values: Mapping[CapabilityKind, CommandValue] = field(default_factory=dict)
    issues: Mapping[CapabilityKind, Issue] = field(default_factory=dict)
    descriptors: Mapping[CapabilityKind, ServiceDescriptor] = field(default_factory=dict)
    write_blocks: Mapping[CapabilityKind, str] = field(default_factory=dict)
    assumed: bool = False
    connectivity_detail: str | None = None  # e.g. ENTITY_MISSING, ENTITY_UNAVAILABLE

    @property
    def readable(self) -> frozenset[CapabilityKind]:
        return frozenset(self.values)

    @property
    def degraded(self) -> bool:
        """Transport fine, but this configured entity or one of its capabilities is unusable."""
        if self.connectivity is not Connectivity.ONLINE:
            return True
        return any(
            issue.reason in (QualityReason.INVALID_REPORT, QualityReason.UNSUPPORTED_MAPPING)
            for issue in self.issues.values()
        )


class _Invalid(Exception):
    def __init__(self, detail: str, reason: QualityReason = QualityReason.INVALID_REPORT) -> None:
        super().__init__(detail)
        self.issue = Issue(reason, detail)


def _unsupported(detail: str) -> _Invalid:
    return _Invalid(detail, QualityReason.UNSUPPORTED_MAPPING)


def entity_domain(entity_id: str) -> str:
    return entity_id.split(".", 1)[0]


def missing_entity(device: Device, detail: str = "ENTITY_MISSING") -> EntityMapping:
    return EntityMapping(
        device.id, device.external_ref, Connectivity.OFFLINE, connectivity_detail=detail
    )


def map_entity(
    device: Device, entity: HaEntityState | None, *, temperature_unit: str | None = None
) -> EntityMapping:
    """Map one raw revision for one configured device. Deterministic and side-effect free."""
    if entity is None:
        return missing_entity(device)
    if entity.entity_id != device.external_ref:
        raise ValueError("the entity does not belong to this device")
    if entity.state == UNAVAILABLE:
        return EntityMapping(
            device.id,
            entity.entity_id,
            Connectivity.OFFLINE,
            connectivity_detail="ENTITY_UNAVAILABLE",
        )
    if entity.state == UNKNOWN:
        # HA has no value: not false, not zero. Connectivity is unknown, not offline.
        return EntityMapping(
            device.id, entity.entity_id, Connectivity.UNKNOWN, connectivity_detail="STATE_UNKNOWN"
        )
    domain = entity_domain(entity.entity_id)
    supported = DOMAIN_KINDS.get(domain, frozenset())
    attrs = entity.attributes
    values: dict[CapabilityKind, CommandValue] = {}
    issues: dict[CapabilityKind, Issue] = {}
    descriptors: dict[CapabilityKind, ServiceDescriptor] = {}
    blocks: dict[CapabilityKind, str] = {}
    for cap in device.capabilities:
        if cap.kind not in supported:
            issues[cap.kind] = Issue(QualityReason.UNSUPPORTED_MAPPING, "MAPPER_NOT_IMPLEMENTED")
            continue
        extractor = _EXTRACTORS[domain]
        try:
            value, descriptor, block = extractor(cap, entity, attrs, temperature_unit)
        except _Invalid as exc:
            issues[cap.kind] = exc.issue
            continue
        if value is not None:
            if cap.validate_value(value) is not None:
                issues[cap.kind] = Issue(QualityReason.INVALID_REPORT, "OUT_OF_RANGE")
            else:
                values[cap.kind] = value
        if descriptor is not None and cap.writable:
            descriptors[cap.kind] = descriptor
        elif block is not None and cap.writable:
            blocks[cap.kind] = block
    return EntityMapping(
        device.id,
        entity.entity_id,
        Connectivity.ONLINE,
        values,
        issues,
        descriptors,
        blocks,
        assumed=_assumed(attrs),
    )


def _assumed(attrs: Mapping[str, Any]) -> bool:
    # True blocks trust; a malformed value is treated as assumed (fail closed); false or
    # absent proves nothing either way (trust still needs a profile).
    if "assumed_state" not in attrs:
        return False
    value = attrs["assumed_state"]
    return value is not False


# ---- attribute helpers ----------------------------------------------------------------------


def _features(attrs: Mapping[str, Any]) -> int:
    value = attrs.get("supported_features", 0)
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _Invalid("FEATURES_MALFORMED")
    return value


def _finite(value: Any, detail: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _Invalid(detail)
    if not math.isfinite(value):
        raise _Invalid(detail)
    return float(value)


def _strict_number(text: str) -> float:
    if len(text) > 32 or not _NUMERIC.match(text):
        raise _Invalid("NOT_NUMERIC")
    value = float(text)
    if not math.isfinite(value):
        raise _Invalid("NOT_NUMERIC")
    return value


def _on_off(state: str) -> bool:
    if state == "on":
        return True
    if state == "off":
        return False
    raise _Invalid("STATE_NOT_ON_OFF")


Extracted = tuple[CommandValue | None, ServiceDescriptor | None, str | None]


def _descriptor(cap: Capability, entity: HaEntityState, **extra: Any) -> ServiceDescriptor:
    return ServiceDescriptor(cap.kind, entity_domain(entity.entity_id), entity.entity_id, **extra)


# ---- per-domain extractors ------------------------------------------------------------------


def _light(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    if cap.kind is K.ON_OFF:
        return _on_off(entity.state), _descriptor(cap, entity), None
    # BRIGHTNESS
    modes = attrs.get("supported_color_modes")
    if modes is None:
        raise _unsupported("NO_COLOR_MODES")
    if not isinstance(modes, list) or not all(isinstance(m, str) for m in modes):
        raise _Invalid("COLOR_MODES_MALFORMED")
    if not DIMMABLE_COLOR_MODES.intersection(modes):
        raise _unsupported("NOT_DIMMABLE")
    descriptor = _descriptor(cap, entity)
    is_on = _on_off(entity.state)
    if not is_on:
        return None, descriptor, None  # off: no brightness is invented (capability min is 1)
    color_mode = attrs.get("color_mode")
    if color_mode is not None and not isinstance(color_mode, str):
        raise _Invalid("COLOR_MODE_MALFORMED")
    if color_mode == "onoff":
        raise _Invalid("COLOR_MODE_ONOFF")
    raw = attrs.get("brightness")
    if raw is None:
        raise _Invalid("BRIGHTNESS_MISSING")
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 255:
        raise _Invalid("BRIGHTNESS_MALFORMED")
    return brightness_to_percent(raw), descriptor, None


def _switch(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    return _on_off(entity.state), _descriptor(cap, entity), None


def _cover(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    features = _features(attrs)
    can_set = bool(features & COVER_SET_POSITION)
    raw = attrs.get("current_position")
    if raw is None:
        if can_set:
            raise _Invalid("POSITION_MISSING")
        raise _unsupported("NO_POSITION")  # open/closed never become 100/0
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 100:
        raise _Invalid("POSITION_MALFORMED")
    if can_set:
        return raw, _descriptor(cap, entity), None
    return raw, None, "NO_SET_POSITION"


def _climate(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    if cap.kind is K.HVAC_MODE:
        modes = attrs.get("hvac_modes")
        if modes is None:
            raise _unsupported("NO_HVAC_MODES")
        if not isinstance(modes, list) or not all(isinstance(m, str) for m in modes):
            raise _Invalid("HVAC_MODES_MALFORMED")
        if entity.state not in modes:
            raise _Invalid("MODE_NOT_IN_HVAC_MODES")
        if entity.state not in cap.options:
            raise _Invalid("MODE_NOT_CONFIGURED")
        allowed = frozenset(modes).intersection(cap.options)
        return entity.state, _descriptor(cap, entity, allowed_modes=allowed), None
    if unit is None:
        raise _unsupported("UNIT_UNKNOWN")
    if cap.kind is K.TEMPERATURE:
        raw = attrs.get("current_temperature")
        if raw is None:
            return None, None, None
        return round(to_celsius(_finite(raw, "TEMPERATURE_MALFORMED"), unit), 2), None, None
    # TARGET_TEMPERATURE
    features = _features(attrs)
    if not features & CLIMATE_TARGET_TEMPERATURE:
        raise _unsupported("NO_TARGET_TEMPERATURE")  # e.g. range-only thermostats
    raw = attrs.get("temperature")
    value = None if raw is None else round(to_celsius(_finite(raw, "SETPOINT_MALFORMED"), unit), 2)
    descriptor, block = _setpoint_descriptor(cap, entity, attrs, unit)
    return value, descriptor, block


def _setpoint_descriptor(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str
) -> tuple[ServiceDescriptor | None, str | None]:
    try:
        low = to_celsius(_finite(attrs.get("min_temp"), "RANGE"), unit)
        high = to_celsius(_finite(attrs.get("max_temp"), "RANGE"), unit)
    except _Invalid:
        return None, "SETPOINT_RANGE_UNKNOWN"
    step_raw = attrs.get("target_temp_step")
    if step_raw is not None:
        try:
            step = _finite(step_raw, "STEP")
        except _Invalid:
            return None, "SETPOINT_STEP_MALFORMED"
        step_c = step * 5.0 / 9.0 if unit == "°F" else step
        # A device quantization coarser than the configured matching tolerance would make a
        # correct report look like a mismatch: block the mapping, never widen the tolerance.
        if step_c > (cap.step or 1.0) + 1e-9:
            return None, "SETPOINT_STEP_TOO_COARSE"
    return (
        _descriptor(cap, entity, temperature_unit=unit, minimum_c=low, maximum_c=high),
        None,
    )


def _media(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    if entity.state == "off":
        value: bool = False
    elif entity.state in MEDIA_ON_STATES:
        value = True
    else:
        raise _Invalid("AMBIGUOUS_STATE")  # standby and anything else are not "on"
    features = _features(attrs)
    if features & MEDIA_TURN_ON and features & MEDIA_TURN_OFF:
        return value, _descriptor(cap, entity), None
    return value, None, "NO_TURN_ON_OFF"


def _sensor(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    if attrs.get("device_class") != _SENSOR_CLASS[cap.kind]:
        raise _unsupported("DEVICE_CLASS_MISMATCH")
    measured = attrs.get("unit_of_measurement")
    if measured not in _SENSOR_UNITS[cap.kind]:
        raise _unsupported("UNIT_NOT_SUPPORTED")  # kWh is energy, never power
    number = _strict_number(entity.state)
    if cap.kind is K.TEMPERATURE:
        return round(to_celsius(number, measured), 2), None, None
    if cap.kind is K.POWER:
        return round(kilowatts_to_watts(number) if measured == "kW" else number, 3), None, None
    return number, None, None


def _binary(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    if attrs.get("device_class") not in OCCUPANCY_CLASSES:
        raise _unsupported("DEVICE_CLASS_NOT_OCCUPANCY")  # door/smoke/lock are not occupancy
    return _on_off(entity.state), None, None


def _lock(
    cap: Capability, entity: HaEntityState, attrs: Mapping[str, Any], unit: str | None
) -> Extracted:
    state = entity.state
    if state in LOCK_TRANSITIONAL:
        raise _Invalid("LOCK_TRANSITIONAL")
    if state == "jammed":
        raise _Invalid("LOCK_JAMMED")
    if state not in ("locked", "unlocked"):
        raise _Invalid("LOCK_STATE_UNKNOWN")
    if attrs.get("code_format") is not None:
        return state, None, "CODE_REQUIRED"  # no PIN is ever sent
    return state, _descriptor(cap, entity), None


_EXTRACTORS = {
    "light": _light,
    "switch": _switch,
    "cover": _cover,
    "climate": _climate,
    "media_player": _media,
    "sensor": _sensor,
    "binary_sensor": _binary,
    "lock": _lock,
}


def same_value(a: object, b: object) -> bool:
    """Type-strict equality: True is not 1, 1 is not 1.0 for bool/number confusion."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b


__all__ = [
    "ALLOWED_SERVICES",
    "DOMAIN_KINDS",
    "EntityMapping",
    "Issue",
    "MappingError",
    "QualityReason",
    "ServiceCall",
    "ServiceDescriptor",
    "ValueType",
    "map_entity",
    "missing_entity",
    "same_value",
]
