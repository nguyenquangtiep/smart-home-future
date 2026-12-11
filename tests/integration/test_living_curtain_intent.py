"""Vietnamese curtain requests in the Living Home: the normalized position must match the words.

"Mở một nửa rèm" means 50 %, not 100 %. An ambiguous amount asks a question instead of inventing a
number, and an out-of-range percentage is refused before any plan can run. Every case goes through
the assistant plan endpoint, so the same policy and approval checks apply as for any other command.
"""

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.living_home import LIVING_HOME_ID

ORIGIN = "https://home.example"
LIVING = f"/api/v1/homes/{LIVING_HOME_ID}"
OWNER = {"X-Dev-User": "user-owner", "Origin": ORIGIN}
BEDROOM2_CURTAIN = "lh-curtain-bedroom2"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        living_home_enabled=True,
        sim_latency_s=0.02,
        verify_timeout_s=0.4,
        dispatch_timeout_s=0.1,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url=ORIGIN) as c:
        _set_curtain(c, 0)
        yield c


def _set_curtain(client: TestClient, position: int) -> None:
    """Move the bedroom curtain through the command API, so each case starts from a known state."""
    record = client.post(
        f"{LIVING}/commands",
        json={"device_id": BEDROOM2_CURTAIN, "capability": "position", "value": position},
        headers=OWNER,
    ).json()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        body = client.get(f"{LIVING}/commands/{record['id']}", headers=OWNER).json()
        if body["status"] not in {"requested", "dispatching", "dispatched"}:
            break
        time.sleep(0.02)
    assert body["status"] == "succeeded", body


def _plan(client: TestClient, message: str) -> dict[str, Any]:
    response = client.post(f"{LIVING}/plans", json={"message": message}, headers=OWNER)
    assert response.status_code == 200, response.text
    return response.json()


def _curtain_positions(plan: dict[str, Any]) -> list[Any]:
    return [s["value"] for s in plan["steps"] if s["device_id"] == BEDROOM2_CURTAIN]


# ---- positive cases: the planned value matches the words ---------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Mở một nửa rèm phòng ngủ thứ hai.", 50),
        ("Mở rèm phòng ngủ thứ hai một nửa.", 50),
        ("Mở rèm một nửa phòng ngủ thứ hai.", 50),
        ("Mở một phần tư rèm phòng ngủ thứ hai.", 25),
        ("Mở ba phần tư rèm phòng ngủ thứ hai.", 75),
        ("Mở rèm phòng ngủ thứ hai 50%.", 50),
        ("Mở rèm phòng ngủ thứ hai 30 phần trăm.", 30),
        ("Mở hết rèm phòng ngủ thứ hai.", 100),
        ("Mở rèm phòng ngủ thứ hai.", 100),
        ("Đóng rèm phòng ngủ thứ hai.", 0),
        ("Đóng rèm phòng ngủ thứ hai hoàn toàn.", 0),
    ],
)
def test_the_planned_position_matches_the_vietnamese_words(
    client: TestClient, message: str, expected: int
) -> None:
    # Opening cases start closed and closing cases start open, so each request plans a real change.
    _set_curtain(client, 100 if message.startswith("Đóng") else 0)
    plan = _plan(client, message)
    assert plan["can_run"] is True, plan
    assert _curtain_positions(plan) == [expected]


def test_a_half_open_plan_names_the_position_capability(client: TestClient) -> None:
    plan = _plan(client, "Mở một nửa rèm phòng ngủ thứ hai.")
    steps = [s for s in plan["steps"] if s["device_id"] == BEDROOM2_CURTAIN]
    assert [s["capability"] for s in steps] == ["position"]


def test_a_night_time_phrase_with_nua_is_not_read_as_half(client: TestClient) -> None:
    # "nửa đêm" is midnight, not a half. The curtain must not move to 50 %.
    plan = _plan(client, "Mở rèm phòng ngủ thứ hai lúc nửa đêm.")
    assert 50 not in _curtain_positions(plan)


# ---- negative cases: nothing is invented, nothing out of range runs ----------------------------


@pytest.mark.parametrize(
    "message",
    [
        "Đóng một nửa rèm phòng ngủ thứ hai.",
        "Đóng ba phần tư rèm phòng ngủ thứ hai.",
    ],
)
def test_a_half_close_is_ambiguous_and_asks_instead_of_guessing(
    client: TestClient, message: str
) -> None:
    _set_curtain(client, 100)
    plan = _plan(client, message)
    assert plan["can_run"] is False
    assert plan["steps"] == []


@pytest.mark.parametrize(
    "message",
    [
        "Mở hé rèm phòng ngủ thứ hai.",
        "Mở rèm phòng ngủ thứ hai một chút.",
        "Mở rèm phòng ngủ thứ hai một ít.",
        "Đóng rèm phòng ngủ thứ hai một chút.",
    ],
)
def test_a_vague_amount_asks_for_a_percentage_instead_of_inventing_one(
    client: TestClient, message: str
) -> None:
    # "hé" (ajar) and "một chút" (a little) name no position. Opening to 100 % would be a guess.
    _set_curtain(client, 0)
    plan = _plan(client, message)
    assert plan["can_run"] is False
    assert plan["steps"] == []


@pytest.mark.parametrize(
    "message",
    [
        "Mở rèm phòng ngủ thứ hai 150%.",
        "Mở rèm phòng ngủ thứ hai 101%.",
        "Đặt rèm phòng ngủ thứ hai ở 120%.",
    ],
)
def test_an_out_of_range_position_never_becomes_a_runnable_plan(
    client: TestClient, message: str
) -> None:
    # The policy rejects the value before approval (validate_value), so the plan cannot run.
    plan = _plan(client, message)
    assert plan["can_run"] is False
