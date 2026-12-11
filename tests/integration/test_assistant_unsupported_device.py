"""The assistant explains an unsupported device truthfully, and only for clear device requests.

"Bật máy giặt" names a kind of device this system does not know, so the answer is a refusal that
says so, not the generic "needs the AI assistant" text. Requests that are not device commands
(scenes, mode words, bare "tất cả", door words, references such as "đó") keep their routing.
The refusal names only the phrase the person used and never describes devices of another home.
"""

from collections.abc import Iterator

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
        yield c


def _plan(client: TestClient, message: str, base: str = LIVING) -> dict:
    response = client.post(f"{base}/plans", json={"message": message}, headers=OWNER)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("base", [LIVING, LEGACY], ids=["living-home", "legacy-home"])
@pytest.mark.parametrize(
    "message",
    ["Bật máy giặt.", "Tắt máy sấy tóc.", "Bật máy giặt lúc 7 giờ."],
)
def test_an_unknown_device_kind_is_refused_by_name(
    client: TestClient, message: str, base: str
) -> None:
    plan = _plan(client, message, base=base)
    assert plan["can_run"] is False
    assert plan["steps"] == []
    assert plan["status"] == "unsupported"
    assert "chưa hỗ trợ loại thiết bị" in plan["summary"]
    assert "máy giặt" in plan["summary"] or "máy sấy tóc" in plan["summary"]


def test_the_refusal_does_not_describe_another_home(client: TestClient) -> None:
    plan = _plan(client, "Bật máy giặt.")
    text = plan["summary"].lower()
    assert "home-" not in text
    assert "nhà mẫu" not in text
    assert "nhà living" not in text
    assert "thiết bị của nhà" not in text


@pytest.mark.parametrize(
    "message",
    [
        "Bật chế độ đêm.",
        "Mở cửa sổ.",
        "Bật tất cả.",
        "Bật thiết bị.",
        "Bật lên giúp tôi.",
    ],
)
def test_requests_that_are_not_device_kinds_keep_their_routing(
    client: TestClient, message: str
) -> None:
    # These are not a single device kind, so they must not get the unsupported-device refusal.
    plan = _plan(client, message)
    assert plan["status"] != "unsupported", plan["summary"]


def test_a_known_device_is_still_planned_not_refused(client: TestClient) -> None:
    plan = _plan(client, "Bật đèn phòng khách.")
    assert plan["can_run"] is True
    # The living room has a ceiling light and a floor lamp; both are living-room lights.
    planned = {s["device_id"] for s in plan["steps"]}
    assert planned and planned <= {"lh-light-living-ceiling", "lh-light-living-floor"}
