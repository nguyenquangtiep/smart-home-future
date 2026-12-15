"""M-04 over HTTP: device reads hide the door-lock and occupancy readings from guests only.

In-memory application with the simulated demo home (no PostgreSQL, no real devices). Guests keep
device identity, rooms, placement and public readings; members and owners keep the full view; a
guest still cannot change the lock.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from guest_view_helpers import assert_guest_view

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

BASE = f"/api/v1/homes/{HOME_ID}"
OWNER = {"X-Dev-User": "user-owner"}
MEMBER = {"X-Dev-User": "user-member"}
GUEST = {"X-Dev-User": "user-guest"}
LOCK = "dev-front-lock"
MOTION = "dev-living-motion"
CLIMATE = "dev-living-climate"
LIGHT = "dev-living-light"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        sim_latency_s=0.02,
        verify_timeout_s=0.3,
        dispatch_timeout_s=0.1,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings())) as c:
        yield c


def _by_id(devices: list[dict]) -> dict[str, dict]:
    return {d["id"]: d for d in devices}


def test_guest_device_list_hides_lock_and_occupancy_readings(client: TestClient) -> None:
    owner = client.get(f"{BASE}/devices", headers=OWNER).json()
    guest = client.get(f"{BASE}/devices", headers=GUEST)
    assert guest.status_code == 200
    assert_guest_view(guest.json(), owner)

    devices = _by_id(guest.json())
    assert devices[LOCK]["capabilities"] == []  # the lock state is not sent at all
    assert devices[LOCK]["placement"] is not None  # the lock stays on the floor plan
    assert devices[MOTION]["capabilities"] == []  # no occupancy value either
    # Public readings and controllable devices are untouched.
    assert [c["kind"] for c in devices[CLIMATE]["capabilities"]] == ["temperature", "humidity"]
    assert [c["kind"] for c in devices[LIGHT]["capabilities"]] == ["on_off", "brightness"]


def test_members_and_owners_keep_the_full_lock_and_occupancy_readings(client: TestClient) -> None:
    for headers in (OWNER, MEMBER):
        devices = _by_id(client.get(f"{BASE}/devices", headers=headers).json())
        assert [c["kind"] for c in devices[LOCK]["capabilities"]] == ["lock"]
        assert devices[LOCK]["capabilities"][0]["value"] == "locked"
        assert [c["kind"] for c in devices[MOTION]["capabilities"]] == ["occupancy"]


def test_single_device_and_home_reads_follow_the_same_guest_rule(client: TestClient) -> None:
    guest_lock = client.get(f"{BASE}/devices/{LOCK}", headers=GUEST)
    assert guest_lock.status_code == 200
    assert guest_lock.json()["capabilities"] == [] and guest_lock.json()["last_seen"] is None
    owner_lock = client.get(f"{BASE}/devices/{LOCK}", headers=OWNER).json()
    assert_guest_view([guest_lock.json()], [owner_lock])

    guest_home = client.get(BASE, headers=GUEST).json()
    owner_home = client.get(BASE, headers=OWNER).json()
    assert guest_home["home"] == owner_home["home"]  # the home itself is not private
    assert_guest_view(guest_home["devices"], owner_home["devices"])


def test_guest_still_cannot_change_the_lock_and_the_reading_stays_private(
    client: TestClient,
) -> None:
    response = client.post(
        f"{BASE}/commands",
        json={"device_id": LOCK, "capability": "lock", "value": "unlocked"},
        headers=GUEST,
    )
    assert response.status_code == 403
    assert response.json()["status"] == "rejected"  # policy refusal, nothing was sent to the device
    owner = _by_id(client.get(f"{BASE}/devices", headers=OWNER).json())
    assert owner[LOCK]["capabilities"][0]["value"] == "locked"  # nothing changed
    guest = _by_id(client.get(f"{BASE}/devices", headers=GUEST).json())
    assert guest[LOCK]["capabilities"] == []


def test_guest_ordinary_reads_keep_working_and_are_deterministic(client: TestClient) -> None:
    first = client.get(f"{BASE}/devices", headers=GUEST).json()
    second = client.get(f"{BASE}/devices", headers=GUEST).json()
    assert first == second  # the read carries no timing data about private devices
    assert client.get(f"{BASE}/scenes", headers=GUEST).status_code == 200
