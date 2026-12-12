"""Living Home through the real HTTP API (V6.1 Phase 4): authorization, isolation, verification,
policy, approval, failure, audit, and the assistant using the same control pipeline.

Runs in memory with the simulator only (no database), like the other API tests.
"""

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID as LEGACY_HOME_ID
from smarthome.living_home import LIVING_HOME_ID

ORIGIN = "https://home.example"
LIVING = f"/api/v1/homes/{LIVING_HOME_ID}"
LEGACY = f"/api/v1/homes/{LEGACY_HOME_ID}"
OWNER = {"X-Dev-User": "user-owner", "Origin": ORIGIN}
MEMBER = {"X-Dev-User": "user-member", "Origin": ORIGIN}
GUEST = {"X-Dev-User": "user-guest", "Origin": ORIGIN}
STRANGER = {"X-Dev-User": "user-stranger", "Origin": ORIGIN}

GROUND_LIGHTS = {
    "lh-light-living-ceiling",
    "lh-light-living-floor",
    "lh-light-kitchen-ceiling",
    "lh-light-dining-pendant",
    "lh-light-guest-bedside",
}


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "environment": "test",
        "dev_identity_enabled": True,
        "allowed_origins": (ORIGIN,),
        "living_home_enabled": True,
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
        f"{LIVING}/commands",
        json={"device_id": device_id, "capability": capability, "value": value},
        headers=headers,
    )


def _wait(client: TestClient, command_id: str, headers: dict[str, str]) -> dict[str, Any]:
    deadline = time.monotonic() + 3
    while True:
        body = client.get(f"{LIVING}/commands/{command_id}", headers=headers).json()
        if (
            body["status"] not in {"requested", "dispatching", "dispatched"}
            or time.monotonic() > deadline
        ):
            return body
        time.sleep(0.02)


def _device(client: TestClient, device_id: str, headers: dict[str, str] = OWNER) -> dict[str, Any]:
    return client.get(f"{LIVING}/devices/{device_id}", headers=headers).json()


def _value(client: TestClient, device_id: str, kind: str) -> Any:
    for cap in _device(client, device_id)["capabilities"]:
        if cap["kind"] == kind:
            return cap["value"]
    raise AssertionError(f"{device_id} has no {kind}")


# ---- visibility and identity ------------------------------------------------------------------


def test_owner_sees_the_twenty_simulated_devices(client: TestClient) -> None:
    devices = client.get(LIVING, headers=OWNER).json()["devices"]
    assert len(devices) == 20
    assert {d["gateway"] for d in devices} == {"gw-home-living"}
    assert {d["manufacturer"] for d in devices} == {"Simulator"}


def test_the_two_homes_share_no_device(client: TestClient) -> None:
    living_ids = {d["id"] for d in client.get(LIVING, headers=OWNER).json()["devices"]}
    legacy_ids = {d["id"] for d in client.get(LEGACY, headers=OWNER).json()["devices"]}
    assert len(legacy_ids) == 10
    assert living_ids.isdisjoint(legacy_ids)


def test_a_stranger_gets_404_for_the_living_home(client: TestClient) -> None:
    assert client.get(LIVING, headers=STRANGER).status_code == 404


# ---- verified commands, authorization and isolation -------------------------------------------


def test_verified_light_command_changes_the_confirmed_state(client: TestClient) -> None:
    record = _submit(client, "lh-light-living-ceiling", "on_off", True, MEMBER).json()
    assert record["status"] in {"requested", "dispatching", "dispatched", "succeeded"}
    done = _wait(client, record["id"], MEMBER)
    assert done["status"] == "succeeded"
    assert _value(client, "lh-light-living-ceiling", "on_off") is True


def test_a_guest_cannot_control_a_light(client: TestClient) -> None:
    response = _submit(client, "lh-light-living-ceiling", "on_off", True, GUEST)
    assert response.status_code == 403
    assert response.json()["reasons"][0]["code"] == "FORBIDDEN_ROLE"
    assert _value(client, "lh-light-living-ceiling", "on_off") is False


def test_a_denied_command_is_recorded_with_its_actor_and_reason(client: TestClient) -> None:
    """Authorization feedback lives in the command record, not in the device state."""
    denied = _submit(client, "lh-light-living-ceiling", "on_off", True, GUEST).json()
    assert denied["status"] == "rejected"
    assert denied["actor_id"] == "user-guest"
    assert denied["reasons"][0]["code"] == "FORBIDDEN_ROLE"

    history = client.get(f"{LIVING}/commands", headers=OWNER).json()
    recorded = next(r for r in history if r["id"] == denied["id"])
    assert recorded["status"] == "rejected"
    assert recorded["actor_id"] == "user-guest"
    assert recorded["reasons"][0]["code"] == "FORBIDDEN_ROLE"
    assert _value(client, "lh-light-living-ceiling", "on_off") is False


def test_a_guest_cannot_read_the_household_command_list(client: TestClient) -> None:
    assert client.get(f"{LIVING}/commands", headers=GUEST).status_code == 403
    assert client.get(f"{LIVING}/commands", headers=STRANGER).status_code == 404


def test_a_legacy_device_id_cannot_be_used_in_the_living_home(client: TestClient) -> None:
    assert _submit(client, "dev-living-light", "on_off", True, OWNER).status_code == 404


def test_a_living_device_id_cannot_be_used_in_the_legacy_home(client: TestClient) -> None:
    response = client.post(
        f"{LEGACY}/commands",
        json={"device_id": "lh-light-living-ceiling", "capability": "on_off", "value": True},
        headers=OWNER,
    )
    assert response.status_code == 404


def test_legacy_devices_remain_unchanged_after_living_commands(client: TestClient) -> None:
    _submit(client, "lh-light-living-ceiling", "on_off", True, OWNER)
    legacy = client.get(f"{LEGACY}/devices/dev-living-light", headers=OWNER).json()
    on_off = next(c for c in legacy["capabilities"] if c["kind"] == "on_off")
    assert on_off["value"] is False


def test_an_unsupported_capability_is_rejected(client: TestClient) -> None:
    response = _submit(client, "lh-fan-study", "brightness", 50, OWNER)
    assert response.status_code == 422
    assert response.json()["reasons"][0]["code"] == "UNSUPPORTED_CAPABILITY"


def test_an_out_of_range_value_is_rejected(client: TestClient) -> None:
    response = _submit(client, "lh-ac-living", "target_temperature", 40, OWNER)
    assert response.status_code == 422
    assert response.json()["reasons"][0]["code"] == "INVALID_VALUE"


def test_unlocking_the_front_door_needs_the_owner_and_changes_nothing_before(
    client: TestClient,
) -> None:
    command = _submit(client, "lh-lock-front-door", "lock", "unlocked", MEMBER).json()
    assert command["status"] == "awaiting_confirmation"
    assert _value(client, "lh-lock-front-door", "lock") == "locked"
    url = f"{LIVING}/commands/{command['id']}/confirmation"
    assert client.post(url, json={"approve": True}, headers=MEMBER).status_code == 403
    assert _value(client, "lh-lock-front-door", "lock") == "locked"
    assert client.post(url, json={"approve": True}, headers=OWNER).status_code == 200
    assert _wait(client, command["id"], OWNER)["status"] == "succeeded"
    assert _value(client, "lh-lock-front-door", "lock") == "unlocked"


def test_an_owner_can_reject_an_unlock_and_the_lock_stays_locked(client: TestClient) -> None:
    command = _submit(client, "lh-lock-front-door", "lock", "unlocked", MEMBER).json()
    url = f"{LIVING}/commands/{command['id']}/confirmation"
    assert client.post(url, json={"approve": False}, headers=OWNER).status_code == 200
    assert _value(client, "lh-lock-front-door", "lock") == "locked"


def test_an_offline_device_refuses_the_command_and_keeps_its_state(client: TestClient) -> None:
    device = "lh-light-living-floor"
    behaviour = f"{LIVING}/simulator/devices/{device}/behavior"
    assert client.put(behaviour, json={"behavior": "offline"}, headers=OWNER).status_code == 204
    response = _submit(client, device, "on_off", True, OWNER)
    assert response.status_code == 409
    assert response.json()["reasons"][0]["code"] == "DEVICE_OFFLINE"
    assert _value(client, device, "on_off") is False


def test_a_refused_gateway_call_is_reported_as_failed_not_succeeded(client: TestClient) -> None:
    device = "lh-light-bedroom2-bedside"
    behaviour = f"{LIVING}/simulator/devices/{device}/behavior"
    assert client.put(behaviour, json={"behavior": "error"}, headers=OWNER).status_code == 204
    record = _submit(client, device, "on_off", True, OWNER).json()
    done = _wait(client, record["id"], OWNER)
    assert done["status"] == "failed"
    assert _value(client, device, "on_off") is False


def test_a_silent_device_never_reports_success(client: TestClient) -> None:
    device = "lh-tv-living"
    behaviour = f"{LIVING}/simulator/devices/{device}/behavior"
    assert client.put(behaviour, json={"behavior": "silent"}, headers=OWNER).status_code == 204
    record = _submit(client, device, "on_off", True, OWNER).json()
    done = _wait(client, record["id"], OWNER)
    assert done["status"] in {"timed_out", "dispatched"}
    assert done["status"] != "succeeded"


def test_only_the_owner_may_change_simulated_behaviour(client: TestClient) -> None:
    behaviour = f"{LIVING}/simulator/devices/lh-tv-living/behavior"
    assert client.put(behaviour, json={"behavior": "offline"}, headers=MEMBER).status_code == 403


# ---- audit and provenance ----------------------------------------------------------------------


def test_audit_records_who_asked_for_what_and_how_it_ended(client: TestClient) -> None:
    record = _submit(client, "lh-light-living-ceiling", "on_off", True, OWNER).json()
    _wait(client, record["id"], OWNER)
    events = client.get(f"{LIVING}/audit", headers=OWNER).json()
    mine = [e for e in events if e.get("command_id") == record["id"]]
    actions = {e["action"] for e in mine}
    assert "command.requested" in actions
    assert "command.succeeded" in actions
    assert all(e["actor_id"] == "user-owner" for e in mine)
    assert all(e["home_id"] == LIVING_HOME_ID for e in mine)


def test_command_records_keep_actor_origin_and_device(client: TestClient) -> None:
    record = _submit(client, "lh-light-living-ceiling", "on_off", True, OWNER).json()
    done = _wait(client, record["id"], OWNER)
    assert done["actor_id"] == "user-owner"
    assert done["origin"] == "ui"
    assert done["device_id"] == "lh-light-living-ceiling"


# ---- assistant (same control pipeline) ---------------------------------------------------------


def _plan(client: TestClient, message: str, base: str = LIVING) -> dict[str, Any]:
    response = client.post(f"{base}/plans", json={"message": message}, headers=OWNER)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_assistant_plans_and_executes_a_television_command(client: TestClient) -> None:
    plan = _plan(client, "Bật TV phòng khách.")
    assert plan["can_run"] is True
    assert [s["device_id"] for s in plan["steps"]] == ["lh-tv-living"]
    # Every plan needs the owner's approval before it runs. Executing an unapproved plan is refused.
    premature = client.post(f"{LIVING}/plans/{plan['plan_id']}/execute", headers=OWNER)
    assert premature.status_code == 409
    approved = client.post(
        f"{LIVING}/plans/{plan['plan_id']}/approve", json={"digest": plan["digest"]}, headers=OWNER
    )
    assert approved.status_code == 200, approved.text
    executed = client.post(f"{LIVING}/plans/{plan['plan_id']}/execute", json={}, headers=OWNER)
    assert executed.status_code == 200, executed.text
    deadline = time.monotonic() + 3
    while _value(client, "lh-tv-living", "on_off") is not True and time.monotonic() < deadline:
        time.sleep(0.02)
    assert _value(client, "lh-tv-living", "on_off") is True


def test_a_floor_scoped_command_reaches_only_the_ground_floor_lights(client: TestClient) -> None:
    # Turn on one ground-floor light and one upper-floor light; only the ground one may be planned.
    for device in ("lh-light-living-ceiling", "lh-light-master-ceiling"):
        record = _submit(client, device, "on_off", True, OWNER).json()
        assert _wait(client, record["id"], OWNER)["status"] == "succeeded"
    plan = _plan(client, "Tắt tất cả đèn tầng trệt.")
    planned = {s["device_id"] for s in plan["steps"] if not s.get("already_satisfied")}
    assert planned == {"lh-light-living-ceiling"}
    assert planned <= GROUND_LIGHTS
    assert "lh-light-master-ceiling" not in {s["device_id"] for s in plan["steps"]}


def test_an_unknown_floor_plans_nothing(client: TestClient) -> None:
    plan = _plan(client, "Tắt tất cả đèn tầng 3.")
    assert plan["can_run"] is False
    assert plan["steps"] == []


def test_the_assistant_resolves_the_fan_and_the_second_bedroom_curtain(client: TestClient) -> None:
    fan = _plan(client, "Bật quạt phòng làm việc.")
    assert [s["device_id"] for s in fan["steps"]] == ["lh-fan-study"]
    curtain = _plan(client, "Đóng rèm phòng ngủ thứ hai.")
    assert [s["device_id"] for s in curtain["steps"]] == ["lh-curtain-bedroom2"]


def test_the_assistant_sets_the_master_air_conditioner_to_25_degrees(client: TestClient) -> None:
    plan = _plan(client, "Đặt điều hòa phòng ngủ chính ở 25 độ.")
    assert [(s["device_id"], s["value"]) for s in plan["steps"]] == [("lh-ac-master", 25)]


def test_the_legacy_assistant_still_plans_the_legacy_device(client: TestClient) -> None:
    plan = _plan(client, "Bật đèn phòng khách.", base=LEGACY)
    assert {s["device_id"] for s in plan["steps"]} == {"dev-living-light"}
