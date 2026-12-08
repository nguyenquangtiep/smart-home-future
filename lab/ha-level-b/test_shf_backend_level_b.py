"""S2-10 Level B: the Smart Home Future backend against the laboratory Home Assistant.

Path under test: authenticated REST (session cookie, CSRF header, Origin) -> ControlService ->
PostgreSQL -> HomeAssistantGateway -> real Home Assistant -> state_changed -> verification ->
Event Hub -> a network WebSocket client. Opt-in only (SMARTHOME_LAB_OPT_IN=1); a missing
prerequisite fails the run instead of skipping it.
"""

import asyncio
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import uuid

import psycopg
import pytest
from websockets.asyncio.client import connect

from smarthome.control.commands import TERMINAL

OPT_IN = os.environ.get("SMARTHOME_LAB_OPT_IN") == "1"
CA_FILE = os.environ.get("SMARTHOME_HA_CA_FILE", "")
OWNER_PASSWORD = os.environ.get("SMARTHOME_LAB_OWNER_PASSWORD", "")
HA_TOKEN = os.environ.get("SMARTHOME_HA_TOKEN", "")
DATABASE_URL = os.environ.get("SMARTHOME_LAB_DATABASE_URL", "")
ORIGIN = "https://shf.lab.test"
HOME = "home-lab"
DEVICE = "dev-lab-light"
OWNER_EMAIL = "user-lab-owner@demo.invalid"
SUBPROTOCOL = "smarthome.realtime.v1"
COMMAND_WAIT_S = 90

if not OPT_IN:
    pytest.skip("Level B lab not opted in (SMARTHOME_LAB_OPT_IN=1)", allow_module_level=True)
for name, value in (
    ("SMARTHOME_HA_CA_FILE", CA_FILE),
    ("SMARTHOME_LAB_OWNER_PASSWORD", OWNER_PASSWORD),
    ("SMARTHOME_HA_TOKEN", HA_TOKEN),
    ("SMARTHOME_LAB_DATABASE_URL", DATABASE_URL),
):
    if not value:
        raise RuntimeError(
            f"Level B backend lab opted in but {name} is missing: must fail, not skip"
        )


def _call(method: str, path: str, body: dict | None = None, headers: dict | None = None):
    """One HTTPS request through the lab CA, without any proxy. Returns (status, headers, body)."""
    context = ssl.create_default_context(cafile=CA_FILE)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context)
    )
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        ORIGIN + path,
        data=data,
        method=method,
        headers={"Origin": ORIGIN, "Content-Type": "application/json", **(headers or {})},
    )
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def _login() -> tuple[str, str]:
    status, headers, raw = _call(
        "POST", "/api/v1/auth/login", {"email": OWNER_EMAIL, "password": OWNER_PASSWORD}
    )
    assert status == 200, f"login refused with HTTP {status}"
    cookie = next(
        value.split(";", 1)[0]
        for value in headers.get_all("Set-Cookie") or []
        if value.startswith("smarthome_session=")
    )
    return cookie, json.loads(raw)["csrf_token"]


async def _stream_and_command(cookie: str, csrf: str, target: bool) -> dict:
    context = ssl.create_default_context(cafile=CA_FILE)
    socket = await connect(
        f"wss://shf.lab.test/api/v1/homes/{HOME}/stream",
        ssl=context,
        subprotocols=[SUBPROTOCOL],
        additional_headers={"Cookie": cookie, "Origin": ORIGIN},
        open_timeout=30,
    )
    messages: list[dict] = []
    try:
        snapshot = json.loads(await asyncio.wait_for(socket.recv(), 30))
        messages.append(snapshot)
        assert snapshot["type"] == "snapshot", snapshot["type"]
        assert snapshot["home_id"] == HOME

        status, _, raw = _call(
            "POST",
            f"/api/v1/homes/{HOME}/commands",
            {"device_id": DEVICE, "capability": "on_off", "value": target},
            headers={
                "Cookie": cookie,
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid.uuid4()),
            },
        )
        assert status == 202, f"command refused with HTTP {status}"
        command_id = json.loads(raw)["id"]

        deadline = time.monotonic() + COMMAND_WAIT_S
        terminal = None
        while terminal is None:
            remaining = deadline - time.monotonic()
            assert remaining > 0, "no terminal command.updated within the wait"
            message = json.loads(await asyncio.wait_for(socket.recv(), remaining))
            messages.append(message)
            if message["type"] == "command.updated":
                command = message["data"]["command"]
                if command["id"] == command_id and command["status"] in TERMINAL:
                    terminal = command["status"]
        return {"command_id": command_id, "terminal": terminal, "messages": messages}
    finally:
        await socket.close()


def _wait_until_online(cookie: str, timeout_s: float = 150.0) -> None:
    """A gateway in reconnect backoff refuses commands (409) until it is synchronized again.

    After a Home Assistant restart the backoff can last up to 60 s (full jitter). The test waits for
    the demo light to be ONLINE instead of sending into a refusal."""
    deadline = time.monotonic() + timeout_s
    while True:
        status, _, raw = _call("GET", f"/api/v1/homes/{HOME}/devices", headers={"Cookie": cookie})
        if status == 200 and any(
            d["id"] == DEVICE and d.get("connectivity") == "online" for d in json.loads(raw)
        ):
            return
        assert time.monotonic() < deadline, f"demo light not ONLINE within {timeout_s:.0f} s"
        time.sleep(2)


def test_rest_command_reaches_home_assistant_and_streams_a_verified_outcome() -> None:
    cookie, csrf = _login()
    _wait_until_online(cookie)
    status, _, raw = _call("GET", f"/api/v1/homes/{HOME}/devices", headers={"Cookie": cookie})
    assert status == 200, f"device list refused with HTTP {status}"
    device = next(d for d in json.loads(raw) if d["id"] == DEVICE)
    current = next(c for c in device["capabilities"] if c["kind"] == "on_off")["value"]
    assert current in (True, False), f"demo light has no usable on_off value: {current}"

    result = asyncio.run(asyncio.wait_for(_stream_and_command(cookie, csrf, current is False), 150))

    assert result["terminal"] == "succeeded", f"terminal command status: {result['terminal']}"
    messages = result["messages"]
    sequences = [m["seq"] for m in messages]
    assert sequences == sorted(set(sequences)), "stream sequence is not strictly increasing"
    assert len({m["stream_id"] for m in messages}) == 1, "one stream must carry one stream id"
    assert all(m["home_id"] == HOME for m in messages), "a message crossed a home boundary"
    assert any(
        m["type"] == "device.view" and m["data"]["device"]["id"] == DEVICE for m in messages
    ), "no device.view for the commanded light"

    status, _, raw = _call(
        "GET", f"/api/v1/homes/{HOME}/commands/{result['command_id']}", headers={"Cookie": cookie}
    )
    assert status == 200 and json.loads(raw)["status"] == "succeeded"
    # The durable record: exactly one row for the command, with the terminal status.
    with psycopg.connect(DATABASE_URL) as connection:
        rows = connection.execute(
            "SELECT status, home_id, device_id FROM commands WHERE id = %s",
            (result["command_id"],),
        ).fetchall()
    assert rows == [("succeeded", HOME, DEVICE)], f"durable command record: {rows}"
    exposed = json.dumps(messages) + raw.decode()
    assert HA_TOKEN not in exposed, "the Home Assistant token leaked into a public message"
    assert cookie.split("=", 1)[1] not in exposed, "the session cookie leaked into a public message"
