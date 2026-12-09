"""S2-09 Level A end to end, against PostgreSQL (mandatory in CI; skipped locally without a DSN).

Two chains, both with real components and an isolated loopback mock HA server:

1. In-process (``ha_stack``, TestClient): REST POST /commands (owner, policy) -> ControlService
   -> durable DISPATCHING (PostgreSQL) -> HA call_service (one frame) -> ACK + state_changed
   with the matching context -> evidence verification -> durable terminal row -> Event Hub.
2. Real sockets (``harness``, Uvicorn + websockets client): the same chain, with the command
   sent through the authenticated REST route (real session cookie and CSRF header, no
   development identity) and its outcome read from the production stream endpoint
   (``/api/v1/homes/{home}/stream``, subprotocol ``SUBPROTOCOL``) by a network WebSocket client.

Not Level B (no real Home Assistant) and not Level C (no physical device). The profile is a
synthetic test-scope profile; no pilot approval is created.
"""

import asyncio
import itertools
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from auth_helpers import ORIGIN as HOME_ORIGIN
from auth_helpers import OWNER_EMAIL, OWNER_PASSWORD, FakeClock, Stack, settings_for
from fastapi.testclient import TestClient
from ha_mock import HA_VERSION, SENTINEL_TOKEN, MockHA, state_changed
from test_s2_stream_uvicorn import LiveServer
from test_startup import OWNER, _ha_settings, _make_home_assistant, mock_ha_thread, seed
from websockets.asyncio.client import connect as ws_connect

from smarthome.api.main import create_app
from smarthome.api.ws_security import SUBPROTOCOL
from smarthome.demo_home import HOME_ID
from smarthome.gateway.ha.profiles import MAPPING_VERSION
from smarthome.persistence.postgres import connect
from smarthome.realtime.contracts import SafetyEvent

LIGHT_ID = "dev-living-light"
ENTITY = "light.living"
STREAM = f"/api/v1/homes/{HOME_ID}/stream"
COMMANDS = f"/api/v1/homes/{HOME_ID}/commands"
TERMINAL_STATUSES = frozenset(
    {"succeeded", "failed", "rejected", "timed_out", "cancelled", "expired", "interrupted"}
)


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


def _ack(message: dict[str, Any], context_id: str) -> str:
    return json.dumps(
        {
            "id": message["id"],
            "type": "result",
            "success": True,
            "result": {"context": {"id": context_id, "parent_id": None}},
        }
    )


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
        await ws.send(_ack(message, "ctx-e2e-ok"))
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

    # The terminal row is the deterministic contract, so wait for it. When the report verifies the
    # command while the send is still resuming, the DISPATCHED transition is skipped, and the ACK
    # is recorded as command.acknowledged instead (S2-09 ACK audit). Either way, exactly one row
    # records the acknowledgement.
    assert _wait(lambda: "command.succeeded" in audited_actions()), audited_actions()
    assert _wait(lambda: len(_ack_records(dsn, command_id)) == 1), audited_actions()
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
        await ws.send(_ack(message, "ctx-e2e-silent"))  # acknowledged, but no reported value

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


# ---- real sockets: REST with a session cookie, the production stream, and a network client ----


@dataclass(frozen=True)
class Login:
    port: int
    cookie: str
    csrf: str


@dataclass
class Harness:
    dsn: str
    mock: MockHA
    live: LiveServer


@dataclass
class Flow:
    snapshot: dict[str, Any]
    messages: list[dict[str, Any]]  # everything after the snapshot, up to the terminal event
    command_id: str


def _http(
    port: int, method: str, path: str, login: Login | None = None, body: dict | None = None
) -> tuple[int, Any, Any]:
    headers = {"Origin": HOME_ORIGIN}
    if login is not None:
        headers["Cookie"] = f"smarthome_session={login.cookie}"
        headers["X-CSRF-Token"] = login.csrf
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.headers, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, json.loads(exc.read() or b"null")


def _login(port: int) -> Login:
    status, headers, body = _http(
        port, "POST", "/api/v1/auth/login", body={"email": OWNER_EMAIL, "password": OWNER_PASSWORD}
    )
    assert status == 200, body
    cookie = re.search(r"smarthome_session=([^;]+)", headers["Set-Cookie"])
    assert cookie is not None
    return Login(port, cookie.group(1), body["csrf_token"])


def _dispatching_ids(dsn: str) -> list[str]:
    return [r[0] for r in _rows(dsn, "SELECT id FROM commands WHERE status = %s", ("dispatching",))]


def _ack_records(dsn: str, command_id: str) -> list[str]:
    """Audit rows that record the gateway acknowledgement; exactly one per transmission."""
    rows = _rows(
        dsn,
        "SELECT action FROM audit_events WHERE command_id = %s"
        " AND action IN ('command.dispatched', 'command.acknowledged') ORDER BY seq",
        (command_id,),
    )
    return [r[0] for r in rows]


@pytest.fixture
def harness(pg_dsn: str, tmp_path) -> Iterator[Harness]:
    seed(pg_dsn)
    with connect(pg_dsn) as conn:
        conn.execute("UPDATE devices SET external_ref = %s WHERE id = %s", (ENTITY, LIGHT_ID))
    Stack(pg_dsn, settings_for(pg_dsn), FakeClock()).create_user(
        OWNER_EMAIL, OWNER_PASSWORD, "owner"
    )
    with mock_ha_thread() as mock:
        _make_home_assistant(pg_dsn, f"http://127.0.0.1:{mock.port}", "SMARTHOME_HA_TOKEN")
        settings = settings_for(
            pg_dsn,
            ha_token=SENTINEL_TOKEN,
            ha_allowed_hosts=(f"127.0.0.1:{mock.port}",),
            ha_allow_insecure_local=True,
            device_gateway="simulator",
            ha_profiles_file=_profile_file(tmp_path),
            verify_timeout_s=0.5,
        )
        with LiveServer(create_app(settings)) as live:
            live.wait(
                lambda: live.app.state.control.state.connectivity(LIGHT_ID).value == "online",
                timeout=10,
            )
            yield Harness(pg_dsn, mock, live)


async def _read_until(ws: Any, done: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 10.0
    seen: list[dict[str, Any]] = []
    while True:
        raw = await asyncio.wait_for(ws.recv(), max(0.0, deadline - loop.time()))
        message = json.loads(raw)
        seen.append(message)
        if done(message):
            return seen


async def _run_flow(h: Harness, login: Login, value: bool) -> Flow:
    url = f"ws://127.0.0.1:{h.live.port}{STREAM}"
    headers = [("Origin", HOME_ORIGIN), ("Cookie", f"smarthome_session={login.cookie}")]
    async with ws_connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers) as ws:
        assert ws.subprotocol == SUBPROTOCOL
        snapshot = json.loads(await asyncio.wait_for(ws.recv(), 5))
        status, _, body = await asyncio.to_thread(
            _http,
            h.live.port,
            "POST",
            COMMANDS,
            login,
            {"device_id": LIGHT_ID, "capability": "on_off", "value": value},
        )
        assert status == 202, body
        command_id = body["id"]

        def terminal(message: dict[str, Any]) -> bool:
            if message["type"] != "command.updated":
                return False
            command = message["data"]["command"]
            return command["id"] == command_id and command["status"] in TERMINAL_STATUSES

        messages = await _read_until(ws, terminal)
    return Flow(snapshot, messages, command_id)


def _assert_stream_identity_and_order(flow: Flow) -> None:
    everything = [flow.snapshot, *flow.messages]
    assert flow.snapshot["type"] == "snapshot"
    assert {m["home_id"] for m in everything} == {HOME_ID}
    assert len({m["stream_id"] for m in everything}) == 1
    assert {m["schema_version"] for m in everything} == {1}
    seqs = [m["seq"] for m in everything]
    assert all(a < b for a, b in itertools.pairwise(seqs)), seqs


def _command_statuses(flow: Flow) -> list[str]:
    return [
        m["data"]["command"]["status"]
        for m in flow.messages
        if m["type"] == "command.updated" and m["data"]["command"]["id"] == flow.command_id
    ]


def _assert_public_payloads_are_clean(flow: Flow) -> None:
    serialized = json.dumps([flow.snapshot, *flow.messages])
    assert SENTINEL_TOKEN not in serialized
    assert "ctx-e2e" not in serialized  # HA context ids are internal correlation, never public


def _ha_call_frames(mock: MockHA) -> list[dict[str, Any]]:
    return [f for f in mock.frames if f.get("type") == "call_service"]


def test_websocket_flow_verified_success_is_durable_before_the_ha_effect(harness: Harness) -> None:
    durable_at_send: list[list[str]] = []

    async def reply(mock_, ws, message) -> None:
        # Verify the durable in-flight record exists before the external effect is simulated.
        durable_at_send.append(_dispatching_ids(harness.dsn))
        await ws.send(_ack(message, "ctx-e2e-ok"))
        await mock_.push(_light_event("ctx-e2e-ok", "off"))

    harness.mock.on["call_service"] = reply
    login = _login(harness.live.port)
    flow = asyncio.run(_run_flow(harness, login, value=False))

    _assert_stream_identity_and_order(flow)
    assert flow.snapshot["data"]["config_version"] >= 1
    assert any(d["id"] == LIGHT_ID for d in flow.snapshot["data"]["devices"])
    assert _command_statuses(flow)[-1] == "succeeded"
    assert _command_statuses(flow).count("succeeded") == 1
    assert any(
        m["type"] == "device.view" and m["data"]["device"]["id"] == LIGHT_ID for m in flow.messages
    )
    _assert_public_payloads_are_clean(flow)

    assert durable_at_send and flow.command_id in durable_at_send[0]
    assert _wait(lambda: len(_ack_records(harness.dsn, flow.command_id)) == 1)
    assert len(_ha_call_frames(harness.mock)) == 1  # exactly one transmission
    assert _rows(
        harness.dsn,
        "SELECT status, verification, correlation_id FROM commands WHERE id = %s",
        (flow.command_id,),
    ) == [("succeeded", "correlated", "ctx-e2e-ok")]
    assert _wait(
        lambda: (
            _rows(
                harness.dsn,
                "SELECT count(*) FROM audit_events WHERE command_id = %s AND action = %s",
                (flow.command_id, "command.succeeded"),
            )[0][0]
            == 1
        )
    )


def test_websocket_flow_ack_without_evidence_ends_timed_out(harness: Harness) -> None:
    durable_at_send: list[list[str]] = []

    async def ack_only(mock_, ws, message) -> None:
        durable_at_send.append(_dispatching_ids(harness.dsn))
        await ws.send(_ack(message, "ctx-e2e-silent"))  # acknowledged, device never reports

    harness.mock.on["call_service"] = ack_only
    login = _login(harness.live.port)
    flow = asyncio.run(_run_flow(harness, login, value=True))

    _assert_stream_identity_and_order(flow)
    assert _command_statuses(flow)[-1] == "timed_out"
    last = flow.messages[-1]["data"]["command"]
    assert last["status"] == "timed_out" and "NOT_VERIFIED" in last["reasons"]
    _assert_public_payloads_are_clean(flow)

    assert durable_at_send and flow.command_id in durable_at_send[0]
    assert _ack_records(harness.dsn, flow.command_id) == ["command.dispatched"]
    assert len(_ha_call_frames(harness.mock)) == 1  # the timeout never causes a resend
    # The terminal event is published before its PostgreSQL write (P0-08 projection order), so
    # the row is checked with the bounded wait: the exact final state must arrive, no sooner.
    assert _wait(
        lambda: (
            _rows(
                harness.dsn,
                "SELECT status, verification, correlation_id FROM commands WHERE id = %s",
                (flow.command_id,),
            )
            == [("timed_out", None, "ctx-e2e-silent")]
        )
    ), "the timed_out row never reached PostgreSQL"


def test_websocket_flow_report_before_ack_is_adopted_and_verified(harness: Harness) -> None:
    durable_at_send: list[list[str]] = []

    async def report_then_ack(mock_, ws, message) -> None:
        durable_at_send.append(_dispatching_ids(harness.dsn))
        # The state report carries the context before the acknowledgement that names it.
        await mock_.push(_light_event("ctx-e2e-late", "off"))
        await ws.send(_ack(message, "ctx-e2e-late"))

    harness.mock.on["call_service"] = report_then_ack
    login = _login(harness.live.port)
    flow = asyncio.run(_run_flow(harness, login, value=False))

    _assert_stream_identity_and_order(flow)
    assert _command_statuses(flow)[-1] == "succeeded"
    _assert_public_payloads_are_clean(flow)

    assert durable_at_send and flow.command_id in durable_at_send[0]
    assert _wait(lambda: len(_ack_records(harness.dsn, flow.command_id)) == 1)
    assert len(_ha_call_frames(harness.mock)) == 1
    assert _rows(
        harness.dsn,
        "SELECT status, verification, correlation_id FROM commands WHERE id = %s",
        (flow.command_id,),
    ) == [("succeeded", "correlated", "ctx-e2e-late")]


def _is_terminal_for(command_id: str) -> Callable[[dict[str, Any]], bool]:
    def terminal(message: dict[str, Any]) -> bool:
        if message["type"] != "command.updated":
            return False
        command = message["data"]["command"]
        return command["id"] == command_id and command["status"] in TERMINAL_STATUSES

    return terminal


def _alerts(messages: list[dict[str, Any]], code: str) -> list[dict[str, Any]]:
    """Public alert payloads with the given code, validated against the v1 contract."""
    found = []
    for message in messages:
        if message["type"] == "safety.alert":
            SafetyEvent.model_validate_json(json.dumps(message))  # the public v1 contract
            if message["data"]["alert"]["code"] == code:
                found.append(message["data"]["alert"])
    return found


async def _collect(
    ws: Any, seconds: float, stop: Callable[[dict[str, Any]], bool] | None = None
) -> list[dict[str, Any]]:
    """Read frames for up to ``seconds``; return early when ``stop`` matches a frame."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    seen: list[dict[str, Any]] = []
    while (remaining := deadline - loop.time()) > 0:
        try:
            message = json.loads(await asyncio.wait_for(ws.recv(), remaining))
        except TimeoutError:
            break
        seen.append(message)
        if stop is not None and stop(message):
            break
    return seen


def test_unverified_command_alert_is_raised_and_resolved_over_the_socket(harness: Harness) -> None:
    """A timed-out command raises COMMAND_UNVERIFIED on the public stream. A later verified success
    on the same capability resolves the same alert. Only one active alert exists per capability."""
    replies = iter(["silent", "verified"])

    async def reply(mock_, ws, message) -> None:
        if next(replies) == "silent":
            await ws.send(_ack(message, "ctx-unv-1"))  # acknowledged, never reported
            return
        await ws.send(_ack(message, "ctx-unv-2"))
        await mock_.push(_light_event("ctx-unv-2", "off"))

    harness.mock.on["call_service"] = reply
    login = _login(harness.live.port)

    async def body() -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        url = f"ws://127.0.0.1:{harness.live.port}{STREAM}"
        headers = [("Origin", HOME_ORIGIN), ("Cookie", f"smarthome_session={login.cookie}")]
        async with ws_connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers) as ws:
            snapshot = json.loads(await asyncio.wait_for(ws.recv(), 5))
            messages: list[dict[str, Any]] = []
            ids: list[str] = []
            for value in (True, False):
                status, _, posted = await asyncio.to_thread(
                    _http,
                    harness.live.port,
                    "POST",
                    COMMANDS,
                    login,
                    {"device_id": LIGHT_ID, "capability": "on_off", "value": value},
                )
                assert status == 202, posted
                ids.append(posted["id"])
                messages += await _read_until(ws, _is_terminal_for(ids[-1]))
            messages += await _collect(ws, 1.0)
        return snapshot, messages, ids

    snapshot, messages, ids = asyncio.run(body())
    _assert_stream_identity_and_order(Flow(snapshot, messages, ids[-1]))
    alerts = _alerts(messages, "COMMAND_UNVERIFIED")
    active = [a for a in alerts if a["state"] == "active"]
    resolved = [a for a in alerts if a["state"] == "resolved"]
    assert len(active) == 1, alerts  # deduplicated: one active alert for the capability
    assert (active[0]["device_id"], active[0]["command_id"]) == (LIGHT_ID, ids[0])
    assert len(resolved) == 1 and resolved[0]["id"] == active[0]["id"]
    assert [a["state"] for a in alerts] == ["active", "resolved"]
    serialized = json.dumps(messages)
    assert SENTINEL_TOKEN not in serialized and "ctx-unv" not in serialized
    assert len(_ha_call_frames(harness.mock)) == 2  # one transmission per command


def test_gateway_offline_alert_is_raised_on_disconnect_and_resolved_after_reconnect(
    harness: Harness,
) -> None:
    """The network fails while a command is in flight. The gateway goes OFFLINE (one active
    GATEWAY_OFFLINE alert), reconnects and resynchronizes, and the same alert is resolved. The
    in-flight command is never resent."""

    async def drop_connection(mock_, ws, message) -> None:
        await mock_.drop_all()  # no acknowledgement: the connection is lost after the frame

    harness.mock.on["call_service"] = drop_connection
    login = _login(harness.live.port)

    def resolved(message: dict[str, Any]) -> bool:
        return (
            message["type"] == "safety.alert"
            and message["data"]["alert"]["code"] == "GATEWAY_OFFLINE"
            and message["data"]["alert"]["state"] == "resolved"
        )

    async def body() -> tuple[dict[str, Any], list[dict[str, Any]], str]:
        url = f"ws://127.0.0.1:{harness.live.port}{STREAM}"
        headers = [("Origin", HOME_ORIGIN), ("Cookie", f"smarthome_session={login.cookie}")]
        async with ws_connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers) as ws:
            snapshot = json.loads(await asyncio.wait_for(ws.recv(), 5))
            status, _, posted = await asyncio.to_thread(
                _http,
                harness.live.port,
                "POST",
                COMMANDS,
                login,
                {"device_id": LIGHT_ID, "capability": "on_off", "value": True},
            )
            assert status == 202, posted
            messages = await _read_until(ws, _is_terminal_for(posted["id"]))
            messages += await _collect(ws, 20.0, stop=resolved)
        return snapshot, messages, posted["id"]

    snapshot, messages, command_id = asyncio.run(body())
    _assert_stream_identity_and_order(Flow(snapshot, messages, command_id))
    alerts = _alerts(messages, "GATEWAY_OFFLINE")
    assert [a["state"] for a in alerts] == ["active", "resolved"], alerts
    assert alerts[0]["id"] == alerts[1]["id"]
    assert _command_statuses(Flow(snapshot, messages, command_id))[-1] == "timed_out"
    assert len(_ha_call_frames(harness.mock)) == 1  # the lost command was never resent
    serialized = json.dumps(messages)
    assert SENTINEL_TOKEN not in serialized
