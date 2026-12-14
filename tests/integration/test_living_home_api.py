"""Basic home role behaviour over the HTTP API, and the retired Living Home is not provisioned.

The Living Home feature was removed. Its role checks now run against the basic demo home
(``home-demo``) through the same HTTP API. In a fresh local/test runtime the retired home id must
answer as an unknown home. Runs in memory with the simulator only (no database), like the other
API tests.
"""

import asyncio
import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import WebSocketException
from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.api.routes.auth import _session_out
from smarthome.api.ws_security import STREAM_ROUTE, authenticate_websocket
from smarthome.auth.service import Principal
from smarthome.auth.store import HomeRole
from smarthome.bootstrap import StartupError, load_configs
from smarthome.control.execution import ControlService
from smarthome.control.membership import StaticMembershipSource
from smarthome.core.config import Settings
from smarthome.core.retired_homes import RETIRED_HOME_ID
from smarthome.demo_home import HOME_ID, build_demo_config
from smarthome.domain.capabilities import Role
from smarthome.domain.models import HomeConfig, Member

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
RETIRED_HOME = "/api/v1/homes/home-living"
OWNER = {"X-Dev-User": "user-owner", "Origin": ORIGIN}
MEMBER = {"X-Dev-User": "user-member", "Origin": ORIGIN}
GUEST = {"X-Dev-User": "user-guest", "Origin": ORIGIN}
STRANGER = {"X-Dev-User": "user-stranger", "Origin": ORIGIN}


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "environment": "test",
        "dev_identity_enabled": True,
        "allowed_origins": (ORIGIN,),
        "sim_latency_s": 0.02,
        "verify_timeout_s": 0.4,
        "dispatch_timeout_s": 0.1,
        **overrides,
    }
    return Settings(**values)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url=ORIGIN) as c:
        yield c


def _submit(
    client: TestClient, device_id: str, capability: str, value: Any, headers: dict[str, str]
) -> Any:
    return client.post(
        f"{BASE}/commands",
        json={"device_id": device_id, "capability": capability, "value": value},
        headers=headers,
    )


def _wait(client: TestClient, command_id: str, headers: dict[str, str]) -> dict[str, Any]:
    deadline = time.monotonic() + 3
    while True:
        body = client.get(f"{BASE}/commands/{command_id}", headers=headers).json()
        if (
            body["status"] not in {"requested", "dispatching", "dispatched"}
            or time.monotonic() > deadline
        ):
            return body
        time.sleep(0.02)


def _device(client: TestClient, device_id: str, headers: dict[str, str] = OWNER) -> dict[str, Any]:
    return client.get(f"{BASE}/devices/{device_id}", headers=headers).json()


def _value(client: TestClient, device_id: str, kind: str) -> Any:
    for cap in _device(client, device_id)["capabilities"]:
        if cap["kind"] == kind:
            return cap["value"]
    raise AssertionError(f"{device_id} has no {kind}")


# ---- basic home: visibility and identity ------------------------------------------------------


def test_owner_sees_the_ten_basic_home_devices(client: TestClient) -> None:
    devices = client.get(BASE, headers=OWNER).json()["devices"]
    assert len(devices) == 10
    assert {d["gateway"] for d in devices} == {"simulator"}
    assert {d["manufacturer"] for d in devices} == {"Simulator"}


def test_a_stranger_gets_404_for_the_basic_home(client: TestClient) -> None:
    assert client.get(BASE, headers=STRANGER).status_code == 404


# ---- basic home: roles, verified commands and authorization -----------------------------------


def test_a_member_command_on_a_light_is_verified(client: TestClient) -> None:
    record = _submit(client, "dev-living-light", "on_off", True, MEMBER).json()
    assert record["status"] in {"requested", "dispatching", "dispatched", "succeeded"}
    done = _wait(client, record["id"], MEMBER)
    assert done["status"] == "succeeded"
    assert _value(client, "dev-living-light", "on_off") is True


def test_a_guest_cannot_control_a_light(client: TestClient) -> None:
    response = _submit(client, "dev-living-light", "on_off", True, GUEST)
    assert response.status_code == 403
    assert response.json()["reasons"][0]["code"] == "FORBIDDEN_ROLE"
    assert _value(client, "dev-living-light", "on_off") is False


def test_a_denied_command_is_recorded_with_its_actor_and_reason(client: TestClient) -> None:
    """Authorization feedback lives in the command record, not in the device state."""
    denied = _submit(client, "dev-living-light", "on_off", True, GUEST).json()
    assert denied["status"] == "rejected"
    assert denied["actor_id"] == "user-guest"
    assert denied["reasons"][0]["code"] == "FORBIDDEN_ROLE"

    history = client.get(f"{BASE}/commands", headers=OWNER).json()
    recorded = next(r for r in history if r["id"] == denied["id"])
    assert recorded["status"] == "rejected"
    assert recorded["actor_id"] == "user-guest"
    assert recorded["reasons"][0]["code"] == "FORBIDDEN_ROLE"
    assert _value(client, "dev-living-light", "on_off") is False


def test_a_guest_cannot_read_the_household_command_list(client: TestClient) -> None:
    assert client.get(f"{BASE}/commands", headers=GUEST).status_code == 403
    assert client.get(f"{BASE}/commands", headers=STRANGER).status_code == 404


def test_unlocking_the_front_door_needs_the_owner(client: TestClient) -> None:
    command = _submit(client, "dev-front-lock", "lock", "unlocked", MEMBER).json()
    assert command["status"] == "awaiting_confirmation"
    assert _value(client, "dev-front-lock", "lock") == "locked"
    url = f"{BASE}/commands/{command['id']}/confirmation"
    assert client.post(url, json={"approve": True}, headers=MEMBER).status_code == 403
    assert _value(client, "dev-front-lock", "lock") == "locked"
    assert client.post(url, json={"approve": True}, headers=OWNER).status_code == 200
    assert _wait(client, command["id"], OWNER)["status"] == "succeeded"
    assert _value(client, "dev-front-lock", "lock") == "unlocked"


def test_only_the_owner_may_change_simulated_behaviour(client: TestClient) -> None:
    behaviour = f"{BASE}/simulator/devices/dev-living-tv/behavior"
    assert client.put(behaviour, json={"behavior": "offline"}, headers=MEMBER).status_code == 403


def test_only_the_owner_reads_the_audit_log(client: TestClient) -> None:
    assert client.get(f"{BASE}/audit", headers=MEMBER).status_code == 403
    assert client.get(f"{BASE}/audit", headers=OWNER).status_code == 200


# ---- retired Living Home: not provisioned in a fresh local/test runtime ----------------------


def test_the_retired_living_home_is_not_provisioned(client: TestClient) -> None:
    assert client.get(RETIRED_HOME, headers=OWNER).status_code == 404
    assert client.get(f"{RETIRED_HOME}/devices", headers=OWNER).status_code == 404
    command = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
    assert client.post(f"{RETIRED_HOME}/commands", json=command, headers=OWNER).status_code == 404


def test_the_basic_home_carries_no_retired_home_data(client: TestClient) -> None:
    response = client.get(BASE, headers=OWNER)
    assert response.status_code == 200
    assert "home-living" not in response.text
    assert all(d["id"].startswith("dev-") for d in response.json()["devices"])


# ---- retained rows of the retired home are never active ---------------------------------------


class _StoredRows:
    """Fake stored rows, as a database written before the removal could still hold them."""

    def __init__(self, configs: list[HomeConfig]) -> None:
        self._configs = configs

    async def load_all(self) -> list[HomeConfig]:
        return list(self._configs)


def _retired_config() -> HomeConfig:
    demo, _ = build_demo_config()
    home = demo.home.model_copy(update={"id": RETIRED_HOME_ID})
    return HomeConfig(home=home, gateways=(), devices=())


def test_a_retained_retired_home_is_not_loaded_as_active() -> None:
    demo, _ = build_demo_config()
    configs = asyncio.run(load_configs(_StoredRows([_retired_config(), demo])))
    assert [config.home.id for config in configs] == [HOME_ID]


def test_retained_retired_rows_alone_do_not_count_as_a_configured_home() -> None:
    with pytest.raises(StartupError, match="no home is configured"):
        asyncio.run(load_configs(_StoredRows([_retired_config()])))


def test_a_retained_retired_membership_is_not_active_but_the_demo_membership_is() -> None:
    owner = {"user_id": "user-owner", "display_name": "Chủ nhà", "role": Role.OWNER}
    membership = StaticMembershipSource(
        [
            Member(home_id=RETIRED_HOME_ID, **owner),
            Member(home_id=HOME_ID, **owner),
        ]
    )
    control = ControlService(homes=[], members=[], devices=[], gateways={}, membership=membership)
    assert asyncio.run(control.member(RETIRED_HOME_ID, "user-owner")) is None
    assert asyncio.run(control.member(HOME_ID, "user-owner")) is not None


def test_the_session_response_omits_the_retired_home_and_keeps_the_demo_home() -> None:
    principal = Principal(user_id="user-owner", email="owner@dev.invalid", display_name="Chủ nhà")
    rows = [
        HomeRole(home_id=RETIRED_HOME_ID, name="Nhà Living cũ", role=Role.OWNER),
        HomeRole(home_id=HOME_ID, name="Nhà mẫu", role=Role.OWNER),
    ]
    body = _session_out(principal, rows, "csrf-test")
    assert [home.id for home in body.homes] == [HOME_ID]


class _RecordingGate:
    """Stands in for the WebSocket authentication service: records every handshake it is asked to
    authenticate. Membership lookups happen only inside that call."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def authenticate(self, websocket: Any, home_id: str) -> str:
        self.calls.append(home_id)
        return "authorization"


def _stream_handshake(home_id: str, gate: _RecordingGate) -> SimpleNamespace:
    return SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(ws_auth=gate)),
        scope={"route": SimpleNamespace(path=STREAM_ROUTE)},
        path_params={"home_id": home_id},
        state=SimpleNamespace(),
    )


def test_the_websocket_gate_refuses_the_retired_home_before_authentication() -> None:
    gate = _RecordingGate()
    with pytest.raises(WebSocketException) as refused:
        asyncio.run(authenticate_websocket(_stream_handshake(RETIRED_HOME_ID, gate)))
    assert refused.value.reason == "NOT_FOUND"
    assert gate.calls == []
    # Control: the same gate passes an ordinary home on to authentication.
    asyncio.run(authenticate_websocket(_stream_handshake(HOME_ID, gate)))
    assert gate.calls == [HOME_ID]
