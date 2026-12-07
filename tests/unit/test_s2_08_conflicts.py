"""S2-08 F23: revision conflicts fail closed and connection loss invalidates at once.

Synthetic entities and test-scope profiles only. The sink reports into a real ControlService.
"""

import asyncio
from collections.abc import Awaitable, Callable

from ha_home import (
    DEVICES,
    GW,
    HA_VERSION,
    HOME,
    all_devices,
    at,
    change,
    connection,
    entity,
    home,
    members,
    profile,
    registry,
)

from smarthome.control.execution import ControlService
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.state import Connectivity, DisplayStatus
from smarthome.gateway.base import StateReport
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.protocol import HaSnapshot
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}
TRUSTED = registry(profile(LIGHT))
NOW = at(1000)


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


class FakeGateway:
    name = "home_assistant"

    def __init__(self) -> None:
        self.listeners = []

    def subscribe(self, listener) -> None:
        self.listeners.append(listener)

    async def emit(self, report: StateReport) -> None:
        for listener in self.listeners:
            await listener(report)


class Events:
    def capture(self, event) -> None:
        return None


def build(profiles: ProfileRegistry | None = None):
    devices = all_devices()
    gw = FakeGateway()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gw},
        clock=lambda: NOW,
        monotonic=lambda: 1.0,
        event_sink=Events(),
        reliability_profiles=(profiles or TRUSTED).approved(devices),
    )
    sink = HaMappingSink(connection(), devices, profiles=profiles or TRUSTED, emit=gw.emit)
    return control, sink


def light(state: str, updated: float, brightness: int | None = None, **extra):
    return entity("light.living", state, updated, brightness=brightness, **DIMMER, **extra)


def cap(control: ControlService, kind: K):
    return next(c for c in control.view(LIGHT).capabilities if c.kind is kind)


# ---- snapshot: equal-timestamp conflicting buffered revisions -------------------------------


def test_f23_equal_timestamp_buffered_conflict_never_yields_a_trusted_or_writable_mapping() -> None:
    async def body() -> None:
        control, sink = build()
        snapshot = HaSnapshot(
            1,
            {"light.living": light("off", 1)},
            1,
            at(10),
            100,
            ha_version=HA_VERSION,
            buffered=(
                change("light.living", light("on", 20, 128), 20, seq=2),
                change("light.living", light("off", 20, 0), 20, seq=3),  # same revision time
            ),
            received_mono=10.0,
            temperature_unit="°C",
        )
        await sink.apply_snapshot(snapshot)
        mapping = sink.mappings[LIGHT.id]
        assert mapping.values == {}
        assert mapping.descriptors == {}
        assert mapping.connectivity_detail == "REVISION_CONFLICT"
        assert sink.descriptor(LIGHT.id, K.ON_OFF) is None
        assert sink.degraded is True
        assert cap(control, K.ON_OFF).status is DisplayStatus.UNKNOWN

    run(body)


# ---- live: a conflict removes writable descriptors ------------------------------------------


def test_f23_live_conflict_removes_stale_writable_descriptors_and_fails_closed() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(
            HaSnapshot(
                1,
                {"light.living": light("off", 1)},
                1,
                at(10),
                100,
                ha_version=HA_VERSION,
                received_mono=10.0,
                temperature_unit="°C",
            )
        )
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert sink.descriptor(LIGHT.id, K.ON_OFF) is not None  # writable before the conflict
        await sink.apply_change(change("light.living", light("off", 20, 0), 20, seq=3))
        assert sink.descriptor(LIGHT.id, K.ON_OFF) is None
        assert sink.descriptor(LIGHT.id, K.BRIGHTNESS) is None
        assert sink.mappings[LIGHT.id].values == {}
        assert (LIGHT.id, K.ON_OFF) not in control._candidates
        assert cap(control, K.ON_OFF).status is DisplayStatus.UNKNOWN

    run(body)


def test_f23_newer_revision_resolves_a_live_conflict_through_normal_evidence() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(
            HaSnapshot(
                1,
                {"light.living": light("off", 1)},
                1,
                at(10),
                100,
                ha_version=HA_VERSION,
                received_mono=10.0,
                temperature_unit="°C",
            )
        )
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        await sink.apply_change(change("light.living", light("off", 20, 0), 20, seq=3))
        await sink.apply_change(change("light.living", light("off", 30, 0), 30, seq=4))
        assert sink.descriptor(LIGHT.id, K.ON_OFF) is not None
        assert cap(control, K.ON_OFF).value is False
        assert cap(control, K.ON_OFF).observed_at == at(30)

    run(body)


# ---- connection loss invalidates the epoch immediately --------------------------------------


def test_f23_gateway_loss_invalidates_candidates_and_generations_at_once() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(
            HaSnapshot(
                1,
                {"light.living": light("off", 1)},
                1,
                at(10),
                100,
                ha_version=HA_VERSION,
                received_mono=10.0,
                temperature_unit="°C",
            )
        )
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert (LIGHT.id, K.ON_OFF) in control._candidates
        generation = control._generations.get(LIGHT.id, 0)
        control.gateway_status_changed(GW, HOME, available=False)
        assert (LIGHT.id, K.ON_OFF) not in control._candidates
        assert control._generations[LIGHT.id] == generation + 1
        assert control.state.connectivity(LIGHT.id) is Connectivity.OFFLINE
        assert cap(control, K.ON_OFF).status is DisplayStatus.OFFLINE

    run(body)


def test_f23_reports_of_the_failed_epoch_cannot_restore_connectivity_or_trust() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(
            HaSnapshot(
                1,
                {"light.living": light("off", 1)},
                1,
                at(10),
                100,
                ha_version=HA_VERSION,
                received_mono=10.0,
                temperature_unit="°C",
            )
        )
        control.gateway_status_changed(GW, HOME, available=False)
        # A late value of the previous epoch (the sink ignores it, and so would ControlService).
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2, epoch=0))
        assert control.state.connectivity(LIGHT.id) is Connectivity.OFFLINE
        assert cap(control, K.ON_OFF).status is DisplayStatus.OFFLINE

    run(body)
