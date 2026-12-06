"""Isolated mock Home Assistant WebSocket server for S2-06 Level A tests.

A real ``websockets`` server on a loopback address (optionally with a synthetic test certificate
from ``tests/fixtures/tls``). It speaks the documented HA wire protocol with scriptable
deviations. It is *not* Home Assistant: passing tests against it is Level A evidence only.
Every token used with it is a synthetic sentinel.
"""

import asyncio
import json
import logging
import ssl
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve

TLS_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "tls"
CA_FILE = str(TLS_DIR / "ca.pem")
SENTINEL_TOKEN = "sentinel-ha-token-5a4b3c2d"  # synthetic, never a real credential
HA_VERSION = "2026.10.0"  # synthetic, mirrors the documentation example

# The mock server's own wire log would contain the synthetic auth frame; keep it quiet so the
# tests can assert that nothing of the client under test logs a token or a frame.
_SERVER_LOG = logging.getLogger("tests.ha_mock.server")
_SERVER_LOG.setLevel(logging.ERROR)


def server_tls(name: str = "ha") -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(TLS_DIR / f"{name}.pem", TLS_DIR / f"{name}.key")
    return context


def entity(entity_id: str, state: str, updated: str, **attributes: Any) -> dict[str, Any]:
    return {
        "entity_id": entity_id,
        "state": state,
        "attributes": attributes,
        "last_changed": updated,
        "last_updated": updated,
        "context": {"id": f"ctx-{entity_id}-{updated[-5:-3]}", "parent_id": None, "user_id": None},
    }


def state_changed(sub_id: int, entity_id: str, new_state: dict[str, Any] | None, fired: str) -> str:
    return json.dumps(
        {
            "id": sub_id,
            "type": "event",
            "event": {
                "event_type": "state_changed",
                "data": {"entity_id": entity_id, "old_state": None, "new_state": new_state},
                "origin": "LOCAL",
                "time_fired": fired,
                "context": {"id": "ctx-event", "parent_id": None, "user_id": None},
            },
        }
    )


Handler = Callable[["MockHA", ServerConnection, dict[str, Any]], Awaitable[None]]


class MockHA:
    """Scriptable mock. Knobs are plain attributes; ``on[type]`` overrides a command handler."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        tls: ssl.SSLContext | None = None,
        token: str = SENTINEL_TOKEN,
        redirect_to: str | None = None,
    ) -> None:
        self.host = host
        self.tls = tls
        self.token = token
        self.redirect_to = redirect_to
        self.states: list[dict[str, Any]] = [
            entity("light.living", "on", "2026-12-06T08:00:00+00:00", brightness=128),
            entity("sensor.temp", "21.5", "2026-12-06T08:00:00+00:00"),
        ]
        self.auth_mode = "ok"  # ok | invalid | skip_required | garbage | silent | wrong_type
        self.subscribe_mode = "ok"  # ok | unauthorized | silent | error
        self.pong_mode = "ok"  # ok | none | wrong_id | result
        self.events_before_snapshot: list[Callable[[int], str]] = []
        self.events_after_snapshot: list[Callable[[int], str]] = []
        self.snapshot_override: Any = None
        self.snapshot_delay_s = 0.0
        self.temperature_unit: str | None = "°C"  # get_config unit_system; None → error
        self.on: dict[str, Handler] = {}
        # observations
        self.connections = 0
        self.open = 0
        self.hosts: list[str | None] = []
        self.frames: list[dict[str, Any]] = []  # every client frame after the upgrade
        self.raw_frames: list[str] = []
        self.sub_id: int | None = None
        self.server: Server | None = None
        self.port = 0
        self.live: list[ServerConnection] = []

    async def __aenter__(self) -> "MockHA":
        self.server = await serve(
            self._handler,
            self.host,
            0,
            ssl=self.tls,
            compression=None,
            ping_interval=None,
            max_size=None,
            process_request=self._process_request,
            logger=_SERVER_LOG,
        )
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()

    def _process_request(self, connection: ServerConnection, request: Any) -> Any:
        self.hosts.append(request.headers.get("Host"))
        if self.redirect_to is not None:
            response = connection.respond(HTTPStatus.FOUND, "")
            response.headers["Location"] = self.redirect_to
            return response
        return None

    async def push(self, build: Callable[[int], str]) -> None:
        """Send a server-initiated frame (e.g. a live state_changed) to every live connection."""
        assert self.sub_id is not None
        for ws in list(self.live):
            await ws.send(build(self.sub_id))

    async def drop_all(self) -> None:
        """Abruptly close every live connection (simulates a network loss)."""
        for ws in list(self.live):
            ws.transport.abort()

    async def _recv(self, ws: ServerConnection) -> dict[str, Any]:
        raw = await ws.recv()
        assert isinstance(raw, str)
        self.raw_frames.append(raw)
        message = json.loads(raw)
        self.frames.append(message)
        return message

    async def _handler(self, ws: ServerConnection) -> None:
        self.connections += 1
        self.open += 1
        self.live.append(ws)
        try:
            await self._session(ws)
        except Exception:  # noqa: S110 - connection closed by the client under test
            pass
        finally:
            self.open -= 1
            self.live.remove(ws)

    async def _session(self, ws: ServerConnection) -> None:
        mode = self.auth_mode
        if mode == "silent":
            await ws.wait_closed()
            return
        if mode == "garbage":
            await ws.send("not json")
            await ws.wait_closed()
            return
        if mode == "wrong_type":
            await ws.send(json.dumps({"type": "result", "id": 1, "success": True}))
            await ws.wait_closed()
            return
        if mode != "skip_required":
            await ws.send(json.dumps({"type": "auth_required", "ha_version": HA_VERSION}))
        auth = await self._recv(ws)
        if mode == "invalid" or auth.get("access_token") != self.token:
            await ws.send(json.dumps({"type": "auth_invalid", "message": f"bad {auth}"}))
            await ws.close()
            return
        await ws.send(json.dumps({"type": "auth_ok", "ha_version": HA_VERSION}))
        while True:
            message = await self._recv(ws)
            kind = message.get("type")
            if kind in self.on:
                await self.on[kind](self, ws, message)
            elif kind == "subscribe_events":
                await self._subscribe(ws, message)
            elif kind == "get_states":
                await self._get_states(ws, message)
            elif kind == "ping":
                await self._pong(ws, message)
            elif kind == "get_config":
                await self._get_config(ws, message)
            elif kind == "call_service":
                await ws.send(
                    json.dumps(
                        {
                            "id": message["id"],
                            "type": "result",
                            "success": True,
                            "result": {"context": {"id": "ctx-call", "parent_id": None}},
                        }
                    )
                )

    async def _subscribe(self, ws: ServerConnection, message: dict[str, Any]) -> None:
        self.sub_id = message["id"]
        mode = self.subscribe_mode
        if mode == "silent":
            return
        if mode in ("unauthorized", "error"):
            code = "unauthorized" if mode == "unauthorized" else "home_assistant_error"
            await ws.send(
                json.dumps(
                    {
                        "id": message["id"],
                        "type": "result",
                        "success": False,
                        "error": {"code": code, "message": "secret detail sk-should-not-leak"},
                    }
                )
            )
            return
        await ws.send(
            json.dumps({"id": message["id"], "type": "result", "success": True, "result": None})
        )

    async def _get_states(self, ws: ServerConnection, message: dict[str, Any]) -> None:
        assert self.sub_id is not None
        for build in self.events_before_snapshot:
            await ws.send(build(self.sub_id))
        if self.snapshot_delay_s:
            try:  # a slow snapshot that still notices the client closing
                await asyncio.wait_for(ws.wait_closed(), self.snapshot_delay_s)
                return
            except TimeoutError:
                pass
        result = self.states if self.snapshot_override is None else self.snapshot_override
        await ws.send(
            json.dumps({"id": message["id"], "type": "result", "success": True, "result": result})
        )
        for build in self.events_after_snapshot:
            await ws.send(build(self.sub_id))

    async def _get_config(self, ws: ServerConnection, message: dict[str, Any]) -> None:
        if self.temperature_unit is None:
            reply = {
                "id": message["id"],
                "type": "result",
                "success": False,
                "error": {"code": "unknown_command", "message": "no config"},
            }
        else:
            reply = {
                "id": message["id"],
                "type": "result",
                "success": True,
                "result": {"unit_system": {"temperature": self.temperature_unit}},
            }
        await ws.send(json.dumps(reply))

    async def _pong(self, ws: ServerConnection, message: dict[str, Any]) -> None:
        mode = self.pong_mode
        if mode == "none":
            return
        if mode == "wrong_id":
            await ws.send(json.dumps({"id": message["id"] + 1000, "type": "pong"}))
            return
        if mode == "result":
            await ws.send(json.dumps({"id": message["id"], "type": "result", "success": True}))
            return
        await ws.send(json.dumps({"id": message["id"], "type": "pong"}))

    def saw_token(self) -> bool:
        return any(self.token in raw for raw in self.raw_frames)
