"""Adds three low-risk HTTP security headers to every response.

Scope is deliberately small (Phase 7A, owner decision D-7A-3):

- ``X-Content-Type-Options: nosniff`` stops browsers from guessing a different content type.
- ``X-Frame-Options: DENY`` stops other sites from framing the application (clickjacking).
- ``Referrer-Policy: strict-origin-when-cross-origin`` keeps full URLs out of cross-site requests.

A Content-Security-Policy is intentionally not set here. The 3D scene and inline styles need an
inventory first; that work belongs to Phase 7B.

The middleware is pure ASGI so it also covers responses produced before the routing layer runs,
such as the startup gate's 503. A header that a route already set is left unchanged.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
)


class SecurityHeaders:
    """ASGI middleware that appends ``SECURITY_HEADERS`` to HTTP responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                _add_missing_headers(message)
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _add_missing_headers(message: Message) -> None:
    headers: list[tuple[bytes, bytes]] = list(message.get("headers", []))
    present = {name.lower() for name, _ in headers}
    for name, value in SECURITY_HEADERS:
        if name not in present:
            headers.append((name, value))
    message["headers"] = headers
