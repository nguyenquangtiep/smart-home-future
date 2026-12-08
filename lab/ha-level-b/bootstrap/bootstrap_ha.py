"""Create the disposable laboratory accounts in a fresh Home Assistant through its public APIs.

Version-specific: every request shape was read from the Home Assistant source at tag 2026.12.0
(components/onboarding/views.py, components/auth/__init__.py, components/auth/login_flow.py,
components/config/auth.py, components/config/auth_provider_homeassistant.py). Runs only inside the
lab runner container, on the internal network. It never prints a password, token or auth code.

Outputs: a non-admin long-lived token written to SMARTHOME_LAB_BOOTSTRAP_OUT/ha-lab-token
(mode 0600), and a sanitized JSON summary on stdout. Owner credentials live only in memory.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import websockets

HA_BASE = os.environ.get("SMARTHOME_LAB_HA_BASE", "https://ha.lab.test")
CA_FILE = os.environ["SMARTHOME_HA_CA_FILE"]
EXPECTED_VERSION = os.environ["SMARTHOME_LAB_HA_VERSION"]
OUT_DIR = Path(os.environ["SMARTHOME_LAB_BOOTSTRAP_OUT"])
CLIENT_ID = f"{HA_BASE}/"  # IndieAuth URL client id; HA checks it against the Host header
REDIRECT_URI = f"{HA_BASE}/"
READY_TIMEOUT_S = 600
TOKEN_FILE = "ha-lab-token"
# Lab-only admin token for the Level B restart test (homeassistant.restart). It is minted from the
# owner session, written with mode 0600 and purged with the lab. The backend never receives it.
ADMIN_TOKEN_FILE = "ha-admin-token"

CONTEXT = ssl.create_default_context(
    cafile=CA_FILE
)  # hostname and certificate verification stay on
OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=CONTEXT)
)


class LabError(RuntimeError):
    """A sanitized failure: it names the step and the status, never a credential."""


def _http(
    method: str,
    path: str,
    *,
    json_body: Any = None,
    form: dict[str, str] | None = None,
    token: str | None = None,
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{HA_BASE}{path}", data=data, method=method, headers=headers)
    try:
        with OPENER.open(request, timeout=30) as response:
            raw = response.read()
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as err:
        return err.code, None  # body deliberately dropped: it may echo input


def _expect(status: int, expected: int, step: str) -> None:
    if status != expected:
        raise LabError(f"{step}: HTTP {status}, expected {expected}")


def wait_until_ready() -> None:
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            status, _ = _http("GET", "/api/onboarding")
            if status == 200:
                return
        except (urllib.error.URLError, OSError, ssl.SSLError):
            pass
        time.sleep(3)
    raise LabError("Home Assistant did not become ready within the bounded wait")


def _new_secret(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4)}"


def onboard_owner() -> tuple[str, str]:
    status, steps = _http("GET", "/api/onboarding")
    _expect(status, 200, "onboarding status")
    if any(step.get("done") for step in steps or []):
        raise LabError("onboarding is already partly done: the runtime directory must be fresh")

    owner_name = _new_secret("shf-lab-owner")
    owner_password = secrets.token_urlsafe(24)
    status, body = _http(
        "POST",
        "/api/onboarding/users",
        json_body={
            "name": "SHF Lab Owner",
            "username": owner_name,
            "password": owner_password,
            "client_id": CLIENT_ID,
            "language": "en",
        },
    )
    _expect(status, 200, "onboarding user step")
    status, tokens = _http(
        "POST",
        "/auth/token",
        form={
            "grant_type": "authorization_code",
            "code": body["auth_code"],
            "client_id": CLIENT_ID,
        },
    )
    _expect(status, 200, "owner token exchange")
    owner_token = tokens["access_token"]

    for step, path, payload in (
        ("core_config", "/api/onboarding/core_config", None),
        ("analytics", "/api/onboarding/analytics", None),
        (
            "integration",
            "/api/onboarding/integration",
            {"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI},
        ),
    ):
        status, _ = _http("POST", path, json_body=payload, token=owner_token)
        _expect(status, 200, f"onboarding {step} step")

    status, steps = _http("GET", "/api/onboarding")
    _expect(status, 200, "onboarding status after steps")
    if not all(step.get("done") for step in steps or []):
        raise LabError("onboarding finished with a step still open")
    return owner_token, tokens["refresh_token"]


async def _ws_session(token: str):
    connection = await websockets.connect(
        HA_BASE.replace("https://", "wss://") + "/api/websocket",
        ssl=CONTEXT,
        max_size=2**22,
        open_timeout=30,
    )
    hello = json.loads(await connection.recv())
    if hello.get("type") != "auth_required":
        raise LabError("websocket: unexpected greeting")
    await connection.send(json.dumps({"type": "auth", "access_token": token}))
    if json.loads(await connection.recv()).get("type") != "auth_ok":
        raise LabError("websocket: authentication refused")
    return connection


async def _ws_call(connection, message_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    await connection.send(json.dumps({"id": message_id, **payload}))
    while True:
        reply = json.loads(await connection.recv())
        if reply.get("id") == message_id:
            return reply


async def create_non_admin(owner_token: str) -> tuple[str, str, str]:
    name = _new_secret("shf-lab-backend")
    password = secrets.token_urlsafe(24)
    connection = await _ws_session(owner_token)
    try:
        # system-users is the standard non-admin group (auth/const.py, HA 2026.12.0). A user
        # with no group reads no entities, so the group is set explicitly; it is not admin.
        created = await _ws_call(
            connection,
            1,
            {
                "type": "config/auth/create",
                "name": name,
                "group_ids": ["system-users"],
            },
        )
        if not created.get("success"):
            raise LabError("config/auth/create refused")
        user_id = created["result"]["user"]["id"]
        linked = await _ws_call(
            connection,
            2,
            {
                "type": "config/auth_provider/homeassistant/create",
                "user_id": user_id,
                "username": name,
                "password": password,
            },
        )
        if not linked.get("success"):
            raise LabError("config/auth_provider/homeassistant/create refused")
    finally:
        await connection.close()
    return user_id, name, password


def login_non_admin(username: str, password: str) -> str:
    status, flow = _http(
        "POST",
        "/auth/login_flow",
        json_body={
            "client_id": CLIENT_ID,
            "handler": ["homeassistant", None],
            "redirect_uri": REDIRECT_URI,
        },
    )
    _expect(status, 200, "login flow start")
    status, result = _http(
        "POST",
        f"/auth/login_flow/{flow['flow_id']}",
        json_body={
            "client_id": CLIENT_ID,
            "username": username,
            "password": password,
        },
    )
    _expect(status, 200, "login flow submit")
    if result.get("type") != "create_entry":
        raise LabError("login flow did not create an entry")
    status, tokens = _http(
        "POST",
        "/auth/token",
        form={
            "grant_type": "authorization_code",
            "code": result["result"],
            "client_id": CLIENT_ID,
        },
    )
    _expect(status, 200, "non-admin token exchange")
    return tokens["access_token"]


async def mint_and_verify_long_lived(session_token: str, user_id: str) -> str:
    connection = await _ws_session(session_token)
    try:
        current = await _ws_call(connection, 1, {"type": "auth/current_user"})
        identity = current.get("result") or {}
        if identity.get("id") != user_id or identity.get("is_admin") is not False:
            raise LabError("identity check failed: expected this laboratory user, non-admin")
        minted = await _ws_call(
            connection,
            2,
            {
                "type": "auth/long_lived_access_token",
                "lifespan": 1,
                "client_name": _new_secret("shf-lab-token"),
            },
        )
        if not minted.get("success"):
            raise LabError("auth/long_lived_access_token refused")
        long_lived = minted["result"]
    finally:
        await connection.close()

    # The new token must authenticate, read states, and be refused for admin-only commands.
    connection = await _ws_session(long_lived)
    try:
        states = await _ws_call(connection, 1, {"type": "get_states"})
        if not states.get("success"):
            raise LabError("long-lived token cannot read states")
        admin_only = await _ws_call(connection, 2, {"type": "config/auth/list"})
        if admin_only.get("success"):
            raise LabError("non-admin token was allowed an admin command")
    finally:
        await connection.close()
    return long_lived


async def mint_lab_admin_token(owner_token: str) -> str:
    connection = await _ws_session(owner_token)
    try:
        current = await _ws_call(connection, 1, {"type": "auth/current_user"})
        if (current.get("result") or {}).get("is_admin") is not True:
            raise LabError("owner session is not admin")
        minted = await _ws_call(
            connection,
            2,
            {
                "type": "auth/long_lived_access_token",
                "lifespan": 1,
                "client_name": _new_secret("shf-lab-admin"),
            },
        )
        if not minted.get("success"):
            raise LabError("admin long-lived token refused")
        return minted["result"]
    finally:
        await connection.close()


def write_token(token: str, name: str = TOKEN_FILE) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / name
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(token)


def main() -> int:
    try:
        wait_until_ready()
        owner_token, owner_refresh = onboard_owner()
        status, config = _http("GET", "/api/config", token=owner_token)
        _expect(status, 200, "version check")
        if config.get("version") != EXPECTED_VERSION:
            raise LabError(
                f"version mismatch: running {config.get('version')}, pinned {EXPECTED_VERSION}"
            )
        user_id, username, password = asyncio.run(create_non_admin(owner_token))
        session_token = login_non_admin(username, password)
        long_lived = asyncio.run(mint_and_verify_long_lived(session_token, user_id))
        write_token(long_lived)
        write_token(asyncio.run(mint_lab_admin_token(owner_token)), ADMIN_TOKEN_FILE)
        # Revoke the temporary owner session only after every owner call is finished.
        _http("POST", "/auth/revoke", form={"token": owner_refresh, "action": "revoke"})
    except (LabError, KeyError, TypeError) as exc:
        print(json.dumps({"bootstrap": "failed", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "bootstrap": "ok",
                "ha_version": EXPECTED_VERSION,
                "onboarding": "complete",
                "non_admin_verified": True,
                "token_file": TOKEN_FILE,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
