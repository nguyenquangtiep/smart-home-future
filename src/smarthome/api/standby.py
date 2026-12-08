"""Standby gate for a starting instance (zero-downtime deployments).

A new instance can start while the previous one still serves traffic and holds the database
instance lock. Until it holds the lock itself, this instance must not run commands, recovery or
the demo seed. ``StartupGate`` lets only the health check through; every other HTTP request gets
503 and every WebSocket handshake is refused, so no command runs before exclusive ownership.
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

STARTING_MESSAGE = "Máy chủ đang khởi động; thử lại sau ít giây."


class StartupGate:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        state = scope["app"].state
        if getattr(state, "ready", True) or (
            scope["type"] == "http" and scope["path"] == "/health"
        ):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            # Close before accept: the handshake is refused (HTTP 403) and no stream starts.
            await send({"type": "websocket.close", "code": 1013})
            return
        response = JSONResponse(
            {"detail": {"code": "STARTING", "message": STARTING_MESSAGE}},
            status_code=503,
            headers={"Retry-After": "5"},
        )
        await response(scope, receive, send)
