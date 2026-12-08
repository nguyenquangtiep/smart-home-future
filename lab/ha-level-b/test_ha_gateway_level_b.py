"""S2-10 Level B: the real HomeAssistantGateway against a pinned Home Assistant over WSS.

Opt-in only (SMARTHOME_LAB_OPT_IN=1). When opted in, a missing prerequisite fails the run instead of
skipping. The endpoint policy is the production class: the allowlisted host and network, and TLS
verification with the lab CA. Only one demo light is commanded. MockHA is not used.
"""

import asyncio
import json
import os
import random
import ssl
import time
import uuid

import pytest
from ha_home import connection, device, profile, registry
from pydantic import SecretStr

from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import DeviceType
from smarthome.domain.state import Connectivity
from smarthome.gateway.base import GatewayError, StateReport
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import HaTimeouts, HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.profiles import ProfileScope
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.gateway.lifecycle import GatewayState

OPT_IN = os.environ.get("SMARTHOME_LAB_OPT_IN") == "1"
CA_FILE = os.environ.get("SMARTHOME_HA_CA_FILE", "")
TOKEN = os.environ.get("SMARTHOME_HA_TOKEN", "")
# The lab profile must name the version the lab really runs, or trust is refused on the live HA.
LAB_HA_VERSION = os.environ.get("SMARTHOME_LAB_HA_VERSION", "2026.12.0")
LAB_HOST = "ha.lab.test"
LAB_URL = f"https://{LAB_HOST}"
LAB_NETWORK = "172.31.250.0/24"
LAB_WSS = f"wss://{LAB_HOST}/api/websocket"
TIMEOUTS = HaTimeouts(
    connect_s=30.0, auth_step_s=15.0, sync_s=60.0, service_s=15.0, heartbeat_s=30.0
)

if not OPT_IN:
    pytest.skip("Level B lab not opted in (SMARTHOME_LAB_OPT_IN=1)", allow_module_level=True)
for name, value in (("SMARTHOME_HA_CA_FILE", CA_FILE), ("SMARTHOME_HA_TOKEN", TOKEN)):
    if not value:
        raise RuntimeError(
            f"Level B lab opted in but {name} is missing: the run must fail, not skip"
        )


async def _discover_demo_light() -> tuple[str, str]:
    """Read the live entity list once: a light this HA really exposes, and its current state."""
    from websockets.asyncio.client import connect

    context = ssl.create_default_context(cafile=CA_FILE)
    connection_ws = await connect(LAB_WSS, ssl=context, max_size=2**22, open_timeout=30)
    try:
        json.loads(await connection_ws.recv())
        await connection_ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
        assert json.loads(await connection_ws.recv())["type"] == "auth_ok"
        await connection_ws.send(json.dumps({"id": 1, "type": "get_states"}))
        states = json.loads(await connection_ws.recv())["result"]
    finally:
        await connection_ws.close()
    lights = sorted(
        (state["entity_id"], state["state"])
        for state in states
        if state["entity_id"].startswith("light.")
    )
    assert lights, "no demo light is exposed by the laboratory Home Assistant"
    return lights[0]


async def _command_probe() -> dict[str, str]:
    """Send each command the gateway uses, as the non-admin account, and record its reply type.

    HA's log line for a refused message does not name the request, so the refused command is
    identified here by its reply. Permissions are read, never changed.
    """
    from websockets.asyncio.client import connect

    context = ssl.create_default_context(cafile=CA_FILE)
    socket = await connect(LAB_WSS, ssl=context, max_size=2**22, open_timeout=30)
    replies: dict[str, str] = {}
    try:
        json.loads(await socket.recv())
        await socket.send(json.dumps({"type": "auth", "access_token": TOKEN}))
        assert json.loads(await socket.recv())["type"] == "auth_ok"
        commands = {
            "get_config": {"type": "get_config"},
            "ping": {"type": "ping"},
            "get_states": {"type": "get_states"},
            "subscribe_state_changed": {"type": "subscribe_events", "event_type": "state_changed"},
        }
        for number, (name, body) in enumerate(commands.items(), start=1):
            await socket.send(json.dumps({"id": number, **body}))
            while True:
                reply = json.loads(await socket.recv())
                if reply.get("id") == number or reply.get("type") == "pong":
                    break
            replies[name] = (
                reply["type"]
                if reply.get("type") == "pong"
                else (
                    "result-success" if reply.get("success") else f"error:{reply['error']['code']}"
                )
            )
    finally:
        await socket.close()
    return replies


def test_non_admin_command_replies_identify_the_refused_command() -> None:
    """The gateway's commands must succeed for the non-admin account. The refused one is named."""
    replies = asyncio.run(asyncio.wait_for(_command_probe(), 120))
    expected = {
        "get_config": "result-success",
        "ping": "pong",
        "get_states": "result-success",
        "subscribe_state_changed": "result-success",
    }
    refused = {name: reply for name, reply in replies.items() if reply != expected[name]}
    assert not refused, (
        f"non-admin command replies differ from the gateway's expectation: {refused}"
    )


def _build_gateway(entity_id: str, reports: list) -> tuple[HomeAssistantGateway, object]:
    policy = EndpointPolicy([f"{LAB_HOST}:443"], [LAB_NETWORK], ca_file=CA_FILE)
    endpoint = policy.validate_url(LAB_URL)
    conn = connection()
    light = device("dev-lab-light", entity_id, DeviceType.LIGHT, (caps.on_off(),))
    # Synthetic LAB-scope profile for the real pinned version (not a pilot approval).
    lab_profile = profile(light, scope=ProfileScope.LAB, ha_version=LAB_HA_VERSION)
    sink = HaMappingSink(conn, [light], profiles=registry(lab_profile))

    gateway = HomeAssistantGateway(
        conn,
        [light],
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(TOKEN),
        # Same as the production factory (gateway/factory.py) for a TLS endpoint.
        tls=policy.tls_context(),
        timeouts=TIMEOUTS,
        sink=sink,
        reconnect=ReconnectPolicy(rng=random.Random(7)),
    )

    # The gateway binds its own emit path to the sink; reports reach listeners only via subscribe().
    async def collect(report: StateReport) -> None:
        reports.append(report)

    gateway.subscribe(collect)
    return gateway, light


async def _wait_for(predicate, timeout_s: float = 30.0, interval_s: float = 0.5) -> list:
    deadline = time.monotonic() + timeout_s
    while True:
        found = predicate()
        if found:
            return found
        if time.monotonic() >= deadline:
            return []
        await asyncio.sleep(interval_s)


async def _gateway_flow() -> None:
    entity_id, current = await _discover_demo_light()
    # HA fires no state_changed for a same-value command, so command the opposite state.
    assert current in ("on", "off"), f"demo light has no usable state: {current}"
    target = current == "off"
    reports: list = []
    gateway, light = _build_gateway(entity_id, reports)
    await gateway.start()
    try:
        state = await gateway.wait_ready(120)
        assert state is GatewayState.READY, f"gateway did not reach READY: {state}"

        # The snapshot reports connectivity only; values become trusted on an observed change.
        snapshot = await _wait_for(
            lambda: [
                r
                for r in reports
                if r.device_id == light.id and r.connectivity is Connectivity.ONLINE
            ]
        )
        assert snapshot, "no ONLINE status report for the demo light after READY"

        correlation = f"shf-{uuid.uuid4().hex[:12]}"
        context_id = await gateway.send(light, CapabilityKind.ON_OFF, target, correlation)
        assert context_id, "the acknowledgement carried no Home Assistant context id"

        verified = await _wait_for(
            lambda: [
                r
                for r in reports
                if r.device_id == light.id
                and r.values.get(CapabilityKind.ON_OFF) is target
                and r.correlation_id == context_id
            ]
        )
        assert verified, "no state_changed report correlated with the command's context id"
    finally:
        await gateway.stop()


def test_gateway_ready_snapshot_and_correlated_state_change() -> None:
    asyncio.run(asyncio.wait_for(_gateway_flow(), 420))


# An entity that does not exist in the laboratory Home Assistant. The gateway must degrade and
# refuse commands to it; no verified state may be produced.
MISSING_ENTITY = "light.shf_lab_missing_entity"


async def _unknown_entity_flow() -> None:
    reports: list = []
    gateway, light = _build_gateway(MISSING_ENTITY, reports)
    await gateway.start()
    try:
        # A mapped entity that Home Assistant does not have must degrade the gateway, not pass.
        state = await gateway.wait_ready(120)
        assert state is not GatewayState.READY, "gateway reached READY with a missing entity"

        correlation = f"shf-{uuid.uuid4().hex[:12]}"
        with pytest.raises(GatewayError):
            await gateway.send(light, CapabilityKind.ON_OFF, True, correlation)

        verified = await _wait_for(
            lambda: [
                r
                for r in reports
                if r.device_id == light.id and r.values.get(CapabilityKind.ON_OFF) is True
            ],
            timeout_s=10.0,
        )
        assert not verified, "a state report verified ON for a missing entity"
    finally:
        await gateway.stop()


def test_command_to_missing_entity_is_never_verified() -> None:
    asyncio.run(asyncio.wait_for(_unknown_entity_flow(), 300))


def test_gateway_recovers_after_home_assistant_restart() -> None:
    """Run after `run_lab.sh restart-ha`: a fresh gateway must reach READY and verify a command.

    This is a cold recovery against the restarted Home Assistant. It does not observe the same
    process reconnecting; the in-process reconnect path is covered at Level A (MockHA).
    """
    asyncio.run(asyncio.wait_for(_gateway_flow(), 420))
