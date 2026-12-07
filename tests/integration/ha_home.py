"""Synthetic Home Assistant home for S2-07 mapping tests (no real household, no device).

One home with one HA gateway and one configured device per supported domain, plus a raw
entity builder. Entity attributes follow the documented HA entity models; they are synthetic
fixtures, not observations of a real Home Assistant (Level A only).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import Capability, CapabilityKind, Role, SafetyClass, ValueType
from smarthome.domain.models import (
    Device,
    DeviceType,
    Floor,
    GatewayConnection,
    Home,
    Member,
    Room,
)
from smarthome.gateway.ha.profiles import (
    MAPPING_VERSION,
    ProfileFingerprint,
    ProfileRegistry,
    ProfileScope,
    ProfileStatus,
    ReliabilityProfile,
)
from smarthome.gateway.ha.protocol import HaEntityState, HaStateChange

K = CapabilityKind
HOME = "home-ha"
GW = "ha-main"
HA_VERSION = "2026.10.0"
T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def connection(gateway_id: str = GW, home_id: str = HOME) -> GatewayConnection:
    return GatewayConnection(
        id=gateway_id,
        home_id=home_id,
        kind="home_assistant",
        name="HA",
        url="wss://ha.test:8123/api/websocket",
        secret_ref="SMARTHOME_HA_TOKEN",
    )


def home(home_id: str = HOME) -> Home:
    return Home(
        id=home_id,
        name="HA home",
        floors=(Floor(id="f1", name="Tầng 1", level=1),),
        rooms=(Room(id="r1", floor_id="f1", name="Phòng khách", footprint=(0, 0, 5, 5)),),
    )


def device(
    device_id: str,
    entity_id: str,
    dtype: DeviceType,
    capabilities: tuple[Capability, ...],
    *,
    gateway: str = GW,
    home_id: str = HOME,
    manufacturer: str = "Acme",
    model: str = "M1",
) -> Device:
    return Device(
        id=device_id,
        home_id=home_id,
        room_id="r1",
        name=device_id,
        type=dtype,
        manufacturer=manufacturer,
        model=model,
        capabilities=capabilities,
        gateway=gateway,
        external_ref=entity_id,
    )


def temperature_sensor() -> Capability:
    return Capability(
        kind=K.TEMPERATURE,
        value_type=ValueType.NUMBER,
        minimum=-40,
        maximum=80,
        step=0.1,
        unit="°C",
        max_age_s=900,
    )


def power_sensor() -> Capability:
    return Capability(kind=K.POWER, value_type=ValueType.NUMBER, minimum=0, maximum=10000, unit="W")


def high_power_switch() -> Capability:
    return caps.on_off(safety=SafetyClass.HIGH_POWER, safe_values=(False,), min_role=Role.OWNER)


DEVICES: dict[str, Device] = {
    "light": device(
        "dev-light", "light.living", DeviceType.LIGHT, (caps.on_off(), caps.brightness())
    ),
    "switch": device(
        "dev-heater", "switch.heater", DeviceType.WATER_HEATER, (high_power_switch(),)
    ),
    "cover": device("dev-cover", "cover.curtain", DeviceType.CURTAIN, (caps.position(),)),
    "climate": device(
        "dev-ac",
        "climate.ac",
        DeviceType.AIR_CONDITIONER,
        (
            caps.hvac_mode(("off", "cool", "heat", "auto")),
            caps.target_temperature(16, 30),
            temperature_sensor(),
        ),
    ),
    "media_player": device("dev-tv", "media_player.tv", DeviceType.TV, (caps.on_off(),)),
    "sensor": device("dev-temp", "sensor.temp", DeviceType.SENSOR, (temperature_sensor(),)),
    "power": device("dev-meter", "sensor.power", DeviceType.ENERGY_METER, (power_sensor(),)),
    "humidity": device(
        "dev-humidity",
        "sensor.humidity",
        DeviceType.SENSOR,
        (caps.sensor(K.HUMIDITY, "%"),),
    ),
    "binary_sensor": device(
        "dev-motion", "binary_sensor.motion", DeviceType.SENSOR, (caps.sensor(K.OCCUPANCY, None),)
    ),
    "lock": device("dev-lock", "lock.front", DeviceType.LOCK, (caps.lock(),)),
}


def all_devices() -> list[Device]:
    return list(DEVICES.values())


def members() -> list[Member]:
    return [
        Member(user_id="u-owner", home_id=HOME, display_name="Owner", role=Role.OWNER),
        Member(user_id="u-member", home_id=HOME, display_name="Member", role=Role.MEMBER),
    ]


def raw(entity_id: str, state: str, updated: float = 0, **attributes: Any) -> dict[str, Any]:
    """A raw HA state object (wire shape)."""
    return {
        "entity_id": entity_id,
        "state": state,
        "attributes": attributes,
        "last_updated": at(updated).isoformat(),
        "last_changed": at(updated).isoformat(),
        "context": {"id": f"ctx-{entity_id}-{updated:g}", "parent_id": None, "user_id": None},
    }


def entity(
    entity_id: str,
    state: str,
    updated: float = 0,
    *,
    epoch: int = 1,
    seq: int = 1,
    received: float | None = None,
    **attributes: Any,
) -> HaEntityState:
    stamped = received if received is not None else updated
    return HaEntityState(
        entity_id,
        state,
        attributes,
        at(updated),
        at(updated),
        f"ctx-{entity_id}-{updated:g}",
        epoch,
        seq,
        at(stamped),
        # Real revisions always carry the socket receipt (F22); the fixtures stamp it too.
        received_mono=float(stamped),
    )


def change(
    entity_id: str,
    new: HaEntityState | None,
    fired: float,
    *,
    epoch: int = 1,
    seq: int = 1,
    received: float | None = None,
) -> HaStateChange:
    return HaStateChange(
        entity_id, new, at(fired), epoch, seq, at(received if received is not None else fired)
    )


def profile(
    dev: Device,
    kinds: frozenset[CapabilityKind] | None = None,
    *,
    profile_id: str | None = None,
    revision: int = 1,
    scope: ProfileScope = ProfileScope.TEST,
    status: ProfileStatus = ProfileStatus.APPROVED,
    ha_version: str = HA_VERSION,
    firmware: str | None = None,
    mapping_version: str = MAPPING_VERSION,
) -> ReliabilityProfile:
    return ReliabilityProfile(
        profile_id=profile_id or f"p-{dev.id}",
        revision=revision,
        scope=scope,
        status=status,
        fingerprint=ProfileFingerprint(
            gateway_id=dev.gateway,
            entity_id=dev.external_ref,
            manufacturer=dev.manufacturer,
            model=dev.model,
            ha_version=ha_version,
            mapping_version=mapping_version,
            firmware=firmware,
        ),
        capabilities=kinds or frozenset(c.kind for c in dev.capabilities),
        approved_by="owner" if status is ProfileStatus.APPROVED else None,
        approved_on=T0.date() if status is ProfileStatus.APPROVED else None,
        qualification_ref="lab-run-1" if scope is ProfileScope.PILOT else None,
    )


def registry(*profiles: ReliabilityProfile, environment: str = "test") -> ProfileRegistry:
    return ProfileRegistry(profiles, environment=environment)
