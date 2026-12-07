"""S2-07 Level A end to end: mock HA socket → protocol client → mapping sink → ControlService.

Real loopback sockets against the isolated mock server, synthetic entities, a test-scope
reliability profile, a real ControlService with a memory store. Not Level B (no real HA) and
not Level C (no device). Commands stay disabled throughout.
"""

import asyncio
import json
import random
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from ha_home import DEVICES, GW, all_devices, connection, home, members, profile, registry
from ha_mock import SENTINEL_TOKEN, MockHA, entity, state_changed
from pydantic import SecretStr

from smarthome.control.execution import ControlService
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.state import Connectivity, DisplayStatus
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import HaTimeouts, HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.protocol import HaSnapshot, HaStateChange
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.gateway.lifecycle import GatewayState

S = GatewayState
LIGHT = DEVICES["light"]
TEMP = DEVICES["sensor"]
LOCK = DEVICES["lock"]
AC = DEVICES["climate"]
FAST = HaTimeouts(connect_s=2, auth_step_s=1, sync_s=2, service_s=1, heartbeat_s=30, pong_s=1)
DIMMER = {"supported_color_modes": ["brightness"], "color_mode": "brightness"}
OLD = "2026-12-01T08:00:00+00:00"


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


def now_iso(offset_s: float = 0.0) -> str:
    return (datetime.now(UTC) + timedelta(seconds=offset_s)).isoformat()


class Events:
    def __init__(self) -> None:
        self.events: list[Any] = []

    def capture(self, event: Any) -> None:
        self.events.append(event)


def build(mock: MockHA, devices, profiles=None, sink_cls=HaMappingSink):
    policy = EndpointPolicy(
        [f"{mock.host}:{mock.port}"], ("127.0.0.0/8",), allow_insecure_local=True, permissive=True
    )
    endpoint = policy.validate_url(f"http://{mock.host}:{mock.port}")
    conn = connection()
    sink = sink_cls(conn, devices, profiles=profiles)
    gateway = HomeAssistantGateway(
        conn,
        devices,
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(SENTINEL_TOKEN),
        tls=None,
        timeouts=FAST,
        sink=sink,
        reconnect=ReconnectPolicy(rng=random.Random(7)),
    )
    events = Events()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gateway},
        event_sink=events,
        reliability_profiles=(profiles.approved(devices) if profiles else {}),
    )
    return gateway, sink, control, events


async def wait_for(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not predicate():
        if loop.time() > end:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.01)


def cap(control: ControlService, dev, kind):
    return next(c for c in control.view(dev).capabilities if c.kind is kind)


def test_live_change_reaches_control_service_as_a_trusted_observation() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.states = [
                entity("light.living", "off", OLD, **DIMMER),
                entity(
                    "sensor.temp", "20", OLD, device_class="temperature", unit_of_measurement="°C"
                ),
            ]
            gw, sink, control, events = build(
                mock, [LIGHT, TEMP], registry(profile(LIGHT), profile(TEMP))
            )
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            assert control.state.connectivity(LIGHT.id) is Connectivity.ONLINE
            assert cap(control, LIGHT, K.ON_OFF).value is None  # snapshot: no observation
            # Strictly after the epoch invalidation (snapshot receipt time): ControlService
            # deliberately drops values observed at or before it, and the Windows clock can
            # return the same instant for both.
            updated = now_iso(1)
            await mock.push(
                lambda sub: state_changed(
                    sub,
                    "light.living",
                    entity("light.living", "on", updated, brightness=255, **DIMMER),
                    updated,
                )
            )
            await wait_for(lambda: cap(control, LIGHT, K.ON_OFF).value is True)
            view = cap(control, LIGHT, K.ON_OFF)
            assert view.status is DisplayStatus.CONFIRMED
            assert cap(control, LIGHT, K.BRIGHTNESS).value == 100
            published = [e for e in events.events if e.type == "device.view"]
            assert any(
                e.data.device.id == LIGHT.id
                and any(c.kind is K.ON_OFF and c.value is True for c in e.data.device.capabilities)
                for e in published
            )
            dumped = json.dumps([e.data.model_dump(mode="json") for e in published])
            assert "supported_color_modes" not in dumped and "ctx-" not in dumped
            assert gw.commands_enabled is True  # admission per capability decides (S2-08)
            assert gw.admission_block(LIGHT, K.ON_OFF) is None  # approved profile, trusted state
            await gw.stop()

    run(body)


def test_missing_configured_entity_is_degraded_until_it_appears() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.states = [entity("light.living", "on", OLD, brightness=10, **DIMMER)]
            gw, sink, control, _ = build(mock, [LIGHT, LOCK])
            await gw.start()
            assert await gw.wait_ready(5) is S.DEGRADED  # synchronized, one entity missing
            assert control.state.connectivity(LOCK.id) is Connectivity.OFFLINE
            assert control.state.connectivity(LIGHT.id) is Connectivity.ONLINE
            updated = now_iso()
            await mock.push(
                lambda sub: state_changed(
                    sub, "lock.front", entity("lock.front", "locked", updated), updated
                )
            )
            await wait_for(lambda: gw.lifecycle.state is S.READY)
            assert control.state.connectivity(LOCK.id) is Connectivity.ONLINE
            await gw.stop()

    run(body)


def test_snapshot_receipt_orders_before_events_received_after_it() -> None:
    seen: dict[str, Any] = {"changes": []}

    class Recording(HaMappingSink):
        async def apply_snapshot(self, snapshot: HaSnapshot) -> None:
            seen["snapshot"] = snapshot
            await super().apply_snapshot(snapshot)

        async def apply_change(self, change: HaStateChange) -> None:
            seen["changes"].append(change)
            await super().apply_change(change)

    async def body() -> None:
        async with MockHA() as mock:
            mock.states = [entity("light.living", "on", OLD, brightness=10, **DIMMER)]
            for n in range(3):
                mock.events_after_snapshot.append(
                    lambda sub, n=n: state_changed(
                        sub,
                        "light.living",
                        entity("light.living", "on", now_iso(n), brightness=20 + n, **DIMMER),
                        now_iso(n),
                    )
                )
            gw, _, _, _ = build(mock, [LIGHT], sink_cls=Recording)
            await gw.start()
            assert await gw.wait_ready(5) in (S.READY, S.DEGRADED)
            await wait_for(lambda: len(seen["changes"]) + len(seen["snapshot"].buffered) >= 3)
            snapshot = seen["snapshot"]
            later = list(snapshot.buffered) + seen["changes"]
            assert all(c.received_seq > snapshot.received_seq for c in later)
            assert all(c.received_at >= snapshot.received_at for c in later)
            assert snapshot.received_mono is not None
            await gw.stop()

    run(body)


def test_climate_uses_the_unit_system_from_get_config() -> None:
    async def body() -> None:
        climate = dict(
            hvac_modes=["off", "cool"],
            supported_features=1,
            min_temp=61,
            max_temp=86,
            target_temp_step=0.5,
            temperature=75.2,
            current_temperature=68,
        )
        for unit, expected in (("°F", 24.0), (None, None)):
            async with MockHA() as mock:
                mock.temperature_unit = unit
                mock.states = [entity("climate.ac", "cool", OLD, **climate)]
                gw, sink, _, _ = build(mock, [AC])
                await gw.start()
                await gw.wait_ready(5)
                mapping = sink.mappings[AC.id]
                if expected is None:
                    assert mapping.issues[K.TARGET_TEMPERATURE].detail == "UNIT_UNKNOWN"
                else:
                    assert mapping.values[K.TARGET_TEMPERATURE] == expected
                    assert mapping.values[K.TEMPERATURE] == 20.0
                await gw.stop()

    run(body)


def test_all_eight_domains_map_from_one_snapshot() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.states = [
                entity("light.living", "on", OLD, brightness=128, **DIMMER),
                entity("switch.heater", "off", OLD),
                entity("cover.curtain", "open", OLD, current_position=70, supported_features=15),
                entity(
                    "climate.ac",
                    "cool",
                    OLD,
                    hvac_modes=["off", "cool"],
                    supported_features=1,
                    temperature=24,
                    current_temperature=27,
                    min_temp=16,
                    max_temp=30,
                ),
                entity("media_player.tv", "playing", OLD, supported_features=384),
                entity(
                    "sensor.temp", "21.5", OLD, device_class="temperature", unit_of_measurement="°C"
                ),
                entity("sensor.power", "1.5", OLD, device_class="power", unit_of_measurement="kW"),
                entity(
                    "sensor.humidity", "60", OLD, device_class="humidity", unit_of_measurement="%"
                ),
                entity("binary_sensor.motion", "on", OLD, device_class="motion"),
                entity("lock.front", "locked", OLD),
            ]
            gw, sink, _, _ = build(mock, all_devices())
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            values = {d: sink.mappings[d].values for d in sink.mappings}
            assert values[DEVICES["cover"].id] == {K.POSITION: 70}
            assert values[DEVICES["power"].id] == {K.POWER: 1500.0}
            assert values[DEVICES["media_player"].id] == {K.ON_OFF: True}
            assert values[DEVICES["binary_sensor"].id] == {K.OCCUPANCY: True}
            assert values[DEVICES["lock"].id] == {K.LOCK: "locked"}
            assert all(not m.issues for m in sink.mappings.values())
            await gw.stop()

    run(body)
