"""Persisted command history: GET /api/v1/homes/{id}/commands (in-memory store, no database).

History after a restart is covered by tests/integration/test_command_history_pg.py.
"""

import time
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}
HISTORY = f"/api/v1/homes/{HOME_ID}/commands"


def _client() -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.01,
    )
    return TestClient(create_app(settings), base_url=ORIGIN)


def _submit(client: TestClient, user: str, payload: dict) -> str:
    resp = client.post(
        f"/api/v1/homes/{HOME_ID}/commands",
        json=payload,
        headers={"x-dev-user": user, "Origin": ORIGIN},
    )
    assert resp.status_code in (202, 403), resp.text
    return resp.json()["id"]


def _wait_terminal(client: TestClient, command_id: str, user: str) -> None:
    # Longer than the 5 s verification deadline: a command the simulator never confirms ends as
    # timed_out, which is terminal, so the wait must outlast the deadline.
    status = None
    for _ in range(400):
        body = client.get(
            f"/api/v1/homes/{HOME_ID}/commands/{command_id}", headers={"x-dev-user": user}
        ).json()
        status = body["status"]
        if status in ("succeeded", "failed", "timed_out", "rejected"):
            return
        time.sleep(0.02)
    raise AssertionError(f"command did not finish; last status: {status}")


def test_history_lists_the_commands_newest_first_with_their_status() -> None:
    with _client() as client:
        first = _submit(client, "user-owner", LIGHT_ON)
        _wait_terminal(client, first, "user-owner")
        second = _submit(client, "user-owner", {**LIGHT_ON, "value": False})
        _wait_terminal(client, second, "user-owner")
        rows = client.get(HISTORY, headers={"x-dev-user": "user-owner"}).json()
    ids = [row["id"] for row in rows]
    assert ids.index(second) < ids.index(first)
    assert {row["status"] for row in rows} <= {"succeeded", "failed", "timed_out", "rejected"}


def test_owner_and_member_see_the_home_history_but_the_audit_stays_owner_only() -> None:
    with _client() as client:
        command_id = _submit(client, "user-member", LIGHT_ON)
        _wait_terminal(client, command_id, "user-member")
        for user in ("user-owner", "user-member"):
            ids = [r["id"] for r in client.get(HISTORY, headers={"x-dev-user": user}).json()]
            assert command_id in ids, user
        audit = client.get(f"/api/v1/homes/{HOME_ID}/audit", headers={"x-dev-user": "user-member"})
        assert audit.status_code == 403


def test_history_is_limited_and_validated() -> None:
    with _client() as client:
        assert (
            client.get(f"{HISTORY}?limit=0", headers={"x-dev-user": "user-owner"}).status_code
            == 422
        )
        assert (
            client.get(f"{HISTORY}?limit=201", headers={"x-dev-user": "user-owner"}).status_code
            == 422
        )
        command_id = _submit(client, "user-owner", LIGHT_ON)
        _wait_terminal(client, command_id, "user-owner")
        rows = client.get(f"{HISTORY}?limit=1", headers={"x-dev-user": "user-owner"}).json()
    assert len(rows) == 1


def test_guest_cannot_read_command_history_or_a_single_command() -> None:
    with _client() as client:
        command_id = _submit(client, "user-owner", LIGHT_ON)
        _wait_terminal(client, command_id, "user-owner")
        guest = {"x-dev-user": "user-guest"}
        assert client.get(HISTORY, headers=guest).status_code == 403
        assert client.get(f"{HISTORY}/{command_id}", headers=guest).status_code == 403


def test_history_needs_a_session() -> None:
    with _client() as client:
        assert client.get(HISTORY).status_code == 401


def test_commands_created_in_the_same_clock_tick_keep_their_submission_order() -> None:
    """Regression: equal timestamps used to fall back to a random id, so the order was random.

    The clock is frozen so every command is created in the same tick. The creation times must still
    strictly increase, and the history must list the newest submission first, also when a page limit
    cuts the list."""
    with _client() as client:
        control = client.app.state.control
        frozen = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)
        original = control._clock
        control._clock = lambda: frozen
        try:
            ids = [
                _submit(
                    client,
                    "user-owner",
                    {"device_id": device, "capability": "on_off", "value": True},
                )
                for device in ("dev-living-light", "dev-living-tv", "dev-bedroom-light")
            ]
        finally:
            control._clock = original
        records = client.portal.call(control.list_commands, HOME_ID, 50)
        by_id = {record.id: record for record in records}
        times = [by_id[i].created_at for i in ids]
        assert times[0] < times[1] < times[2]
        newest_first = [r.id for r in records if r.id in set(ids)]
        assert newest_first == list(reversed(ids))
        top_two = [r.id for r in client.portal.call(control.list_commands, HOME_ID, 2)]
        assert top_two == list(reversed(ids))[:2]
