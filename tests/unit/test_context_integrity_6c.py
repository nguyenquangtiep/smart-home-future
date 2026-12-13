"""Phase 6C context integrity: conversation identity, single-use revisions (ADR 0016, 10).

Route tests go through the planning endpoint with an injected clock. The concurrency test runs the
store directly with real threads, because the guarantee is the atomic compare-and-set, not the HTTP
layer. Local tests prove the in-process guarantee only, not PostgreSQL behaviour.
"""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_working_memory_6c import (
    MEMBER,
    OWNER,
    PLANS,
    TTL,
    FakeClock,
    _provider,
)
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.context import ContextRevisionStore, ContextStatus
from smarthome.agent.planner import CONTEXT_REJECTED, CONTEXT_STALE
from smarthome.demo_home import HOME_ID

client = _contract_client

SCOPE = (HOME_ID, "user:user-owner")


def _send(
    client: TestClient, message: str, prior: dict[str, Any] | None = None, headers=OWNER
) -> dict[str, Any]:
    body: dict[str, Any] = {"message": message, "history": []}
    if prior is not None:
        body["context"] = prior["context"]
        body["context_token"] = prior["context_token"]
    response = client.post(PLANS, json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _codes(reply: dict[str, Any]) -> list[str]:
    return list(reply.get("guardrails", []))


@pytest.fixture
def clock(client: TestClient) -> FakeClock:  # noqa: F811
    fake = FakeClock()
    client.app.state.context_clock = fake
    client.app.state.planner_provider = _provider()
    return fake


# --- store: the guarantee itself ----------------------------------------------------------------


def test_only_one_of_many_concurrent_consumers_of_a_revision_succeeds() -> None:
    store = ContextRevisionStore(ttl_s=TTL, clock=FakeClock())
    conversation_id, _, _ = store.open(SCOPE)
    barrier = threading.Barrier(16)

    def attempt(_: int) -> ContextStatus:
        barrier.wait()
        return store.consume(SCOPE, conversation_id, 1)

    with ThreadPoolExecutor(max_workers=16) as pool:
        outcomes = list(pool.map(attempt, range(16)))
    assert outcomes.count(ContextStatus.VALID) == 1
    assert outcomes.count(ContextStatus.STALE) == 15
    assert store.current(SCOPE, conversation_id) == (2, 2)


def test_a_consumed_revision_is_stale_and_a_future_one_is_refused() -> None:
    store = ContextRevisionStore(ttl_s=TTL, clock=FakeClock())
    conversation_id, _, _ = store.open(SCOPE)
    assert store.consume(SCOPE, conversation_id, 1) is ContextStatus.VALID
    assert store.consume(SCOPE, conversation_id, 1) is ContextStatus.STALE
    assert store.consume(SCOPE, conversation_id, 5) is ContextStatus.REJECTED


def test_an_unknown_or_expired_conversation_is_rejected_not_trusted() -> None:
    clock = FakeClock()
    store = ContextRevisionStore(ttl_s=TTL, clock=clock)
    conversation_id, _, _ = store.open(SCOPE)
    assert store.consume(SCOPE, "0" * 32, 1) is ContextStatus.REJECTED
    clock.advance(TTL + 1)
    assert store.consume(SCOPE, conversation_id, 1) is ContextStatus.REJECTED


def test_another_scope_cannot_consume_a_conversation() -> None:
    store = ContextRevisionStore(ttl_s=TTL, clock=FakeClock())
    conversation_id, _, _ = store.open(SCOPE)
    assert (
        store.consume(("home-other", "user:user-owner"), conversation_id, 1)
        is ContextStatus.REJECTED
    )
    assert store.consume(SCOPE, conversation_id, 1) is ContextStatus.VALID


# --- through the planning route ------------------------------------------------------------------


def test_a_reply_carries_a_conversation_identity_turn_and_revision(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    assert first["context"]["conversation_id"] and len(first["context"]["conversation_id"]) == 32
    assert first["context"]["revision"] == 1
    assert first["context"]["turn_id"] == 1


def test_a_replayed_token_is_refused_after_its_turn_was_accepted(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    second = _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)
    assert CONTEXT_STALE not in _codes(second)
    replay = _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)
    assert CONTEXT_STALE in _codes(replay)
    # The explicit request is still planned, but as a new conversation: the stale token's
    # conversation is not carried into the reply.
    assert replay["context"]["conversation_id"] != first["context"]["conversation_id"]


def test_a_stale_but_signed_token_within_its_lifetime_cannot_restore_a_superseded_offer(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    _send(client, "Tắt đèn phòng khách giúp tôi.", prior=first)
    clock.advance(60)  # well inside the 30-minute lifetime
    before = _commands(client)
    late = _send(client, "Ừ, làm đi.", prior=first)
    assert CONTEXT_STALE in _codes(late)
    assert _commands(client) == before


def test_a_stale_attempt_does_not_move_the_conversation(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    second = _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)
    _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)  # refused, must change nothing
    third = _send(client, "Bật đèn phòng khách giúp tôi.", prior=second)
    assert CONTEXT_STALE not in _codes(third)
    assert third["context"]["conversation_id"] == first["context"]["conversation_id"]
    assert third["context"]["revision"] == 3


def test_independent_conversations_in_one_session_do_not_affect_each_other(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    a1 = _send(client, "Bật đèn phòng khách giúp tôi.")
    b1 = _send(client, "Bật đèn phòng khách giúp tôi.")  # a new tab: no context
    assert a1["context"]["conversation_id"] != b1["context"]["conversation_id"]
    a2 = _send(client, "Bật đèn phòng khách giúp tôi.", prior=a1)
    b2 = _send(client, "Bật đèn phòng khách giúp tôi.", prior=b1)
    assert CONTEXT_STALE not in _codes(a2) and CONTEXT_STALE not in _codes(b2)
    assert CONTEXT_REJECTED not in _codes(b2)


def test_a_conversation_the_server_no_longer_knows_is_refused(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    client.app.state.context_store._records.clear()  # the process forgot it (restart, expiry)
    reply = _send(client, "Ừ, làm đi.", prior=first)
    assert CONTEXT_REJECTED in _codes(reply)


def test_a_member_cannot_consume_the_owners_conversation(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    owner_turn = _send(client, "Bật đèn phòng khách giúp tôi.")
    reply = _send(client, "Ừ, làm đi.", prior=owner_turn, headers=MEMBER)
    assert CONTEXT_REJECTED in _codes(reply)
    # The owner's conversation is untouched by the refused member request.
    again = _send(client, "Bật đèn phòng khách giúp tôi.", prior=owner_turn)
    assert CONTEXT_STALE not in _codes(again)


def test_a_delayed_response_does_not_extend_the_lifetime(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    clock.advance(1500)
    second = _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)
    clock.advance(200)
    _send(client, "Bật đèn phòng khách giúp tôi.", prior=first)  # delayed replay, refused
    clock.advance(1700)  # 3400 s after the first turn, 1900 s after the accepted second
    late = _send(client, "Bật đèn phòng khách giúp tôi.", prior=second)
    assert "CONTEXT_EXPIRED" in _codes(late)


def test_a_bad_revision_on_a_signed_token_is_refused(client: TestClient, clock: FakeClock) -> None:  # noqa: F811
    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    forged = json.loads(json.dumps(first))
    forged["context"]["revision"] = 99
    reply = _send(client, "Ừ, làm đi.", prior=forged)
    assert CONTEXT_REJECTED in _codes(reply)


def test_a_planning_call_that_outlives_the_lifetime_returns_no_context(
    client: TestClient,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """A slow reply whose conversation lapsed while it was planned must not hand out a token."""
    from smarthome.api.routes import plans as plans_route

    real = plans_route.plan_request

    def slow(*args, **kwargs):  # type: ignore[no-untyped-def]
        clock.advance(TTL + 5)
        return real(*args, **kwargs)

    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    monkeypatch.setattr(plans_route, "plan_request", slow)
    late = _send(client, "Bật đèn phòng ngủ giúp tôi.", prior=first)
    assert late["context_token"] is None
    assert late["context"] == {} or late["context"].get("offer") in (None, [])
    monkeypatch.setattr(plans_route, "plan_request", real)
    commands_before = _commands(client)
    retry = _send(client, "Ừ, làm đi.", prior=first)
    assert {"CONTEXT_EXPIRED", "CONTEXT_REJECTED", "CONTEXT_STALE"} & set(_codes(retry))
    assert _commands(client) == commands_before


def test_a_failed_request_releases_its_revision_and_a_newer_turn_still_supersedes_the_token(
    client: TestClient,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """Planning failed after the revision was claimed. The claim is released (ADR 0016, 22), so the
    same token can be presented again, and the failure sends no command. A newer accepted turn still
    makes the old token stale: a release never restores a conversation that has moved on."""
    from smarthome.api.routes import plans as plans_route

    first = _send(client, "Bật đèn phòng khách giúp tôi.")
    real = plans_route.plan_request

    def broken(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("planner failed")

    monkeypatch.setattr(plans_route, "plan_request", broken)
    commands_before = _commands(client)
    with pytest.raises(RuntimeError):
        _send(client, "Ừ, làm đi.", prior=first)
    monkeypatch.setattr(plans_route, "plan_request", real)
    assert _commands(client) == commands_before
    retry = _send(client, "Ừ, làm đi.", prior=first)
    assert CONTEXT_STALE not in _codes(retry), "the released token must work again"
    newer = _send(client, "Thôi, hủy đi.", prior=retry)
    assert CONTEXT_STALE not in _codes(newer)
    stale = _send(client, "Ừ, làm đi.", prior=retry)
    assert CONTEXT_STALE in _codes(stale), "a newer turn must supersede the earlier token"
    assert _commands(client) == commands_before
