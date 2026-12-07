"""S2-10 Level B protocol checks against a real pinned Home Assistant through the TLS proxy.

Not collected by the default test run (pytest testpaths = tests). When the laboratory is opted in
(SMARTHOME_LAB_OPT_IN=1) every prerequisite is mandatory: a missing one fails the run instead of
skipping, so a green result always means these checks really executed. Nothing here prints the token
or a raw frame. This is protocol evidence only; Backend integration is covered separately.
"""

import asyncio
import json
import os
import ssl
import time

import pytest

OPT_IN = os.environ.get("SMARTHOME_LAB_OPT_IN") == "1"
URL = os.environ.get("SMARTHOME_LAB_HA_URL", "")
CA_FILE = os.environ.get("SMARTHOME_HA_CA_FILE", "")
TOKEN = os.environ.get("SMARTHOME_HA_TOKEN", "")

if not OPT_IN:
    pytest.skip("Level B lab not opted in (SMARTHOME_LAB_OPT_IN=1)", allow_module_level=True)
for name, value in (
    ("SMARTHOME_LAB_HA_URL", URL),
    ("SMARTHOME_HA_CA_FILE", CA_FILE),
    ("SMARTHOME_HA_TOKEN", TOKEN),
):
    if not value:
        raise RuntimeError(
            f"Level B lab opted in but {name} is missing: the run must fail, not skip"
        )


async def _connect(token: str):
    from websockets.asyncio.client import connect

    context = ssl.create_default_context(cafile=CA_FILE)  # hostname and chain verification stay on
    connection = await connect(URL, ssl=context, max_size=2**22, open_timeout=30)
    hello = json.loads(await connection.recv())
    assert hello["type"] == "auth_required"
    await connection.send(json.dumps({"type": "auth", "access_token": token}))
    return connection, json.loads(await connection.recv())


async def _authenticated_states() -> list[dict]:
    connection, auth = await _connect(TOKEN)
    try:
        assert auth["type"] == "auth_ok", "the non-admin laboratory token was refused"
        await connection.send(json.dumps({"id": 1, "type": "get_states"}))
        reply = json.loads(await connection.recv())
        assert reply["success"] is True
        return reply["result"]
    finally:
        await connection.close()


async def _rejected_token_reply() -> dict:
    connection, auth = await _connect("not-a-real-token")
    try:
        return auth
    finally:
        await connection.close()


async def _system_trust_store_connect() -> None:
    from websockets.asyncio.client import connect

    context = ssl.create_default_context()  # the public trust store must not trust the lab CA
    connection = await connect(URL, ssl=context, open_timeout=30)
    await connection.close()


def _wait_for_demo_lights(timeout_s: float = 120.0, interval_s: float = 5.0) -> list[dict]:
    """Bounded wait: demo entities appear after the platforms finish loading."""
    deadline = time.monotonic() + timeout_s
    while True:
        states = asyncio.run(asyncio.wait_for(_authenticated_states(), 60))
        if any(state["entity_id"].startswith("light.") for state in states):
            return states
        if time.monotonic() >= deadline:
            return states
        time.sleep(interval_s)


def test_wss_with_lab_ca_non_admin_token_and_demo_snapshot() -> None:
    states = _wait_for_demo_lights()
    lights = [state["entity_id"] for state in states if state["entity_id"].startswith("light.")]
    domains = sorted({state["entity_id"].split(".", 1)[0] for state in states})
    assert lights, (
        f"no light entity after the bounded wait; {len(states)} states, domains: {domains}"
    )


def test_invalid_token_is_refused() -> None:
    reply = asyncio.run(asyncio.wait_for(_rejected_token_reply(), 60))
    assert reply["type"] == "auth_invalid"


def test_certificate_not_trusted_by_the_public_store_is_refused() -> None:
    with pytest.raises(ssl.SSLCertVerificationError):
        asyncio.run(asyncio.wait_for(_system_trust_store_connect(), 60))
