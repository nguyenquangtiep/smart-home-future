"""S2-08 F21: trust changes must be evaluated on every accepted revision, not only on value changes.

The sink reports into a real ControlService (memory store, fake clock). Synthetic entities and
test-scope profiles only; no network and no Home Assistant.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
from ha_home import (
    DEVICES,
    GW,
    HA_VERSION,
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
from smarthome.domain.evidence import EvidenceQuality as Q
from smarthome.domain.state import DisplayStatus
from smarthome.gateway.base import StateReport
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.protocol import HaSnapshot
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]
NOW = at(1000)
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}
TRUSTED = registry(profile(LIGHT))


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
    def __init__(self) -> None:
        self.events = []

    def capture(self, event) -> None:
        self.events.append(event)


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


def snapshot(*entities):
    return HaSnapshot(1, {e.entity_id: e for e in entities}, 1, at(10), 100, ha_version=HA_VERSION)


def cap(control: ControlService, kind: K):
    return next(c for c in control.view(LIGHT).capabilities if c.kind is kind)


def light(state: str, updated: float, brightness: int | None = None, **extra):
    return entity("light.living", state, updated, brightness=brightness, **DIMMER, **extra)


@pytest.mark.parametrize("flag", [True, "garbage"])
def test_f21_assumed_flip_with_unchanged_value_downgrades_the_displayed_evidence(flag) -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert cap(control, K.ON_OFF).status is DisplayStatus.CONFIRMED
        assert (LIGHT.id, K.ON_OFF) in control._candidates

        # Same on/off value, same brightness; only the trust metadata changes.
        await sink.apply_change(
            change("light.living", light("on", 30, 128, assumed_state=flag), 30, seq=3)
        )
        view = cap(control, K.ON_OFF)
        assert view.status is DisplayStatus.UNKNOWN
        assert view.evidence is Q.ASSUMED
        assert view.observed_at == at(20)  # trust metadata never refreshes observation time
        assert (LIGHT.id, K.ON_OFF) not in control._candidates

    run(body)


def test_f21_assumed_to_reported_with_unchanged_value_does_not_restore_trust() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        await sink.apply_change(
            change("light.living", light("on", 30, 128, assumed_state=True), 30, seq=3)
        )
        await sink.apply_change(
            change("light.living", light("on", 40, 128, assumed_state=False), 40, seq=4)
        )
        view = cap(control, K.ON_OFF)
        assert view.status is DisplayStatus.UNKNOWN  # no new qualified evidence
        assert view.observed_at == at(20)
        # A genuinely new value is new qualified evidence and restores trust.
        await sink.apply_change(change("light.living", light("off", 50, 0), 50, seq=5))
        view = cap(control, K.ON_OFF)
        assert (view.status, view.value, view.observed_at) == (
            DisplayStatus.CONFIRMED,
            False,
            at(50),
        )

    run(body)


def test_f21_removed_profile_with_unchanged_value_never_restores_trust() -> None:
    async def body() -> None:
        control, sink = build()
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert control.set_reliability_profiles({}) >= 1
        assert cap(control, K.ON_OFF).status is DisplayStatus.UNKNOWN
        await sink.apply_change(change("light.living", light("on", 30, 128), 30, seq=3))
        view = cap(control, K.ON_OFF)
        assert view.status is DisplayStatus.UNKNOWN
        assert view.observed_at == at(20)

    run(body)


def test_f21_profile_absent_in_sink_keeps_repeated_live_values_untrusted() -> None:
    async def body() -> None:
        control, sink = build(ProfileRegistry.empty("test"))
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        await sink.apply_change(change("light.living", light("on", 30, 128), 30, seq=3))
        view = cap(control, K.ON_OFF)
        assert view.status is DisplayStatus.UNKNOWN
        assert view.value is None
        assert (LIGHT.id, K.ON_OFF) not in control._candidates

    run(body)


def test_f21_downgrade_reports_carry_no_values_connectivity_or_correlation() -> None:
    async def body() -> None:
        control, sink = build()
        emitted: list[StateReport] = []

        async def capture(report: StateReport) -> None:
            emitted.append(report)

        sink.bind(capture)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        emitted.clear()
        await sink.apply_change(
            change("light.living", light("on", 30, 128, assumed_state=True), 30, seq=3)
        )
        downgrades = [r for r in emitted if r.unverified]
        assert downgrades, "trust loss must be reported"
        for report in downgrades:
            assert report.values == {}
            assert report.connectivity is None  # trust metadata never implies connectivity
            assert report.correlation_id is None

    run(body)
