"""S2-07 pure mapping: eight domains, unit conversion, data quality, service descriptors.

Synthetic entity fixtures only (documented HA attribute shapes, Level A). For every domain:
a supported fixture, an unsupported feature, missing attributes, malformed data,
unknown/unavailable, conversion boundaries and a configured-capability mismatch.
"""

import math

import pytest
from ha_home import DEVICES, device, entity

from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.models import DeviceType
from smarthome.domain.state import Connectivity
from smarthome.gateway.ha.mapping import (
    ALLOWED_SERVICES,
    MappingError,
    QualityReason,
    brightness_to_percent,
    celsius_to_fahrenheit,
    fahrenheit_to_celsius,
    map_entity,
    missing_entity,
    same_value,
)

R = QualityReason
LIGHT = DEVICES["light"]
SWITCH = DEVICES["switch"]
COVER = DEVICES["cover"]
AC = DEVICES["climate"]
TV = DEVICES["media_player"]
TEMP = DEVICES["sensor"]
POWER = DEVICES["power"]
HUMIDITY = DEVICES["humidity"]
MOTION = DEVICES["binary_sensor"]
LOCK = DEVICES["lock"]
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}


def reason(mapping, kind):
    return mapping.issues[kind].reason if kind in mapping.issues else None


# ---- availability shared by every domain ----------------------------------------------------


@pytest.mark.parametrize("dev", list(DEVICES.values()), ids=list(DEVICES))
def test_unavailable_is_offline_and_unknown_is_neither_false_nor_zero(dev) -> None:
    down = map_entity(dev, entity(dev.external_ref, "unavailable"))
    assert down.connectivity is Connectivity.OFFLINE and not down.values and down.degraded
    unknown = map_entity(dev, entity(dev.external_ref, "unknown"))
    assert unknown.connectivity is Connectivity.UNKNOWN and not unknown.values
    gone = missing_entity(dev)
    assert (
        gone.connectivity is Connectivity.OFFLINE and gone.connectivity_detail == "ENTITY_MISSING"
    )


def test_entity_of_another_device_is_refused() -> None:
    with pytest.raises(ValueError):
        map_entity(LIGHT, entity("light.other", "on"))


# ---- light ----------------------------------------------------------------------------------


def test_light_dimmer_maps_on_off_and_brightness_with_boundaries() -> None:
    for raw, pct in ((255, 100), (128, 50), (3, 1), (1, 0)):
        m = map_entity(LIGHT, entity("light.living", "on", brightness=raw, **DIMMER))
        assert m.values[K.ON_OFF] is True
        if pct >= 1:
            assert m.values[K.BRIGHTNESS] == pct
        else:  # 0.39 % is below the configured minimum 1: invalid, never clamped to 1
            assert reason(m, K.BRIGHTNESS) is R.INVALID_REPORT
    assert brightness_to_percent(1) == 0 and brightness_to_percent(254) == 100
    assert set(m.descriptors) == {K.ON_OFF, K.BRIGHTNESS}


def test_light_off_invents_no_brightness() -> None:
    m = map_entity(LIGHT, entity("light.living", "off", brightness=None, **DIMMER))
    assert m.values == {K.ON_OFF: False} and K.BRIGHTNESS not in m.issues


def test_light_without_dimming_mode_does_not_support_brightness() -> None:
    m = map_entity(
        LIGHT, entity("light.living", "on", supported_color_modes=["onoff"], color_mode="onoff")
    )
    assert m.values == {K.ON_OFF: True}
    assert m.issues[K.BRIGHTNESS].detail == "NOT_DIMMABLE"
    assert reason(m, K.BRIGHTNESS) is R.UNSUPPORTED_MAPPING and K.BRIGHTNESS not in m.descriptors
    missing = map_entity(LIGHT, entity("light.living", "on", brightness=100))
    assert missing.issues[K.BRIGHTNESS].detail == "NO_COLOR_MODES"  # not inferred


@pytest.mark.parametrize(
    "attrs",
    [
        {"brightness": None, **DIMMER},
        {"brightness": True, **DIMMER},
        {"brightness": 256, **DIMMER},
        {"brightness": 12.5, **DIMMER},
        {"brightness": "128", **DIMMER},
        {"brightness": 100, "supported_color_modes": "brightness"},
        {"brightness": 100, "supported_color_modes": ["brightness"], "color_mode": "onoff"},
    ],
)
def test_light_malformed_brightness_disables_only_brightness(attrs) -> None:
    m = map_entity(LIGHT, entity("light.living", "on", **attrs))
    assert m.values == {K.ON_OFF: True}  # the independent capability survives
    assert reason(m, K.BRIGHTNESS) is R.INVALID_REPORT


def test_light_odd_state_is_not_on() -> None:
    m = map_entity(LIGHT, entity("light.living", "flashing", **DIMMER))
    assert reason(m, K.ON_OFF) is R.INVALID_REPORT and K.ON_OFF not in m.values


def test_light_service_descriptors_are_allowlisted() -> None:
    m = map_entity(LIGHT, entity("light.living", "on", brightness=128, **DIMMER))
    on = m.descriptors[K.ON_OFF].call(LIGHT.capability(K.ON_OFF), True)
    off = m.descriptors[K.ON_OFF].call(LIGHT.capability(K.ON_OFF), False)
    dim = m.descriptors[K.BRIGHTNESS].call(LIGHT.capability(K.BRIGHTNESS), 40)
    assert (on.service, off.service) == ("turn_on", "turn_off")
    assert (dim.domain, dim.service, dict(dim.data)) == ("light", "turn_on", {"brightness_pct": 40})
    assert dim.entity_id == "light.living"
    for bad in (0, 101, 40.5, True):
        with pytest.raises(MappingError):
            m.descriptors[K.BRIGHTNESS].call(LIGHT.capability(K.BRIGHTNESS), bad)
    for call in (on, off, dim):
        assert (call.domain, call.service) in ALLOWED_SERVICES


# ---- switch ---------------------------------------------------------------------------------


def test_switch_keeps_configured_safety_and_maps_on_off() -> None:
    m = map_entity(SWITCH, entity("switch.heater", "on"))
    assert m.values == {K.ON_OFF: True}
    cap = SWITCH.capability(K.ON_OFF)
    assert cap.requires_confirmation(True) and not cap.requires_confirmation(False)
    assert m.descriptors[K.ON_OFF].call(cap, True).service == "turn_on"
    assert reason(map_entity(SWITCH, entity("switch.heater", "1")), K.ON_OFF) is R.INVALID_REPORT


def test_switch_with_a_configured_capability_it_cannot_provide() -> None:
    dev = device("d", "switch.x", DeviceType.PLUG, (caps.on_off(), caps.brightness()))
    m = map_entity(dev, entity("switch.x", "off"))
    assert m.values == {K.ON_OFF: False}
    assert m.issues[K.BRIGHTNESS].detail == "MAPPER_NOT_IMPLEMENTED"


# ---- cover ----------------------------------------------------------------------------------


def test_cover_position_needs_current_position_and_set_position_to_write() -> None:
    m = map_entity(
        COVER, entity("cover.curtain", "open", current_position=100, supported_features=15)
    )
    assert m.values == {K.POSITION: 100} and K.POSITION in m.descriptors
    call = m.descriptors[K.POSITION].call(COVER.capability(K.POSITION), 0)
    assert (call.service, dict(call.data)) == ("set_cover_position", {"position": 0})
    read_only = map_entity(
        COVER, entity("cover.curtain", "open", current_position=40, supported_features=3)
    )
    assert read_only.values == {K.POSITION: 40} and not read_only.descriptors
    assert read_only.write_blocks[K.POSITION] == "NO_SET_POSITION"


@pytest.mark.parametrize("state", ["open", "closed", "opening", "closing"])
def test_cover_state_alone_never_becomes_a_position(state) -> None:
    m = map_entity(COVER, entity("cover.curtain", state, supported_features=3))
    assert not m.values and reason(m, K.POSITION) is R.UNSUPPORTED_MAPPING


@pytest.mark.parametrize(
    "attrs",
    [
        {"supported_features": 4},  # SET_POSITION but no current_position
        {"current_position": 101, "supported_features": 4},
        {"current_position": -1, "supported_features": 4},
        {"current_position": 50.5, "supported_features": 4},
        {"current_position": True, "supported_features": 4},
        {"current_position": 50, "supported_features": True},
    ],
)
def test_cover_malformed_position_is_invalid(attrs) -> None:
    m = map_entity(COVER, entity("cover.curtain", "open", **attrs))
    assert not m.values and reason(m, K.POSITION) is R.INVALID_REPORT


# ---- climate --------------------------------------------------------------------------------

CLIMATE = {
    "hvac_modes": ["off", "cool", "heat", "auto", "dry"],
    "supported_features": 1,
    "min_temp": 16,
    "max_temp": 30,
    "target_temp_step": 0.5,
    "temperature": 24,
    "current_temperature": 27.5,
    "hvac_action": "heating",
}


def test_climate_maps_mode_setpoint_and_measured_temperature_separately() -> None:
    m = map_entity(AC, entity("climate.ac", "cool", **CLIMATE), temperature_unit="°C")
    assert m.values == {K.HVAC_MODE: "cool", K.TARGET_TEMPERATURE: 24.0, K.TEMPERATURE: 27.5}
    mode = m.descriptors[K.HVAC_MODE].call(AC.capability(K.HVAC_MODE), "heat")
    assert dict(mode.data) == {"hvac_mode": "heat"}
    with pytest.raises(MappingError):  # configured but not offered by this entity
        m.descriptors[K.HVAC_MODE].call(AC.capability(K.HVAC_MODE), "dry")
    setpoint = m.descriptors[K.TARGET_TEMPERATURE].call(AC.capability(K.TARGET_TEMPERATURE), 22.5)
    assert dict(setpoint.data) == {"temperature": 22.5}
    assert K.ON_OFF not in m.values  # no invented on_off for climate


def test_climate_fahrenheit_converts_both_ways() -> None:
    attrs = {
        **CLIMATE,
        "temperature": 75.2,
        "current_temperature": 68,
        "min_temp": 61,
        "max_temp": 86,
        "target_temp_step": 0.5,
    }
    m = map_entity(AC, entity("climate.ac", "cool", **attrs), temperature_unit="°F")
    assert m.values[K.TARGET_TEMPERATURE] == 24.0 and m.values[K.TEMPERATURE] == 20.0
    call = m.descriptors[K.TARGET_TEMPERATURE].call(AC.capability(K.TARGET_TEMPERATURE), 24)
    assert dict(call.data) == {"temperature": 75.2}
    assert math.isclose(fahrenheit_to_celsius(celsius_to_fahrenheit(21.5)), 21.5)
    with pytest.raises(MappingError):  # below the device range (61 °F ≈ 16.1 °C)
        m.descriptors[K.TARGET_TEMPERATURE].call(AC.capability(K.TARGET_TEMPERATURE), 16)


def test_climate_unknown_unit_maps_no_temperature() -> None:
    m = map_entity(AC, entity("climate.ac", "cool", **CLIMATE), temperature_unit=None)
    assert m.values == {K.HVAC_MODE: "cool"}
    assert m.issues[K.TARGET_TEMPERATURE].detail == "UNIT_UNKNOWN"


def test_climate_hvac_action_is_not_a_mode_and_unknown_modes_are_invalid() -> None:
    m = map_entity(AC, entity("climate.ac", "heating", **CLIMATE), temperature_unit="°C")
    assert reason(m, K.HVAC_MODE) is R.INVALID_REPORT
    dry = map_entity(AC, entity("climate.ac", "dry", **CLIMATE), temperature_unit="°C")
    assert dry.issues[K.HVAC_MODE].detail == "MODE_NOT_CONFIGURED"


def test_climate_range_only_and_coarse_step_are_not_writable() -> None:
    range_only = {**CLIMATE, "supported_features": 2}
    m = map_entity(AC, entity("climate.ac", "cool", **range_only), temperature_unit="°C")
    assert reason(m, K.TARGET_TEMPERATURE) is R.UNSUPPORTED_MAPPING
    coarse = {**CLIMATE, "target_temp_step": 1}
    c = map_entity(AC, entity("climate.ac", "cool", **coarse), temperature_unit="°C")
    assert c.values[K.TARGET_TEMPERATURE] == 24.0  # still readable
    assert c.write_blocks[K.TARGET_TEMPERATURE] == "SETPOINT_STEP_TOO_COARSE"


@pytest.mark.parametrize(
    "attrs",
    [
        {**CLIMATE, "temperature": "24"},
        {**CLIMATE, "temperature": True},
        {**CLIMATE, "temperature": 40},  # outside the configured 16..30, never clamped
        {**CLIMATE, "hvac_modes": "cool"},
    ],
)
def test_climate_malformed_values(attrs) -> None:
    m = map_entity(AC, entity("climate.ac", "cool", **attrs), temperature_unit="°C")
    assert any(i.reason is R.INVALID_REPORT for i in m.issues.values())


# ---- media player ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "value"),
    [("off", False), ("on", True), ("idle", True), ("playing", True), ("paused", True)],
)
def test_media_player_on_off_subset(state, value) -> None:
    m = map_entity(TV, entity("media_player.tv", state, supported_features=128 | 256))
    assert m.values == {K.ON_OFF: value} and K.ON_OFF in m.descriptors


@pytest.mark.parametrize("state", ["standby", "dreaming", "ON"])
def test_media_player_ambiguous_states_are_not_on(state) -> None:
    m = map_entity(TV, entity("media_player.tv", state, supported_features=384))
    assert not m.values and reason(m, K.ON_OFF) is R.INVALID_REPORT


def test_media_player_needs_both_turn_on_and_turn_off_to_write() -> None:
    m = map_entity(TV, entity("media_player.tv", "on", supported_features=128))
    assert m.values == {K.ON_OFF: True} and m.write_blocks[K.ON_OFF] == "NO_TURN_ON_OFF"


# ---- sensor ---------------------------------------------------------------------------------


def test_sensor_temperature_humidity_power_with_conversions() -> None:
    t = map_entity(
        TEMP, entity("sensor.temp", "71.6", device_class="temperature", unit_of_measurement="°F")
    )
    assert t.values == {K.TEMPERATURE: 22.0}
    h = map_entity(
        HUMIDITY,
        entity("sensor.humidity", "55.5", device_class="humidity", unit_of_measurement="%"),
    )
    assert h.values == {K.HUMIDITY: 55.5}
    p = map_entity(
        POWER, entity("sensor.power", "1.25", device_class="power", unit_of_measurement="kW")
    )
    assert p.values == {K.POWER: 1250.0} and not p.descriptors  # read-only
    w = map_entity(
        POWER, entity("sensor.power", "0", device_class="power", unit_of_measurement="W")
    )
    assert w.values == {K.POWER: 0.0}


@pytest.mark.parametrize(
    ("state", "attrs", "expected"),
    [
        ("12", {"device_class": "energy", "unit_of_measurement": "kWh"}, R.UNSUPPORTED_MAPPING),
        ("12", {"device_class": "power", "unit_of_measurement": "kWh"}, R.UNSUPPORTED_MAPPING),
        ("12", {"unit_of_measurement": "W"}, R.UNSUPPORTED_MAPPING),
        ("12", {"device_class": "power"}, R.UNSUPPORTED_MAPPING),
        ("nan", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("inf", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("1e999", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("true", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("12 W", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("-5", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
        ("20000", {"device_class": "power", "unit_of_measurement": "W"}, R.INVALID_REPORT),
    ],
)
def test_sensor_rejects_unsupported_units_and_non_numbers(state, attrs, expected) -> None:
    m = map_entity(POWER, entity("sensor.power", state, **attrs))
    assert not m.values and reason(m, K.POWER) is expected


def test_sensor_device_class_must_match_the_configured_capability() -> None:
    m = map_entity(
        TEMP, entity("sensor.temp", "40", device_class="humidity", unit_of_measurement="%")
    )
    assert m.issues[K.TEMPERATURE].detail == "DEVICE_CLASS_MISMATCH"


# ---- binary sensor --------------------------------------------------------------------------


@pytest.mark.parametrize("device_class", ["occupancy", "motion", "presence"])
def test_binary_sensor_occupancy_classes(device_class) -> None:
    on = map_entity(MOTION, entity("binary_sensor.motion", "on", device_class=device_class))
    off = map_entity(MOTION, entity("binary_sensor.motion", "off", device_class=device_class))
    assert on.values == {K.OCCUPANCY: True} and off.values == {K.OCCUPANCY: False}
    assert not on.descriptors  # read-only


@pytest.mark.parametrize("device_class", ["door", "smoke", "lock", None])
def test_binary_sensor_other_classes_are_not_occupancy(device_class) -> None:
    m = map_entity(MOTION, entity("binary_sensor.motion", "on", device_class=device_class))
    assert not m.values and reason(m, K.OCCUPANCY) is R.UNSUPPORTED_MAPPING


def test_binary_sensor_malformed_state() -> None:
    m = map_entity(MOTION, entity("binary_sensor.motion", "detected", device_class="motion"))
    assert reason(m, K.OCCUPANCY) is R.INVALID_REPORT


# ---- lock -----------------------------------------------------------------------------------


def test_lock_maps_locked_and_unlocked_and_keeps_security_classification() -> None:
    m = map_entity(LOCK, entity("lock.front", "locked"))
    assert m.values == {K.LOCK: "locked"}
    cap = LOCK.capability(K.LOCK)
    assert cap.requires_confirmation("unlocked") and not cap.requires_confirmation("locked")
    unlock = m.descriptors[K.LOCK].call(cap, "unlocked")
    assert (unlock.domain, unlock.service, dict(unlock.data)) == ("lock", "unlock", {})


@pytest.mark.parametrize("state", ["locking", "unlocking", "jammed", "open", "opening", "x"])
def test_lock_transitional_and_jammed_are_not_values(state) -> None:
    m = map_entity(LOCK, entity("lock.front", state))
    assert not m.values and reason(m, K.LOCK) is R.INVALID_REPORT


def test_lock_requiring_a_code_has_no_writable_mapping() -> None:
    m = map_entity(LOCK, entity("lock.front", "locked", code_format="^\\d{4}$"))
    assert m.values == {K.LOCK: "locked"} and not m.descriptors
    assert m.write_blocks[K.LOCK] == "CODE_REQUIRED"


# ---- assumed_state and type strictness ------------------------------------------------------


@pytest.mark.parametrize(("value", "assumed"), [(True, True), (False, False), ("yes", True)])
def test_assumed_state_flag(value, assumed) -> None:
    m = map_entity(SWITCH, entity("switch.heater", "on", assumed_state=value))
    assert m.assumed is assumed
    assert map_entity(SWITCH, entity("switch.heater", "on")).assumed is False  # absent


def test_same_value_is_type_strict() -> None:
    assert same_value(True, True) and not same_value(True, 1) and not same_value(1, True)
    assert same_value(21.5, 21.5) and not same_value(21.5, 21.6)
