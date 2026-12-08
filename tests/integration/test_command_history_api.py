"""HTTP contract of GET /command-history: pagination, filters, validation, and who may read it.

Runs on the in-memory store, so it needs no database. The PostgreSQL twin of the same query lives
in test_command_history_pg.py and runs in CI.
"""

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

BASE = f"/api/v1/homes/{HOME_ID}"
HISTORY = f"{BASE}/command-history"
OWNER = {"X-Dev-User": "user-owner"}
MEMBER = {"X-Dev-User": "user-member"}
GUEST = {"X-Dev-User": "user-guest"}
TERMINAL = {"succeeded", "failed", "timed_out", "rejected"}
COMMANDS = 12


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "dev_identity_enabled": True,
        "sim_latency_s": 0.02,
        "verify_timeout_s": 0.3,
        "dispatch_timeout_s": 0.1,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings())) as c:
        # Twelve sequential commands on one light, each waited to its final state.
        for index in range(COMMANDS):
            resp = c.post(
                f"{BASE}/commands",
                json={
                    "device_id": "dev-living-light",
                    "capability": "on_off",
                    "value": index % 2 == 0,
                },
                headers={**MEMBER, "Idempotency-Key": f"history-{index}"},
            )
            assert resp.status_code == 202, resp.text
            _wait_terminal(c, resp.json()["id"])
        yield c


def _wait_terminal(client: TestClient, command_id: str) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if client.get(f"{BASE}/commands/{command_id}", headers=MEMBER).json()["status"] in TERMINAL:
            return
        time.sleep(0.02)
    raise AssertionError("command did not finish")


def _history(client: TestClient, headers: dict, **params: object):  # noqa: ANN202
    return client.get(HISTORY, headers=headers, params=params)


def test_owner_and_member_read_the_paginated_history(client: TestClient) -> None:
    for headers in (OWNER, MEMBER):
        body = _history(client, headers, page_size=10).json()
        assert body["total"] == COMMANDS
        assert body["page"] == 1
        assert body["page_size"] == 10
        assert body["total_pages"] == 2
        assert len(body["items"]) == 10
        created = [item["created_at"] for item in body["items"]]
        assert created == sorted(created, reverse=True)  # newest first by default


def test_second_page_holds_the_remaining_rows_without_overlap(client: TestClient) -> None:
    first = _history(client, MEMBER, page_size=10, page=1).json()
    second = _history(client, MEMBER, page_size=10, page=2).json()
    ids_first = {item["id"] for item in first["items"]}
    ids_second = {item["id"] for item in second["items"]}
    assert len(ids_second) == COMMANDS - 10
    assert ids_first.isdisjoint(ids_second)


def test_oldest_first_reverses_the_newest_first_order(client: TestClient) -> None:
    newest = _history(client, MEMBER, page_size=50).json()["items"]
    oldest = _history(client, MEMBER, page_size=50, sort="oldest").json()["items"]
    assert [item["id"] for item in oldest] == [item["id"] for item in reversed(newest)]


def test_page_beyond_the_end_is_empty_with_the_total(client: TestClient) -> None:
    body = _history(client, MEMBER, page_size=10, page=5).json()
    assert body["items"] == []
    assert body["total"] == COMMANDS


def test_search_by_command_id_returns_that_command_only(client: TestClient) -> None:
    all_items = _history(client, MEMBER, page_size=50).json()["items"]
    target = all_items[3]["id"]
    body = _history(client, MEMBER, q=target).json()
    assert [item["id"] for item in body["items"]] == [target]


def test_search_by_device_name_matches_the_device_commands(client: TestClient) -> None:
    body = _history(client, MEMBER, q="đèn trần").json()
    assert body["total"] == COMMANDS


def test_status_and_device_filters_combine(client: TestClient) -> None:
    succeeded = _history(client, MEMBER, status="succeeded", device_id="dev-living-light").json()
    failed = _history(client, MEMBER, status="failed").json()
    assert succeeded["total"] == COMMANDS
    assert failed["total"] == 0


def test_room_filter_selects_devices_of_that_room(client: TestClient) -> None:
    living = _history(client, MEMBER, room_id="room-living").json()
    bedroom = _history(client, MEMBER, room_id="room-bedroom").json()
    assert living["total"] == COMMANDS
    assert bedroom["total"] == 0


def test_today_range_contains_commands_created_now(client: TestClient) -> None:
    assert _history(client, MEMBER, range="today").json()["total"] == COMMANDS
    assert _history(client, MEMBER, range="last_7_days").json()["total"] == COMMANDS


def test_custom_range_with_a_future_day_is_empty(client: TestClient) -> None:
    body = _history(client, MEMBER, range="custom", **{"from": "2030-01-01", "to": "2030-01-02"})
    assert body.json()["total"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"range": "custom"},  # missing from and to
        {"range": "custom", "from": "2030-02-01", "to": "2030-01-01"},  # from after to
        {"range": "all", "from": "2030-01-01"},  # dates need the custom range
        {"q": "x" * 81},  # longer than the search limit
        {"device_id": "d" * 129},
    ],
)
def test_invalid_combinations_are_422_with_a_stable_code(client: TestClient, params: dict) -> None:
    resp = _history(client, MEMBER, **params)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"]["code"] == "INVALID_HISTORY_QUERY"


@pytest.mark.parametrize(
    "params",
    [
        {"page_size": 15},
        {"page": 0},
        {"sort": "random"},
        {"range": "yesterday"},
        {"status": "lost"},
    ],
)
def test_out_of_range_parameters_are_refused_by_validation(
    client: TestClient, params: dict
) -> None:
    assert _history(client, MEMBER, **params).status_code == 422


def test_guest_cannot_read_the_history_even_with_valid_filters(client: TestClient) -> None:
    resp = _history(client, GUEST, page_size=10)
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN_ROLE"


def test_unknown_home_is_not_visible_to_this_identity(client: TestClient) -> None:
    resp = client.get("/api/v1/homes/other-home/command-history", headers=MEMBER)
    assert resp.status_code == 404


def test_existing_list_endpoint_keeps_its_contract(client: TestClient) -> None:
    rows = client.get(f"{BASE}/commands?limit=50", headers=MEMBER).json()
    assert isinstance(rows, list)
    assert len(rows) == COMMANDS


def test_display_timezone_must_be_a_known_iana_zone() -> None:
    assert _settings(display_timezone="Asia/Ho_Chi_Minh").display_timezone == "Asia/Ho_Chi_Minh"
    with pytest.raises(ValidationError):
        _settings(display_timezone="Mars/Olympus")
