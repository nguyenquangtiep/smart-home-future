"""S2-08 dispatch payloads: the exact Home Assistant service each writable mapping would send.

Descriptors are built by the real mapping sink from synthetic entities (no transport). The
allowlist is checked as a whole, so a new service combination cannot slip in unnoticed.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
from ha_home import DEVICES, HA_VERSION, all_devices, at, connection, entity, profile, registry

from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.gateway.ha.mapping import (
    ALLOWED_SERVICES,
    CLIMATE_TARGET_TEMPERATURE,
    COVER_SET_POSITION,
    MEDIA_TURN_OFF,
    MEDIA_TURN_ON,
    MappingError,
)
from smarthome.gateway.ha.protocol import HaSnapshot
from smarthome.gateway.ha.sink import HaMappingSink

DEV = {device.id: device for device in all_devices()}
ALL_PROFILES = registry(*(profile(device) for device in all_devices()))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


def snapshot(*entities, unit: str | None = "°C"):
    return HaSnapshot(
        1,
        {e.entity_id: e for e in entities},
        1,
        at(10),
        100,
        ha_version=HA_VERSION,
        received_mono=10.0,
        temperature_unit=unit,
    )


async def descriptor_for(device_key: str, *entities, unit: str | None = "°C", kind: K):
    device = DEVICES[device_key]
    sink = HaMappingSink(connection(), all_devices(), profiles=ALL_PROFILES)
    await sink.apply_snapshot(snapshot(*entities, unit=unit))
    descriptor = sink.descriptor(device.id, kind)
    assert descriptor is not None, f"no descriptor for {kind}"
    capability = device.capability(kind)
    assert capability is not None
    return descriptor, capability


PAYLOADS = [
    pytest.param(
        "light",
        [
            entity(
                "light.living",
                "off",
                1,
                brightness=0,
                supported_color_modes=["brightness"],
                color_mode="brightness",
            )
        ],
        K.ON_OFF,
        True,
        ("light", "turn_on", "light.living", {}),
        id="light-on",
    ),
    pytest.param(
        "light",
        [
            entity(
                "light.living",
                "on",
                1,
                brightness=128,
                supported_color_modes=["brightness"],
                color_mode="brightness",
            )
        ],
        K.ON_OFF,
        False,
        ("light", "turn_off", "light.living", {}),
        id="light-off",
    ),
    pytest.param(
        "light",
        [
            entity(
                "light.living",
                "on",
                1,
                brightness=128,
                supported_color_modes=["brightness"],
                color_mode="brightness",
            )
        ],
        K.BRIGHTNESS,
        50,
        ("light", "turn_on", "light.living", {"brightness_pct": 50}),
        id="light-brightness",
    ),
    pytest.param(
        "switch",
        [entity("switch.heater", "off", 1)],
        K.ON_OFF,
        True,
        ("switch", "turn_on", "switch.heater", {}),
        id="switch-on",
    ),
    pytest.param(
        "cover",
        [
            entity(
                "cover.curtain",
                "closed",
                1,
                current_position=0,
                supported_features=COVER_SET_POSITION,
            )
        ],
        K.POSITION,
        40,
        ("cover", "set_cover_position", "cover.curtain", {"position": 40}),
        id="cover-position",
    ),
    pytest.param(
        "media_player",
        [entity("media_player.tv", "off", 1, supported_features=MEDIA_TURN_ON | MEDIA_TURN_OFF)],
        K.ON_OFF,
        True,
        ("media_player", "turn_on", "media_player.tv", {}),
        id="media-on",
    ),
    pytest.param(
        "lock",
        [entity("lock.front", "unlocked", 1)],
        K.LOCK,
        "locked",
        ("lock", "lock", "lock.front", {}),
        id="lock-lock",
    ),
    pytest.param(
        "lock",
        [entity("lock.front", "locked", 1)],
        K.LOCK,
        "unlocked",
        ("lock", "unlock", "lock.front", {}),
        id="lock-unlock",
    ),
]


@pytest.mark.parametrize(("device_key", "entities", "kind", "value", "expected"), PAYLOADS)
def test_each_writable_mapping_produces_the_exact_service_call(
    device_key, entities, kind, value, expected
) -> None:
    async def body() -> None:
        descriptor, capability = await descriptor_for(device_key, *entities, kind=kind)
        call = descriptor.call(capability, value)
        assert (call.domain, call.service, call.entity_id, dict(call.data)) == expected

    run(body)


def test_climate_setpoint_is_converted_to_the_entity_unit_and_hvac_mode_is_allowlisted() -> None:
    async def body() -> None:
        climate = entity(
            "climate.ac",
            "cool",
            1,
            temperature=70,
            hvac_modes=["off", "cool", "heat"],
            temperature_unit="°F",
            supported_features=CLIMATE_TARGET_TEMPERATURE,
            min_temp=60,
            max_temp=86,
        )
        descriptor, capability = await descriptor_for(
            "climate", climate, unit="°F", kind=K.TARGET_TEMPERATURE
        )
        call = descriptor.call(capability, 24)
        assert (call.domain, call.service) == ("climate", "set_temperature")
        assert call.data == {"temperature": 75.2}  # 24 °C in the entity's Fahrenheit unit
        mode_descriptor, mode_cap = await descriptor_for(
            "climate", climate, unit="°F", kind=K.HVAC_MODE
        )
        assert mode_descriptor.call(mode_cap, "cool").data == {"hvac_mode": "cool"}
        with pytest.raises(MappingError):
            mode_descriptor.call(mode_cap, "dry")  # a mode the entity does not list

    run(body)


def test_the_service_allowlist_is_exactly_the_eleven_reviewed_combinations() -> None:
    assert (
        frozenset(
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
        == ALLOWED_SERVICES
    )
    assert len(ALLOWED_SERVICES) == 11


@pytest.mark.parametrize(
    ("device_key", "entities", "kind", "bad_value"),
    [
        pytest.param(
            "light",
            [
                entity(
                    "light.living",
                    "on",
                    1,
                    brightness=128,
                    supported_color_modes=["brightness"],
                    color_mode="brightness",
                )
            ],
            K.BRIGHTNESS,
            50.5,
            id="fractional-percent",
        ),
        pytest.param(
            "light",
            [
                entity(
                    "light.living",
                    "on",
                    1,
                    brightness=128,
                    supported_color_modes=["brightness"],
                    color_mode="brightness",
                )
            ],
            K.BRIGHTNESS,
            150,
            id="over-range",
        ),
        pytest.param(
            "light",
            [
                entity(
                    "light.living",
                    "on",
                    1,
                    brightness=128,
                    supported_color_modes=["brightness"],
                    color_mode="brightness",
                )
            ],
            K.ON_OFF,
            "on",
            id="not-a-boolean",
        ),
        pytest.param(
            "lock", [entity("lock.front", "locked", 1)], K.LOCK, "open", id="unknown-lock-value"
        ),
    ],
)
def test_invalid_values_never_produce_a_service_call(device_key, entities, kind, bad_value) -> None:
    async def body() -> None:
        descriptor, capability = await descriptor_for(device_key, *entities, kind=kind)
        with pytest.raises(MappingError):
            descriptor.call(capability, bad_value)

    run(body)


def test_no_call_carries_arbitrary_service_data_or_a_group_target() -> None:
    async def body() -> None:
        descriptor, capability = await descriptor_for(
            "light",
            entity(
                "light.living",
                "off",
                1,
                brightness=0,
                supported_color_modes=["brightness"],
                color_mode="brightness",
            ),
            kind=K.ON_OFF,
        )
        call = descriptor.call(capability, True)
        assert call.entity_id == "light.living"  # one configured entity, never a group or area
        assert "entity_id" not in call.data and "area_id" not in call.data
        assert set(call.data) <= {"brightness_pct"}

    run(body)


def test_lock_with_a_code_requirement_has_no_descriptor() -> None:
    async def body() -> None:
        with_code = entity("lock.front", "locked", 1, code_format="number")
        sink = HaMappingSink(connection(), all_devices(), profiles=ALL_PROFILES)
        await sink.apply_snapshot(snapshot(with_code))
        assert sink.descriptor(DEV["dev-lock"].id, K.LOCK) is None  # no PIN is ever sent

    run(body)
