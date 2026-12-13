"""Phase 6C.2: concurrent, delayed and out-of-order turns through the planning route (ADR 0016, 12).

The requests run inside the application's own event loop (the test client's portal), through
httpx's ASGI transport, so each request takes the real route. Ordering is controlled by threading
events set inside the planner, never by sleeps. The guarantee tested here is the in-process one: a
single process and a single revision store. Multi-process and PostgreSQL guarantees are not tested
here and remain release requirements.
"""

import asyncio
import threading
import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_eval_6c import _use_provider
from tests.unit.test_context_working_memory_6c import (
    OWNER,
    FakeClock,
)
from tests.unit.test_conversational_contract import ORIGIN
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.planner import CONTEXT_STALE
from smarthome.demo_home import HOME_ID

client = _contract_client
PLAN_PATH = f"/api/v1/homes/{HOME_ID}/plans"


def _body(message: str, prior: dict[str, Any] | None) -> dict[str, Any]:
    body: dict[str, Any] = {"message": message, "history": []}
    if prior is not None:
        body["context"] = prior["context"]
        body["context_token"] = prior["context_token"]
    return body


def _codes(reply: dict[str, Any]) -> list[str]:
    return list(reply.get("guardrails", []))


async def _post_all(app: Any, requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers=OWNER) as http:
        responses = await asyncio.gather(*(http.post(PLAN_PATH, json=body) for body in requests))
    for response in responses:
        assert response.status_code == 200, response.text
    return [response.json() for response in responses]


def _prepare(client: TestClient) -> dict[str, Any]:
    """One accepted first turn, so there is a context token to race over."""
    client.app.state.context_clock = FakeClock(time.time())
    client.app.state.planner_provider = None
    _use_provider(client, None)
    first = client.portal.call(
        _post_all, client.app, [_body("Bật đèn phòng khách giúp tôi.", None)]
    )[0]
    return {"context": first["context"], "context_token": first["context_token"]}


def test_two_concurrent_requests_with_one_token_have_exactly_one_winner(
    client: TestClient,
) -> None:  # noqa: F811
    prior = _prepare(client)
    commands_before = _commands(client)
    first, second = client.portal.call(
        _post_all,
        client.app,
        [_body("Ừ, làm đi.", prior), _body("Thôi, hủy đi.", prior)],
    )
    stale = [reply for reply in (first, second) if CONTEXT_STALE in _codes(reply)]
    winners = [reply for reply in (first, second) if CONTEXT_STALE not in _codes(reply)]
    assert len(stale) == 1 and len(winners) == 1
    assert _commands(client) == commands_before


def test_a_request_delayed_in_planning_cannot_be_overtaken_into_a_second_plan(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: F811
    """Request A has consumed the revision and is still planning. A second request with the same
    token completes first and is refused. When A finishes it is the only accepted turn."""
    from smarthome.api.routes import plans as plans_route  # noqa: PLC0415

    prior = _prepare(client)
    real = plans_route.plan_request
    entered = threading.Event()
    release = threading.Event()

    def gated(*args: Any, **kwargs: Any) -> Any:
        entered.set()
        release.wait(10)
        return real(*args, **kwargs)

    monkeypatch.setattr(plans_route, "plan_request", gated)
    commands_before = _commands(client)

    async def scenario() -> tuple[dict[str, Any], dict[str, Any]]:
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers=OWNER) as http:
            delayed = asyncio.ensure_future(http.post(PLAN_PATH, json=_body("Ừ, làm đi.", prior)))
            await asyncio.to_thread(entered.wait, 10)  # A has consumed the revision
            overtaking = await http.post(PLAN_PATH, json=_body("Thôi, hủy đi.", prior))
            release.set()
            late = await delayed
            return overtaking.json(), late.json()

    overtaking, late = client.portal.call(scenario)
    monkeypatch.setattr(plans_route, "plan_request", real)
    assert CONTEXT_STALE in _codes(overtaking)
    assert CONTEXT_STALE not in _codes(late)
    assert _commands(client) == commands_before
    # The delayed reply's new token is the only live one; the original token is refused now.
    retry = client.portal.call(_post_all, client.app, [_body("Ừ, làm đi.", prior)])[0]
    assert CONTEXT_STALE in _codes(retry)


def test_a_correction_and_a_cancellation_that_race_an_accepted_turn_are_refused(
    client: TestClient,
) -> None:  # noqa: F811
    prior = _prepare(client)
    accepted, correction, cancel = client.portal.call(
        _post_all,
        client.app,
        [
            _body("Ừ, làm đi.", prior),
            _body("Không, bật đèn ngủ thay vì vậy.", prior),
            _body("Thôi, hủy đi.", prior),
        ],
    )
    # Exactly one of the three was accepted; the other two carried the same, now superseded token.
    accepted_count = sum(CONTEXT_STALE not in _codes(r) for r in (accepted, correction, cancel))
    assert accepted_count == 1
