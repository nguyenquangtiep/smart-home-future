"""Security headers on every API response (Phase 7A, D-7A-3).

CSP is deliberately absent until Phase 7B.
"""

import asyncio
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from smarthome.api.main import create_app
from smarthome.api.security_headers import SecurityHeaders
from smarthome.core.config import Settings

EXPECTED = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
}


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(_env_file=None, environment="test", dev_identity_enabled=True)
    with TestClient(create_app(settings), headers={"X-Dev-User": "user-owner"}) as c:
        yield c


def _assert_expected_headers(headers: dict[str, str]) -> None:
    for name, value in EXPECTED.items():
        assert headers.get(name) == value, name
    assert "content-security-policy" not in headers


def test_successful_response_carries_the_three_headers(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    _assert_expected_headers(dict(resp.headers))


def test_not_found_response_carries_the_three_headers(client: TestClient) -> None:
    resp = client.get("/no-such-route")
    assert resp.status_code == 404
    _assert_expected_headers(dict(resp.headers))


def test_unauthenticated_api_response_carries_the_three_headers() -> None:
    settings = Settings(_env_file=None, environment="test", dev_identity_enabled=False)
    with TestClient(create_app(settings)) as anonymous:
        resp = anonymous.get("/api/v1/homes/home-demo/devices")
    assert resp.status_code in (401, 403, 404)
    _assert_expected_headers(dict(resp.headers))


def test_header_already_set_by_a_route_is_not_overwritten() -> None:
    async def framed(_request: object) -> PlainTextResponse:
        return PlainTextResponse("ok", headers={"X-Frame-Options": "SAMEORIGIN"})

    app = SecurityHeaders(Starlette(routes=[Route("/framed", framed)]))
    with TestClient(app) as c:
        resp = c.get("/framed")
    assert resp.headers["x-frame-options"] == "SAMEORIGIN"
    assert resp.headers["x-content-type-options"] == "nosniff"


def test_non_http_scopes_pass_through_untouched() -> None:
    seen: list[str] = []

    async def inner(scope: dict, receive: object, send: object) -> None:
        seen.append(scope["type"])

    asyncio.run(SecurityHeaders(inner)({"type": "lifespan"}, None, None))  # type: ignore[arg-type]
    assert seen == ["lifespan"]
