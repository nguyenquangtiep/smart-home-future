"""S2-09 multi-gateway Home Assistant evidence (Level A).

Two real ``HomeAssistantGateway`` adapters, each connected to its own loopback ``MockHA`` server,
with its own home and its own synthetic token. The token is injected by the test only; the
production configuration still accepts one HA token reference (SettingsSecretResolver is not
changed). Both homes use the same external entity id, ``light.living``, because that is a valid
configuration: the gateway scope keeps the identities apart. No real Home Assistant or device.
"""

import asyncio
import random
from datetime import UTC, datetime

from ha_home import connection, device, home, profile, registry
from ha_mock import MockHA
from pydantic import SecretStr
from test_s2_08_ha_dispatch import FAST, Events, light_event, result, service_calls

from smarthome.control.commands import CommandStatus, Verification
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.models import DeviceType, Member
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.gateway.lifecycle import GatewayState

# The synthetic fixtures settle at DEGRADED until the first state sync; the existing builder
# accepts both states the same way.
SERVING = (GatewayState.READY, GatewayState.DEGRADED)
GW_A, GW_B = "ha-a", "ha-b"
HOME_A, HOME_B = "home-a", "home-b"
TOKEN_A = "synthetic-test-token-gateway-a"  # test-only, never a real credential
TOKEN_B = "synthetic-test-token-gateway-b"
DEV_A = device(
    "dev-a-light",
    "light.living",
    DeviceType.LIGHT,
    (caps.on_off(), caps.brightness()),
    gateway=GW_A,
    home_id=HOME_A,
)
DEV_B = device(
    "dev-b-light",
    "light.living",
    DeviceType.LIGHT,
    (caps.on_off(), caps.brightness()),
    gateway=GW_B,
    home_id=HOME_B,
)
DEVICES = [DEV_A, DEV_B]
PROFILES = registry(profile(DEV_A), profile(DEV_B))
OWNER_A = Actor(user_id="u-a", home_id=HOME_A, role=Role.OWNER, origin=Origin.UI)
OWNER_B = Actor(user_id="u-b", home_id=HOME_B, role=Role.OWNER, origin=Origin.UI)
OFF_A = CommandRequest(device_id=DEV_A.id, capability=K.ON_OFF, value=False)
OFF_B = CommandRequest(device_id=DEV_B.id, capability=K.ON_OFF, value=False)


def run(test) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


def gateway_for(mock: MockHA, gateway_id: str, home_id: str, dev, token: str):
    policy = EndpointPolicy(
        [f"{mock.host}:{mock.port}"], ("127.0.0.0/8",), allow_insecure_local=True, permissive=True
    )
    endpoint = policy.validate_url(f"http://{mock.host}:{mock.port}")
    conn = connection(gateway_id, home_id)
    devices = [dev]
    gateway = HomeAssistantGateway(
        conn,
        devices,
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(token),
        tls=None,
        timeouts=FAST,
        sink=HaMappingSink(conn, devices, profiles=PROFILES),
        reconnect=ReconnectPolicy(rng=random.Random(7)),
    )
    return gateway


def control_for(gateways: dict[str, HomeAssistantGateway]) -> tuple[ControlService, Events]:
    events = Events()
    control = ControlService(
        [home(HOME_A), home(HOME_B)],
        [
            Member(user_id="u-a", home_id=HOME_A, display_name="A", role=Role.OWNER),
            Member(user_id="u-b", home_id=HOME_B, display_name="B", role=Role.OWNER),
        ],
        DEVICES,
        gateways,
        event_sink=events,
        reliability_profiles=PROFILES.approved(DEVICES),
        dispatch_timeout_s=1.0,
        verify_timeout_s=1.0,
    )
    return control, events


async def until(predicate, seconds: float = 5.0) -> None:
    """Bounded wait on an observable state, not a fixed sleep."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("expected state was not reached in time")
        await asyncio.sleep(0.01)


async def wait_terminal(control: ControlService, record, seconds: float = 5.0):
    return await control.wait_until_terminal(record.id, seconds)


def ack_with(context_id: str):
    async def reply(mock: MockHA, ws, message) -> None:
        await ws.send(result(message, context_id=context_id))
        await mock.push(light_event(context_id, "off", datetime.now(UTC)))

    return reply


def test_each_command_is_routed_once_to_its_own_gateway_and_home() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN_A) as mock_a, MockHA(token=TOKEN_B) as mock_b:
            gw_a = gateway_for(mock_a, GW_A, HOME_A, DEV_A, TOKEN_A)
            gw_b = gateway_for(mock_b, GW_B, HOME_B, DEV_B, TOKEN_B)
            control, _ = control_for({GW_A: gw_a, GW_B: gw_b})
            await gw_a.start()
            await gw_b.start()
            assert await gw_a.wait_ready(5) in SERVING and await gw_b.wait_ready(5) in SERVING
            mock_a.on["call_service"] = ack_with("ctx-a-1")
            mock_b.on["call_service"] = ack_with("ctx-b-1")

            rec_a = await control.submit(OWNER_A, OFF_A)
            rec_b = await control.submit(OWNER_B, OFF_B)
            final_a = await wait_terminal(control, rec_a)
            final_b = await wait_terminal(control, rec_b)

            assert final_a.status is CommandStatus.SUCCEEDED
            assert final_b.status is CommandStatus.SUCCEEDED
            assert final_a.correlation_id == "ctx-a-1"
            assert final_b.correlation_id == "ctx-b-1"
            assert final_a.verification is Verification.CORRELATED
            # One transmission to each service; the identical entity id lives in separate scopes.
            calls_a, calls_b = service_calls(mock_a), service_calls(mock_b)
            assert len(calls_a) == 1 and len(calls_b) == 1
            assert calls_a[0]["target"] == calls_b[0]["target"] == {"entity_id": "light.living"}
            await gw_a.stop()
            await gw_b.stop()

    run(body)


def test_foreign_gateway_report_with_a_matching_context_never_verifies_a_command() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN_A) as mock_a, MockHA(token=TOKEN_B) as mock_b:
            gw_a = gateway_for(mock_a, GW_A, HOME_A, DEV_A, TOKEN_A)
            gw_b = gateway_for(mock_b, GW_B, HOME_B, DEV_B, TOKEN_B)
            control, _ = control_for({GW_A: gw_a, GW_B: gw_b})
            await gw_a.start()
            await gw_b.start()
            await gw_a.wait_ready(5)
            await gw_b.wait_ready(5)

            async def ack_only(mock: MockHA, ws, message) -> None:
                await ws.send(result(message, context_id="ctx-a-pending"))

            mock_a.on["call_service"] = ack_only
            rec_a = await control.submit(OWNER_A, OFF_A)
            # Wait until A's ACK has been recorded, then gateway B reports the same context id.
            await until(lambda: len(service_calls(mock_a)) == 1)
            await mock_b.push(light_event("ctx-a-pending", "off", datetime.now(UTC)))
            final_a = await wait_terminal(control, rec_a)

            assert final_a.status is CommandStatus.TIMED_OUT
            assert "NOT_VERIFIED" in [r.code for r in final_a.reasons]
            assert final_a.verification is None  # the foreign report verified nothing
            assert service_calls(mock_b) == []  # gateway B never received a service call
            await gw_a.stop()
            await gw_b.stop()

    run(body)


def test_disconnecting_gateway_a_leaves_gateway_b_serving_commands() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN_A) as mock_a, MockHA(token=TOKEN_B) as mock_b:
            gw_a = gateway_for(mock_a, GW_A, HOME_A, DEV_A, TOKEN_A)
            gw_b = gateway_for(mock_b, GW_B, HOME_B, DEV_B, TOKEN_B)
            control, _ = control_for({GW_A: gw_a, GW_B: gw_b})
            await gw_a.start()
            await gw_b.start()
            await gw_a.wait_ready(5)
            await gw_b.wait_ready(5)

            await mock_a.drop_all()
            await until(lambda: gw_a.lifecycle.state not in SERVING)
            assert gw_b.lifecycle.state in SERVING

            mock_b.on["call_service"] = ack_with("ctx-b-after-a-drop")
            rec_b = await control.submit(OWNER_B, OFF_B)
            final_b = await wait_terminal(control, rec_b)
            assert final_b.status is CommandStatus.SUCCEEDED
            assert len(service_calls(mock_b)) == 1
            assert service_calls(mock_a) == []  # gateway A was never asked to act
            await gw_a.stop()
            await gw_b.stop()

    run(body)


def test_pending_command_is_not_resent_after_gateway_a_reconnects() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN_A) as mock_a, MockHA(token=TOKEN_B) as mock_b:
            gw_a = gateway_for(mock_a, GW_A, HOME_A, DEV_A, TOKEN_A)
            gw_b = gateway_for(mock_b, GW_B, HOME_B, DEV_B, TOKEN_B)
            control, _ = control_for({GW_A: gw_a, GW_B: gw_b})
            await gw_a.start()
            await gw_b.start()
            await gw_a.wait_ready(5)
            await gw_b.wait_ready(5)

            async def ack_then_drop(mock: MockHA, ws, message) -> None:
                await ws.send(result(message, context_id="ctx-a-lost"))
                await mock.drop_all()  # the connection dies after the frame was transmitted

            mock_a.on["call_service"] = ack_then_drop
            rec_a = await control.submit(OWNER_A, OFF_A)
            final_a = await wait_terminal(control, rec_a)
            assert final_a.status is CommandStatus.TIMED_OUT
            assert "NOT_VERIFIED" in [r.code for r in final_a.reasons]

            await until(lambda: gw_a.lifecycle.state in SERVING)
            assert len(service_calls(mock_a)) == 1  # reconnection never resends
            assert gw_b.lifecycle.state in SERVING
            await gw_a.stop()
            await gw_b.stop()

    run(body)
