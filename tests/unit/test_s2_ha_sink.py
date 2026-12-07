"""S2-07 mapping sink → ControlService: freshness, provenance, trust, F2 and F3.

The sink reports straight into a real ControlService (memory store, fake clocks). No network,
no Home Assistant, synthetic entities and test-scope profiles only.
"""

import asyncio
import json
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

from smarthome.control.execution import ControlService
from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.evidence import EvidenceQuality as Q
from smarthome.domain.models import DeviceType
from smarthome.domain.state import Connectivity, DisplayStatus, Source
from smarthome.gateway.base import StateReport
from smarthome.gateway.ha.profiles import (
    MAPPING_VERSION,
    ObservedIdentity,
    ProfileError,
    ProfileRegistry,
    ProfileScope,
    ProfileStatus,
    load_profiles,
)
from smarthome.gateway.ha.protocol import HaSnapshot
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]
TEMP = DEVICES["sensor"]
SWITCH = DEVICES["switch"]
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}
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
    def __init__(self) -> None:
        self.events = []

    def capture(self, event) -> None:
        self.events.append(event)


def build(profiles: ProfileRegistry | None = None, devices=None):
    devices = devices or all_devices()
    gw = FakeGateway()
    events = Events()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gw},
        clock=lambda: NOW,
        monotonic=lambda: 1.0,
        event_sink=events,
        reliability_profiles=(profiles or ProfileRegistry.empty("test")).approved(devices),
    )
    sink = HaMappingSink(connection(), devices, profiles=profiles, emit=gw.emit)
    return control, sink, events


def snapshot(*entities, epoch: int = 1, received: float = 10, unit: str | None = "°C"):
    return HaSnapshot(
        epoch,
        {e.entity_id: e for e in entities},
        1,
        at(received),
        100,
        ha_version=HA_VERSION,
        temperature_unit=unit,
    )


def cap(control: ControlService, dev, kind):
    return next(c for c in control.view(dev).capabilities if c.kind is kind)


def light(state: str, updated: float, brightness: int | None = None, **extra):
    return entity("light.living", state, updated, brightness=brightness, **DIMMER, **extra)


def temp(value: str, updated: float, **extra):
    return entity(
        "sensor.temp",
        value,
        updated,
        device_class="temperature",
        unit_of_measurement="°C",
        **extra,
    )


TRUSTED = registry(profile(LIGHT), profile(TEMP), profile(SWITCH))


# ---- snapshot: connectivity, no fabricated observations ------------------------------------


def test_snapshot_restores_connectivity_and_marks_missing_entities_without_values() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(
            snapshot(light("on", 1, 128), temp("21.5", 1), entity("light.unconfigured", "on"))
        )
        assert control.state.connectivity(LIGHT.id) is Connectivity.ONLINE
        view = cap(control, LIGHT, K.ON_OFF)
        assert view.value is None and view.status is DisplayStatus.UNKNOWN  # not an observation
        assert control.state.connectivity(DEVICES["lock"].id) is Connectivity.OFFLINE  # missing
        assert sink.mappings[DEVICES["lock"].id].connectivity_detail == "ENTITY_MISSING"
        assert sink.degraded is True
        assert sink.ignored_unknown == 1 and "light.unconfigured" not in {
            d.external_ref for d in control.devices.values()
        }

    run(body)


def test_snapshot_with_all_configured_entities_is_not_degraded() -> None:
    async def body() -> None:
        devices = [LIGHT, TEMP]
        control, sink, _ = build(TRUSTED, devices)
        await sink.apply_snapshot(snapshot(light("off", 1), temp("21", 1)))
        assert sink.degraded is False

    run(body)


# ---- live changes: freshness and provenance -------------------------------------------------


def test_trusted_live_change_becomes_confirmed_with_provenance() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        on = cap(control, LIGHT, K.ON_OFF)
        assert (on.value, on.status, on.evidence) == (True, DisplayStatus.CONFIRMED, Q.REPORTED)
        assert on.observed_at == at(20)  # the HA revision time, not the backend receipt
        obs = control.state.observation(LIGHT.id, K.ON_OFF)
        assert obs is not None and obs.correlation_id == "ctx-light.living-20"
        assert control._profiles[(LIGHT.id, K.ON_OFF)] == f"p-{LIGHT.id}#1"
        assert cap(control, LIGHT, K.BRIGHTNESS).value == 50

    run(body)


def test_brightness_only_change_does_not_refresh_on_off() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        await sink.apply_change(change("light.living", light("on", 30, 255), 30, seq=3))
        assert cap(control, LIGHT, K.ON_OFF).observed_at == at(20)
        assert cap(control, LIGHT, K.BRIGHTNESS).observed_at == at(30)
        assert cap(control, LIGHT, K.BRIGHTNESS).value == 100

    run(body)


def test_battery_only_change_and_repeated_values_create_no_fresh_observation() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(temp("20", 1)))
        await sink.apply_change(change("sensor.temp", temp("21.5", 20), 20, seq=2))
        await sink.apply_change(change("sensor.temp", temp("21.5", 30, battery=80), 30, seq=3))
        await sink.apply_change(change("sensor.temp", temp("21.5", 40, battery=79), 40, seq=4))
        view = cap(control, TEMP, K.TEMPERATURE)
        assert view.value == 21.5 and view.observed_at == at(20)  # max_age is not extended
        # A duplicate revision (same last_updated, same content) changes nothing either.
        before = sink.reports_emitted
        await sink.apply_change(change("sensor.temp", temp("21.5", 40, battery=79), 40, seq=5))
        assert sink.reports_emitted == before

    run(body)


# ---- trust: default untrusted, assumed_state, fingerprints ---------------------------------


def test_without_profile_values_stay_untrusted_and_are_not_adopted() -> None:
    async def body() -> None:
        control, sink, _ = build(None)
        await sink.apply_snapshot(snapshot(light("off", 1), temp("20", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        view = cap(control, LIGHT, K.ON_OFF)
        assert view.value is None and view.status is DisplayStatus.UNKNOWN
        assert (view.evidence, view.quality_reason) == (Q.UNTRUSTED, "UNTRUSTED_REPORT")
        assert control.state.connectivity(TEMP.id) is Connectivity.ONLINE  # others untouched

    run(body)


@pytest.mark.parametrize(("flag", "trusted"), [(True, False), (False, True), (None, True)])
def test_assumed_state_blocks_trust_but_false_or_absent_needs_the_profile(flag, trusted) -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        extra = {} if flag is None else {"assumed_state": flag}
        await sink.apply_snapshot(snapshot(light("off", 1, **extra)))
        await sink.apply_change(change("light.living", light("on", 20, 128, **extra), 20, seq=2))
        view = cap(control, LIGHT, K.ON_OFF)
        if trusted:
            assert view.status is DisplayStatus.CONFIRMED
        else:
            assert view.status is DisplayStatus.UNKNOWN and view.quality_reason == "ASSUMED_REPORT"
            assert view.evidence is Q.ASSUMED

    run(body)
    if flag is not None:
        return

    async def no_profile() -> None:  # absent assumed_state alone never establishes trust
        control, sink, _ = build(None)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.UNKNOWN

    run(no_profile)


@pytest.mark.parametrize(
    "variant",
    [
        {"ha_version": "2025.1.0"},
        {"firmware": "1.2.3"},  # firmware is not observable today: never matches
        {"mapping_version": "s2-07.0"},
        {"status": ProfileStatus.EVIDENCE_REVIEW},
        {"status": ProfileStatus.INVALIDATED},
    ],
)
def test_mismatched_or_unapproved_profiles_do_not_grant_trust(variant) -> None:
    async def body() -> None:
        control, sink, _ = build(registry(profile(LIGHT, **variant)))
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.UNKNOWN

    run(body)


def test_profile_bound_to_configured_identity() -> None:
    other_model = device(
        "dev-light", "light.living", DeviceType.LIGHT, LIGHT.capabilities, model="M2"
    )
    reg = registry(profile(LIGHT))
    assert reg.approved([LIGHT]) and not reg.approved([other_model])
    assert reg.resolve(LIGHT, K.ON_OFF, ObservedIdentity(ha_version=HA_VERSION)) == (
        f"p-{LIGHT.id}#1"
    )
    assert reg.resolve(LIGHT, K.ON_OFF, ObservedIdentity(ha_version=None)) is None


def test_profile_scopes_do_not_leak_between_environments(tmp_path) -> None:
    with pytest.raises(ProfileError, match="scope test"):
        registry(profile(LIGHT), environment="production")
    with pytest.raises(ProfileError, match="scope lab"):
        registry(profile(LIGHT, scope=ProfileScope.LAB), environment="production")
    registry(profile(LIGHT, scope=ProfileScope.LAB), environment="staging")
    pilot = profile(LIGHT, scope=ProfileScope.PILOT)
    registry(pilot, environment="production")
    with pytest.raises(ProfileError, match="qualification_ref"):
        registry(pilot.model_copy(update={"qualification_ref": None}), environment="production")
    with pytest.raises(ProfileError, match="approved_by"):
        registry(profile(LIGHT).model_copy(update={"approved_by": None}))
    with pytest.raises(ProfileError, match="duplicate"):
        registry(profile(LIGHT), profile(LIGHT))
    with pytest.raises(ProfileError, match="two approved"):
        registry(profile(LIGHT), profile(LIGHT, profile_id="p-other"))
    # File loading: no file means no trust; a bad file refuses instead of being ignored.
    assert load_profiles(None, environment="production").profiles == ()
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"profiles": [json.loads(profile(LIGHT).model_dump_json())]}), "utf-8"
    )
    assert load_profiles(str(path), environment="test").profiles[0].identity == "p-dev-light#1"
    with pytest.raises(ProfileError):
        load_profiles(str(path), environment="production")  # a test profile in production
    path.write_text('{"profiles": [{"profile_id": "x"}]}', "utf-8")
    with pytest.raises(ProfileError, match="invalid profile field"):
        load_profiles(str(path), environment="test")
    assert MAPPING_VERSION == "s2-07.1"


# ---- F3: profile invalidation ---------------------------------------------------------------


def test_f3_removed_or_changed_profile_downgrades_displayed_trust_and_verification() -> None:
    async def body() -> None:
        control, sink, events = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.CONFIRMED
        generation = control._generations.get(LIGHT.id, 0)
        events.events.clear()
        revised = registry(profile(LIGHT, revision=2), profile(TEMP), profile(SWITCH))
        changed = control.set_reliability_profiles(revised.approved(all_devices()))
        assert changed == 1
        view = cap(control, LIGHT, K.ON_OFF)
        assert view.status is DisplayStatus.UNKNOWN and view.value is True  # last known kept
        assert control._generations[LIGHT.id] == generation + 1
        assert (LIGHT.id, K.ON_OFF) not in control._candidates
        published = [e for e in events.events if e.type == "device.view"]
        assert published and published[-1].data.device.id == LIGHT.id
        # A report still carrying the old revision is no longer trusted.
        await sink.apply_change(change("light.living", light("off", 30, None), 30, seq=3))
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.UNKNOWN
        # Removing every profile invalidates the remaining devices too.
        assert control.set_reliability_profiles({}) == 3

    run(body)


# ---- F2: connectivity independence ----------------------------------------------------------


def test_f2_unavailable_entity_is_offline_without_affecting_other_entities() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("on", 1, 128), temp("20", 1)))
        await sink.apply_change(
            change("light.living", entity("light.living", "unavailable", 20), 20, seq=2)
        )
        assert control.state.connectivity(LIGHT.id) is Connectivity.OFFLINE
        assert control.state.connectivity(TEMP.id) is Connectivity.ONLINE
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.OFFLINE
        await sink.apply_change(
            change("sensor.temp", entity("sensor.temp", "unknown", 21), 21, seq=3)
        )
        temp_view = cap(control, TEMP, K.TEMPERATURE)
        assert control.state.connectivity(TEMP.id) is Connectivity.UNKNOWN
        assert temp_view.value is None  # unknown is not zero

    run(body)


def test_f2_stale_value_report_never_sets_online_over_newer_offline() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("on", 1, 128)))
        offline = StateReport(
            device_id=LIGHT.id,
            connectivity=Connectivity.OFFLINE,
            connectivity_at=at(50),
            source=Source.REPORTED,
            observed_at=at(50),
            epoch=1,
        )
        await control.on_report(offline, gateway_id=GW)
        late_value = StateReport(
            device_id=LIGHT.id,
            values={K.ON_OFF: False},
            source=Source.REPORTED,
            observed_at=at(60),  # newer HA time...
            connectivity_at=at(40),  # ...but received before the offline statement
            evidence=Q.REPORTED,
            profile_revision=f"p-{LIGHT.id}#1",
            fresh=True,
            epoch=1,
        )
        await control.on_report(late_value, gateway_id=GW)
        assert control.state.connectivity(LIGHT.id) is Connectivity.OFFLINE
        assert control.state.connectivity_at(LIGHT.id) == at(50)

    run(body)


def test_f2_gateway_loss_then_reconnect_snapshot_restores_connectivity_not_observations() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 128), 20, seq=2))
        control.gateway_status_changed(GW, HOME, False)
        assert control.state.connectivity(LIGHT.id) is Connectivity.OFFLINE
        # Reconnect: epoch 2, the entity did not change (last_updated still 20).
        await sink.apply_snapshot(snapshot(light("on", 20, 128), epoch=2, received=1000))
        control.gateway_status_changed(GW, HOME, True)
        view = cap(control, LIGHT, K.ON_OFF)
        assert control.state.connectivity(LIGHT.id) is Connectivity.ONLINE
        assert view.observed_at == at(20)  # historical time kept, never "now"
        assert view.status is DisplayStatus.UNKNOWN  # epoch change: not re-confirmed
        # A genuinely new change after the reconnect is confirmed again.
        await sink.apply_change(
            change("light.living", light("off", 1001, None), 1001, epoch=2, seq=2, received=1001)
        )
        view = cap(control, LIGHT, K.ON_OFF)
        assert (view.value, view.status) == (False, DisplayStatus.CONFIRMED)

    run(body)


# ---- ledger rules through the sink ----------------------------------------------------------


def test_conflict_tombstone_and_old_epoch_through_the_sink() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("on", 1, 128), temp("20", 1)))
        # Same last_updated, different content: unverified, degraded, no value chosen.
        await sink.apply_change(change("light.living", light("off", 1), 1, seq=2))
        view = cap(control, LIGHT, K.ON_OFF)
        assert view.quality_reason == "INVALID_REPORT" and view.value is None
        assert sink.mappings[LIGHT.id].issues[K.ON_OFF].detail == "REVISION_CONFLICT"
        # Removal: offline; an older state cannot bring it back.
        await sink.apply_change(change("sensor.temp", None, 30, seq=3))
        assert control.state.connectivity(TEMP.id) is Connectivity.OFFLINE
        await sink.apply_change(change("sensor.temp", temp("25", 29), 29, seq=4))
        assert control.state.connectivity(TEMP.id) is Connectivity.OFFLINE
        assert sink.mappings[TEMP.id].connectivity_detail == "ENTITY_REMOVED"
        # A change of an old epoch never writes.
        before = sink.reports_emitted
        await sink.apply_change(change("sensor.temp", temp("26", 40), 40, epoch=0, seq=5))
        assert sink.reports_emitted == before

    run(body)


def test_invalid_capability_is_marked_without_hiding_independent_values() -> None:
    async def body() -> None:
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1)))
        await sink.apply_change(change("light.living", light("on", 20, 999), 20, seq=2))
        assert cap(control, LIGHT, K.ON_OFF).status is DisplayStatus.CONFIRMED
        bright = cap(control, LIGHT, K.BRIGHTNESS)
        assert bright.quality_reason == "INVALID_REPORT" and bright.value is None

    run(body)


# ---- isolation ------------------------------------------------------------------------------


def test_devices_of_other_gateways_or_homes_are_never_addressed() -> None:
    foreign = device("dev-x", "light.x", DeviceType.LIGHT, (caps.on_off(),), gateway="ha-other")
    other_home = device("dev-y", "light.y", DeviceType.LIGHT, (caps.on_off(),), home_id="h2")
    sink = HaMappingSink(connection(), [LIGHT, foreign, other_home])
    assert set(sink.devices_by_entity) == {"light.living"}
    duplicate = device("dev-dup", "light.living", DeviceType.LIGHT, (caps.on_off(),))
    with pytest.raises(ValueError):
        HaMappingSink(connection(), [LIGHT, duplicate])


def test_public_views_carry_no_raw_ha_metadata() -> None:
    async def body() -> None:
        control, sink, events = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("off", 1, secret_attribute="sk-raw")))
        await sink.apply_change(
            change("light.living", light("on", 20, 128, secret_attribute="sk-raw"), 20, seq=2)
        )
        dumped = json.dumps(
            [e.data.model_dump(mode="json") for e in events.events if e.type == "device.view"]
        )
        for leak in ("sk-raw", "supported_color_modes", "ctx-light", "light.living"):
            assert leak not in dumped
        view = control.public_device_view(LIGHT).model_dump_json()
        assert "ctx-" not in view and "attributes" not in view

    run(body)


# ---- command boundary -----------------------------------------------------------------------


def test_valid_descriptors_need_an_approved_profile_to_admit_a_command() -> None:
    async def body() -> None:
        from smarthome.gateway.ha.gateway import HomeAssistantGateway

        # A valid descriptor is only a prepared mapping (S2-08): without an approved profile the
        # capability is refused, while a profile approved for it admits it.
        control, sink, _ = build(ProfileRegistry.empty("test"))
        await sink.apply_snapshot(snapshot(light("on", 1, 128)))
        assert sink.descriptor(LIGHT.id, K.ON_OFF) is not None
        assert sink.admission_block(LIGHT, K.ON_OFF) == "PROFILE_NOT_APPROVED"
        assert HomeAssistantGateway.commands_enabled is True
        control, sink, _ = build(TRUSTED)
        await sink.apply_snapshot(snapshot(light("on", 1, 128)))
        assert sink.admission_block(LIGHT, K.ON_OFF) is None
        assert sink.admission_block(LIGHT, K.BRIGHTNESS) is None

    run(body)


def test_invalid_profiles_file_refuses_startup(tmp_path) -> None:
    from smarthome.bootstrap import StartupError, load_reliability_profiles
    from smarthome.core.config import Settings

    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"profiles": [json.loads(profile(LIGHT).model_dump_json())]}), "utf-8"
    )
    with pytest.raises(StartupError, match="reliability profiles"):
        load_reliability_profiles(
            Settings(environment="local", ha_profiles_file=str(path), _env_file=None)
        )
    loaded = load_reliability_profiles(
        Settings(environment="test", ha_profiles_file=str(path), _env_file=None)
    )
    assert loaded.approved([LIGHT])
    assert (
        load_reliability_profiles(
            Settings(environment="test", ha_profiles_file="  ", _env_file=None)
        ).profiles
        == ()
    )
