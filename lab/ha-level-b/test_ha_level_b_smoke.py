"""S2-10 Level B smoke test: a real pinned Home Assistant, reached over WSS with the lab CA.

Not collected by the default test run (pytest testpaths = tests). It runs only when the lab is
explicitly opted in and every variable is set. Nothing here prints the token or a raw frame.
"""

import asyncio
import json
import os
import ssl

import pytest

OPT_IN = os.environ.get("SMARTHOME_LAB_OPT_IN") == "1"
URL = os.environ.get("SMARTHOME_LAB_HA_URL", "")
CA_FILE = os.environ.get("SMARTHOME_HA_CA_FILE", "")
TOKEN = os.environ.get("SMARTHOME_HA_TOKEN", "")

pytestmark = pytest.mark.skipif(
    not (OPT_IN and URL and CA_FILE and TOKEN),
    reason="Level B lab not opted in (SMARTHOME_LAB_OPT_IN=1 and URL, CA and token set)",
)


async def _session() -> list[dict]:
    from websockets.asyncio.client import connect

    context = ssl.create_default_context(cafile=CA_FILE)  # hostname verification stays on
    async with connect(URL, ssl=context, max_size=2**22) as ws:
        hello = json.loads(await ws.recv())
        assert hello["type"] == "auth_required"
        await ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
        auth = json.loads(await ws.recv())
        assert auth["type"] == "auth_ok", "non-admin lab account was refused"
        await ws.send(json.dumps({"id": 1, "type": "get_states"}))
        reply = json.loads(await ws.recv())
        assert reply["success"] is True
        return reply["result"]


def test_wss_with_lab_ca_auth_and_demo_snapshot() -> None:
    states = asyncio.run(asyncio.wait_for(_session(), 30))
    lights = [s["entity_id"] for s in states if s["entity_id"].startswith("light.")]
    assert lights, "the demo integration should expose at least one light entity"
