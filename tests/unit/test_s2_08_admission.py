"""S2-08 F24: capability-specific admission for Home Assistant commands.

Each refusal below must happen before any service frame is written. Synthetic devices, test-scope
profiles and in-memory stores only.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
from ha_home import (
    DEVICES,
    GW,
    HA_VERSION,
    HOME,
    all_devices,
    at,
    change,
    connection,
    device,
    entity,
    home,
    members,
    profile,
    registry,
)

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService, StoreUnavailableError
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.models import DeviceType
from smarthome.domain.state import Connectivity
from smarthome.gateway.base import GatewayError
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.protocol import HaSnapshot
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.persistence.memory import MemoryCommandStore

LIGHT = DEVICES["light"]
LOCK = DEVICES["lock"]
TEMP = DEVICES["sensor"]
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
MEMBER = Actor(user_id="u-member", home_id=HOME, role=Role.MEMBER, origin=Origin.UI)
TRUSTED = registry(profile(LIGHT), profile(LOCK), profile(TEMP))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


class FakeGateway:
    """Synthetic HA-style gateway: admission is delegated to the real mapping sink, and every
    frame it would write is recorded in ``sent``."""

    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def __init__(self, sink=None) -> None:
        self.listeners = []
        self.sent = []
        self.sink = sink

    def subscribe(self, listener) -> None:
        self.listeners.append(listener)

    def admission_block(self, device, kind):
        return self.sink.admission_block(device, kind) if self.sink else "NOT_MAPPED"

    async def send(self, device, kind, value, correlation_id):
        self.sent.append((device.id, kind, value))
        return None


def build(profiles: ProfileRegistry = TRUSTED, store=None, gateway=None):
    devices = all_devices()
    sink = HaMappingSink(connection(), devices, profiles=profiles)
    gw = gateway or FakeGateway(sink)
    if gateway is not None and getattr(gw, "sink", None) is None:
        gw.sink = sink
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gw},
        store=store,
        clock=lambda: at(1000),
        monotonic=lambda: 1.0,
        reliability_profiles=profiles.approved(devices),
    )
    return control, sink, gw


def snapshot(*entities, buffered=()):
    return HaSnapshot(
        1,
        {e.entity_id: e for e in entities},
        1,
        at(10),
        100,
        ha_version=HA_VERSION,
        buffered=tuple(buffered),
        received_mono=10.0,
        temperature_unit="°C",
    )


def light(state: str, updated: float, brightness: int | None = 128, **extra):
    return entity("light.living", state, updated, brightness=brightness, **DIMMER, **extra)


def lock(state: str, **extra):
    return entity("lock.front", state, 1, **extra)


# ---- the sink's qualification of one capability ---------------------------------------------


@pytest.mark.parametrize(
    ("device_under_test", "expected"),
    [
        (
            device("dev-x", "light.living", DeviceType.LIGHT, LIGHT.capabilities, gateway="other"),
            "DEVICE_NOT_CONFIGURED",
        ),
        (
            device("dev-x", "light.living", DeviceType.LIGHT, LIGHT.capabilities, home_id="other"),
            "DEVICE_NOT_CONFIGURED",
        ),
        (
            device("dev-x", "light.other", DeviceType.LIGHT, LIGHT.capabilities),
            "DEVICE_NOT_CONFIGURED",
        ),
    ],
    ids=["wrong-gateway", "wrong-home", "unconfigured-entity"],
)
def test_wrong_gateway_home_or_entity_is_never_admitted(device_under_test, expected) -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(light("on", 1)))
        assert sink.admission_block(device_under_test, K.ON_OFF) == expected

    run(body)


def test_trusted_configured_light_is_admitted_for_each_writable_capability() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(light("on", 1)))
        assert sink.admission_block(LIGHT, K.ON_OFF) is None
        assert sink.admission_block(LIGHT, K.BRIGHTNESS) is None

    run(body)


def test_read_only_sensor_is_never_admitted_for_commands() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(
            snapshot(
                entity("sensor.temp", "21", 1, device_class="temperature", unit_of_measurement="°C")
            )
        )
        assert sink.admission_block(TEMP, K.TEMPERATURE) == "NO_SERVICE_MAPPING"

    run(body)


def test_disabled_feature_has_no_descriptor_and_is_not_admitted() -> None:
    async def body() -> None:
        _, sink, _ = build()
        # No color modes: brightness is not supported by this entity.
        await sink.apply_snapshot(snapshot(entity("light.living", "on", 1, brightness=None)))
        assert sink.descriptor(LIGHT.id, K.BRIGHTNESS) is None
        assert sink.admission_block(LIGHT, K.BRIGHTNESS) is not None

    run(body)


def test_assumed_state_blocks_every_capability_of_the_entity() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(light("on", 1)))
        await sink.apply_change(
            change("light.living", light("on", 20, 128, assumed_state=True), 20, seq=2)
        )
        assert sink.admission_block(LIGHT, K.ON_OFF) == "ASSUMED_STATE"
        assert sink.admission_block(LIGHT, K.BRIGHTNESS) == "ASSUMED_STATE"

    run(body)


def test_conflicted_revision_blocks_admission_and_descriptors() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(
            snapshot(
                light("off", 1, 0),
                buffered=(
                    change("light.living", light("on", 20, 128), 20, seq=2),
                    change("light.living", light("off", 20, 0), 20, seq=3),
                ),
            )
        )
        assert sink.admission_block(LIGHT, K.ON_OFF) == "STATE_CONFLICTED"

    run(body)


def test_code_gated_lock_is_refused_because_no_pin_is_ever_sent() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(lock("locked", code_format="number")))
        assert sink.admission_block(LOCK, K.LOCK) == "CODE_REQUIRED"

    run(body)


def test_plain_lock_is_admitted_only_with_an_approved_profile() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(lock("locked")))
        assert sink.admission_block(LOCK, K.LOCK) is None
        _, unapproved, _ = build(ProfileRegistry.empty("test"))
        await unapproved.apply_snapshot(snapshot(lock("locked")))
        assert unapproved.admission_block(LOCK, K.LOCK) == "PROFILE_NOT_APPROVED"

    run(body)


def test_profile_for_one_capability_does_not_qualify_another() -> None:
    async def body() -> None:
        only_on_off = registry(profile(LIGHT, kinds=frozenset({K.ON_OFF})))
        _, sink, _ = build(only_on_off)
        await sink.apply_snapshot(snapshot(light("on", 1)))
        assert sink.admission_block(LIGHT, K.ON_OFF) is None
        assert sink.admission_block(LIGHT, K.BRIGHTNESS) == "PROFILE_NOT_APPROVED"

    run(body)


def test_profile_with_a_different_ha_version_refuses_admission() -> None:
    async def body() -> None:
        stale = registry(profile(LIGHT, ha_version="2025.1.0"))
        _, sink, _ = build(stale)
        await sink.apply_snapshot(snapshot(light("on", 1)))
        assert sink.admission_block(LIGHT, K.ON_OFF) == "PROFILE_NOT_APPROVED"

    run(body)


# ---- ControlService: admission is evaluated before any transmission --------------------------


def request(kind: K, value) -> CommandRequest:
    return CommandRequest(device_id=LIGHT.id, capability=kind, value=value)


def test_unqualified_capability_is_rejected_by_control_service_without_a_frame() -> None:
    async def body() -> None:
        control, sink, gateway = build(ProfileRegistry.empty("test"))
        await sink.apply_snapshot(snapshot(light("on", 1)))
        record = await control.submit(OWNER, request(K.ON_OFF, False))
        assert record.status is CommandStatus.REJECTED
        assert [r.code for r in record.reasons] == ["PROFILE_NOT_APPROVED"]
        assert gateway.sent == []

    run(body)


def test_read_only_capability_is_rejected_before_the_gateway() -> None:
    async def body() -> None:
        control, _, gateway = build()
        record = await control.submit(
            OWNER, CommandRequest(device_id=TEMP.id, capability=K.TEMPERATURE, value=21)
        )
        assert record.status is CommandStatus.REJECTED
        assert gateway.sent == []

    run(body)


def test_sensitive_command_from_a_member_waits_for_the_owner_and_sends_nothing() -> None:
    async def body() -> None:
        control, sink, gateway = build()
        await sink.apply_snapshot(snapshot(lock("locked")))
        # Unlocking is sensitive: the member's request waits for an owner decision (policy), and
        # no frame is written before that decision.
        record = await control.submit(
            MEMBER, CommandRequest(device_id=LOCK.id, capability=K.LOCK, value="unlocked")
        )
        assert record.status is CommandStatus.AWAITING_CONFIRMATION
        assert gateway.sent == []

    run(body)

    run(body)


def test_persistence_failure_before_transmission_sends_nothing() -> None:
    class FailingStore(MemoryCommandStore):
        async def save(self, record, expected=None):
            if record.status is CommandStatus.DISPATCHING:
                raise OSError("disk full")
            await super().save(record, expected)

    async def body() -> None:
        control, sink, gateway = build(store=FailingStore())
        await sink.apply_snapshot(snapshot(light("on", 1)))
        with pytest.raises(StoreUnavailableError):
            await control.submit(OWNER, request(K.ON_OFF, False))
        assert gateway.sent == []  # the in-flight row was not durable: nothing left the process

    run(body)


def test_gateway_error_before_transmission_is_a_failure_without_evidence() -> None:
    class Refusing(FakeGateway):
        async def send(self, device, kind, value, correlation_id):
            raise GatewayError("HA_NOT_READY")

    async def body() -> None:
        control, sink, _ = build(gateway=Refusing())
        await sink.apply_snapshot(snapshot(light("on", 1)))
        record = await control.submit(OWNER, request(K.ON_OFF, False))
        assert record.status is CommandStatus.FAILED
        assert [r.code for r in record.reasons] == ["GATEWAY_ERROR"]
        assert record.reasons[0].message == "HA_NOT_READY"

    run(body)


def test_connectivity_must_be_online_for_admission() -> None:
    async def body() -> None:
        _, sink, _ = build()
        await sink.apply_snapshot(snapshot(entity("light.living", "unavailable", 1)))
        assert sink.mappings[LIGHT.id].connectivity is Connectivity.OFFLINE
        assert sink.admission_block(LIGHT, K.ON_OFF) == "ENTITY_NOT_ONLINE"

    run(body)
