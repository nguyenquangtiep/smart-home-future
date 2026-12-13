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

from smarthome.agent.context import ContextRevisionStore, ContextStatus
from smarthome.agent.planner import CONTEXT_STALE
from smarthome.agent.quota import QuotaExceededError, QuotaScope, QuotaUnavailableError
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


async def _race(app: Any, requests: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    """Concurrent requests through the real route. A refusal is an outcome, not an error."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers=OWNER) as http:
        responses = await asyncio.gather(*(http.post(PLAN_PATH, json=body) for body in requests))
    return [(r.status_code, r.json()) for r in responses]


def test_a_correction_and_a_cancellation_that_race_an_accepted_turn_are_refused(
    client: TestClient,
) -> None:  # noqa: F811
    """Three requests share one token. The safety invariants, which do not depend on arrival order:

    - at most one request is accepted (its reply is not CONTEXT_STALE);
    - every other request is refused, either as CONTEXT_STALE or by the per-account concurrency
      quota (429). Nothing else is a valid outcome, and no request produces a server error;
    - a refusal sends no command;
    - when no request was accepted, the same token still works afterwards: a quota refusal gives
      its revision back, and a stale refusal never consumed one.
    """
    prior = _prepare(client)
    commands_before = _commands(client)
    outcomes = client.portal.call(
        _race,
        client.app,
        [
            _body("Ừ, làm đi.", prior),
            _body("Không, bật đèn ngủ thay vì vậy.", prior),
            _body("Thôi, hủy đi.", prior),
        ],
    )
    assert all(status in (200, 429) for status, _ in outcomes), outcomes
    for status, body in outcomes:
        if status == 429:
            assert body["detail"]["scope"] == "concurrency"
    accepted = [
        body for status, body in outcomes if status == 200 and CONTEXT_STALE not in _codes(body)
    ]
    stale = [body for status, body in outcomes if status == 200 and CONTEXT_STALE in _codes(body)]
    assert len(accepted) <= 1
    assert len(accepted) + len(stale) + sum(s == 429 for s, _ in outcomes) == len(outcomes)
    assert _commands(client) == commands_before
    if not accepted:
        retry = client.portal.call(_post_all, client.app, [_body("Ừ, làm đi.", prior)])[0]
        assert CONTEXT_STALE not in _codes(retry), "a refused race must leave the token usable"


def test_a_release_restores_only_the_revision_it_claimed() -> None:
    """Store level: a release moves the conversation back exactly one step, and does nothing once a
    later turn has claimed the next revision (ADR 0016, 22)."""
    clock = FakeClock(1000.0)
    store = ContextRevisionStore(ttl_s=1800, clock=clock)
    scope = ("home", "binding")
    conversation_id, revision, _turn = store.open(scope)
    assert store.consume(scope, conversation_id, revision) is ContextStatus.VALID
    assert store.release(scope, conversation_id, revision) is True
    assert store.current(scope, conversation_id) == (revision, 1)
    assert store.consume(scope, conversation_id, revision) is ContextStatus.VALID
    assert store.consume(scope, conversation_id, revision + 1) is ContextStatus.VALID
    assert store.release(scope, conversation_id, revision) is False, (
        "a later turn must not be undone"
    )
    assert store.current(scope, conversation_id) == (revision + 2, 3)


def _refused_then_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """The first planning attempt fails with ``error``; the same token is then presented again."""
    from smarthome.api.routes import plans as plans_route  # noqa: PLC0415

    prior = _prepare(client)
    commands_before = _commands(client)
    real = plans_route.plan_request
    calls: list[int] = []

    def refuse_once(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise error
        return real(*args, **kwargs)

    monkeypatch.setattr(plans_route, "plan_request", refuse_once)
    first = client.portal.call(_race, client.app, [_body("Ừ, làm đi.", prior)])[0]
    assert first[0] != 200, first
    retry = client.portal.call(_post_all, client.app, [_body("Ừ, làm đi.", prior)])[0]
    assert CONTEXT_STALE not in _codes(retry), "the refused request must leave its token usable"
    assert _commands(client) == commands_before


def test_a_quota_refusal_gives_the_revision_back_so_the_same_token_recovers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: F811
    _refused_then_retried(
        client, monkeypatch, QuotaExceededError(QuotaScope.CONCURRENCY, retry_after_s=5)
    )


def test_an_unavailable_quota_ledger_gives_the_revision_back_too(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: F811
    _refused_then_retried(client, monkeypatch, QuotaUnavailableError())
