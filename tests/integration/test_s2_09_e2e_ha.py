"""S2-09 Level A end to end, against PostgreSQL (mandatory in CI; skipped locally without a DSN).

Chain proven here, with real components and an isolated loopback mock HA server:

    REST POST /commands (owner, policy) -> ControlService -> durable DISPATCHING (PostgreSQL)
    -> HA call_service (one frame) -> ACK + state_changed with the matching context
    -> evidence verification -> durable terminal row (PostgreSQL) -> Event Hub capture.

Not covered here: a browser WebSocket client. The stream route is covered by test_s2_stream_pg.py
and test_s2_stream_uvicorn.py, not by this chain. Not Level B (no real Home Assistant), not Level C.
Synthetic test-scope profile only; no pilot approval is created.
"""

import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from ha_mock import HA_VERSION, SENTINEL_TOKEN, state_changed
from test_startup import OWNER, _ha_settings, _make_home_assistant, mock_ha_thread, seed

from smarthome.api.main import create_app
from smarthome.demo_home import HOME_ID
from smarthome.gateway.ha.profiles import MAPPING_VERSION
from smarthome.persistence.postgres import connect

LIGHT_ID = "dev-living-light"
ENTITY = "light.living"


def _light_event(context_id: str, state: str) -> Any:
    now = datetime.now(UTC).isoformat()
    body = {
        "entity_id": ENTITY,
        "state": state,
        "attributes": {
            "brightness": 0 if state == "off" else 128,
            "supported_color_modes": ["brightness"],
            "color_mode": "brightness",
        },
        "last_updated": now,
        "last_changed": now,
        "context": {"id": context_id, "parent_id": None, "user_id": None},
    }
    return lambda sub_id: state_changed(sub_id, ENTITY, body, now)


def _profile_file(tmp_path) -> str:
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps(
            {
                "profiles": [
                    {
                        "profile_id": "e2e-light",
                        "revision": 1,
                        "scope": "test",
                        "status": "approved",
                        "fingerprint": {
                            "gateway_id": "simulator",
                            "entity_id": ENTITY,
                            "manufacturer": "Simulator",
                            "model": "sim-light",
                            "ha_version": HA_VERSION,
                            "mapping_version": MAPPING_VERSION,
                        },
                        "capabilities": ["on_off"],
                        "approved_by": "synthetic-test-fixture",
                        "approved_on": "2026-12-07",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return str(path)


@pytest.fixture
def ha_stack(pg_dsn: str, tmp_path) -> Iterator[tuple[str, Any]]:
    seed(pg_dsn)
    with connect(pg_dsn) as conn:
        conn.execute("UPDATE devices SET external_ref = %s WHERE id = %s", (ENTITY, LIGHT_ID))
    with mock_ha_thread() as mock:
        _make_home_assistant(pg_dsn, f"http://127.0.0.1:{mock.port}", "SMARTHOME_HA_TOKEN")
        settings = _ha_settings(pg_dsn, mock.port, ha_profiles_file=_profile_file(tmp_path))
        yield pg_dsn, mock, settings


def _wait(predicate, seconds: float = 8.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _rows(dsn: str, sql: str, params: tuple) -> list[tuple]:
    # The connection may use a dict row factory; normalize to tuples so assertions compare values
    # by position and do not depend on the driver's row type.
    with connect(dsn) as conn:
        return [
            tuple(row.values()) if isinstance(row, dict) else tuple(row)
            for row in conn.execute(sql, params).fetchall()
        ]


def test_verified_success_persists_and_reaches_the_event_hub(ha_stack) -> None:
    dsn, mock, settings = ha_stack

    async def reply(mock_, ws, message) -> None:
        await ws.send(
            json.dumps(
                {
                    "id": message["id"],
                    "type": "result",
                    "success": True,
                    "result": {"context": {"id": "ctx-e2e-ok", "parent_id": None}},
                }
            )
        )
        await mock_.push(_light_event("ctx-e2e-ok", "off"))

    mock.on["call_service"] = reply
    with TestClient(create_app(settings)) as client:
        app = client.app
        control = app.state.control
        captured: list[Any] = []
        original_capture = app.state.hub.capture

        def capture(event) -> None:
            captured.append(event)
            original_capture(event)

        app.state.hub.capture = capture  # type: ignore[method-assign]
        assert _wait(lambda: control.state.connectivity(LIGHT_ID).value == "online")
        accepted = client.post(
            f"/api/v1/homes/{HOME_ID}/commands",
            headers=OWNER,
            json={"device_id": LIGHT_ID, "capability": "on_off", "value": False},
        )
        assert accepted.status_code == 202
        command_id = accepted.json()["id"]
        final: dict[str, Any] = {}

        def terminal() -> bool:
            body = client.get(
                f"/api/v1/homes/{HOME_ID}/commands/{command_id}", headers=OWNER
            ).json()
            final.update(body)
            return body["status"] in {"succeeded", "failed", "rejected", "timed_out"}

        assert _wait(terminal)
        assert final["status"] == "succeeded"
        assert final["verification"] == "correlated"
    assert [f for f in mock.frames if f.get("type") == "call_service"] != []
    assert len([f for f in mock.frames if f.get("type") == "call_service"]) == 1  # no resend
    rows = _rows(dsn, "SELECT status FROM commands WHERE id = %s", (command_id,))
    assert rows == [("succeeded",)]
    audit_sql = "SELECT action FROM audit_events WHERE command_id = %s ORDER BY seq"

    def audited_actions() -> list[str]:
        return [r[0] for r in _rows(dsn, audit_sql, (command_id,))]

    # When the report verifies the command while the send is still resuming, the DISPATCHED
    # transition is skipped by design and no command.dispatched audit row is written. The terminal
    # row is the deterministic contract, so wait for it. Known limit (S2-09): that path does not
    # record whether a service ACK arrived.
    assert _wait(lambda: "command.succeeded" in audited_actions()), audited_actions()
    assert audited_actions().count("command.succeeded") == 1
    updates = [
        e for e in captured if e.type == "command.updated" and e.data.command.id == command_id
    ]
    assert updates and updates[-1].data.command.status == "succeeded"
    serialized = " ".join(e.model_dump_json() for e in captured)
    assert SENTINEL_TOKEN not in serialized and "ctx-e2e-ok" not in serialized


def test_insufficient_evidence_ends_unverified_without_a_second_transmission(ha_stack) -> None:
    dsn, mock, settings = ha_stack

    async def ack_only(mock_, ws, message) -> None:
        await ws.send(
            json.dumps(
                {
                    "id": message["id"],
                    "type": "result",
                    "success": True,
                    "result": {"context": {"id": "ctx-e2e-silent", "parent_id": None}},
                }
            )
        )  # acknowledged, but the device never reports the commanded value

    mock.on["call_service"] = ack_only
    with TestClient(create_app(settings)) as client:
        control = client.app.state.control
        assert _wait(lambda: control.state.connectivity(LIGHT_ID).value == "online")
        accepted = client.post(
            f"/api/v1/homes/{HOME_ID}/commands",
            headers=OWNER,
            json={"device_id": LIGHT_ID, "capability": "on_off", "value": True},
        )
        command_id = accepted.json()["id"]

        def terminal() -> bool:
            body = client.get(
                f"/api/v1/homes/{HOME_ID}/commands/{command_id}", headers=OWNER
            ).json()
            return body["status"] in {"succeeded", "failed", "rejected", "timed_out"}

        assert _wait(terminal)
        final = client.get(f"/api/v1/homes/{HOME_ID}/commands/{command_id}", headers=OWNER).json()
        assert final["status"] == "timed_out"
        assert any(r["code"] == "NOT_VERIFIED" for r in final["reasons"])
    assert len([f for f in mock.frames if f.get("type") == "call_service"]) == 1
    rows = _rows(dsn, "SELECT status FROM commands WHERE id = %s", (command_id,))
    assert rows == [("timed_out",)]
