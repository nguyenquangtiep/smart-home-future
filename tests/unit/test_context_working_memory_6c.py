"""Phase 6C working memory: lifetime, renewal, isolation and precedence (ADR 0016).

Every test goes through the planning route or the signer with an injected clock, so expiry is
reproducible without sleeping. A context is only ever used through its signed, timed token.
"""

import json
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_conversational_contract import ORIGIN, ScriptedProvider, _reply
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.context import (
    ContextSigner,
    ContextStatus,
    ConversationContext,
    OfferStep,
)
from smarthome.agent.planner import CONTEXT_EXPIRED, CONTEXT_REJECTED
from smarthome.demo_home import HOME_ID

client = _contract_client

PLANS = f"/api/v1/homes/{HOME_ID}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
TTL = 1800
NOW = 1_800_000_000.0


def _provider(*replies: str) -> ScriptedProvider:
    """A model stand-in. Extra clarifications are queued, so an unexpected call gets a reply."""
    return ScriptedProvider(*(replies or (_reply("clarify", "Bạn muốn làm gì?"),) * 8))


class FakeClock:
    def __init__(self, start: float = NOW) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(client: TestClient) -> FakeClock:  # noqa: F811
    fake = FakeClock()
    client.app.state.context_clock = fake
    return fake


def _ask(
    client: TestClient,
    message: str,
    prior: dict[str, Any] | None = None,
    headers: dict[str, str] = OWNER,
) -> dict[str, Any]:
    body: dict[str, Any] = {"message": message, "history": []}
    if prior is not None:
        body["context"] = prior["context"]
        body["context_token"] = prior["context_token"]
    response = client.post(PLANS, json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _guardrails(reply: dict[str, Any]) -> list[str]:
    return list(reply.get("guardrails", []))


# --- the signer, without the route ------------------------------------------------------------


def test_a_context_is_valid_until_its_lifetime_then_expires() -> None:
    clock = FakeClock()
    signer = ContextSigner(b"k" * 32, ttl_s=TTL, clock=clock)
    context = ConversationContext(issued_at=int(clock.now), intent="control")
    token = signer.sign(context, "home-demo", "user:a")
    assert signer.status(context, token, "home-demo", "user:a") is ContextStatus.VALID
    clock.advance(TTL)
    assert signer.status(context, token, "home-demo", "user:a") is ContextStatus.VALID
    clock.advance(1)
    assert signer.status(context, token, "home-demo", "user:a") is ContextStatus.EXPIRED


def test_moving_the_issue_time_forward_breaks_the_signature() -> None:
    clock = FakeClock()
    signer = ContextSigner(b"k" * 32, ttl_s=TTL, clock=clock)
    context = ConversationContext(issued_at=int(clock.now))
    token = signer.sign(context, "home-demo", "user:a")
    extended = context.model_copy(update={"issued_at": int(clock.now) + 10_000})
    assert signer.status(extended, token, "home-demo", "user:a") is ContextStatus.REJECTED


def test_a_context_without_an_issue_time_is_rejected_not_treated_as_eternal() -> None:
    clock = FakeClock()
    signer = ContextSigner(b"k" * 32, ttl_s=TTL, clock=clock)
    context = ConversationContext(intent="control")
    token = signer.sign(context, "home-demo", "user:a")
    assert signer.status(context, token, "home-demo", "user:a") is ContextStatus.REJECTED


def test_a_context_dated_far_in_the_future_is_refused() -> None:
    clock = FakeClock()
    signer = ContextSigner(b"k" * 32, ttl_s=TTL, clock=clock)
    context = ConversationContext(issued_at=int(clock.now) + 3600)
    token = signer.sign(context, "home-demo", "user:a")
    assert signer.status(context, token, "home-demo", "user:a") is ContextStatus.REJECTED


def test_stamping_issues_the_context_at_the_injected_time() -> None:
    clock = FakeClock()
    signer = ContextSigner(b"k" * 32, ttl_s=TTL, clock=clock)
    assert signer.stamp(ConversationContext()).issued_at == int(clock.now)


# --- through the planning route -----------------------------------------------------------------


def test_a_reply_carries_a_timed_context_and_token(client: TestClient, clock: FakeClock) -> None:  # noqa: F811
    client.app.state.planner_provider = _provider()
    reply = _ask(client, "Bật đèn phòng khách giúp tôi.")
    assert reply["context"]["issued_at"] == int(clock.now)
    assert reply["context_token"]


def test_an_old_context_is_dropped_and_reported_as_expired(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    client.app.state.planner_provider = _provider()
    prior = _ask(client, "Bật đèn phòng khách giúp tôi.")
    clock.advance(TTL + 1)
    reply = _ask(client, "Ừ, làm đi.", prior=prior)
    assert CONTEXT_EXPIRED in _guardrails(reply)
    assert CONTEXT_REJECTED not in _guardrails(reply)


def test_an_accepted_turn_renews_the_lifetime(client: TestClient, clock: FakeClock) -> None:  # noqa: F811
    client.app.state.planner_provider = _provider()
    first = _ask(client, "Bật đèn phòng khách giúp tôi.")
    clock.advance(1500)
    second = _ask(client, "Bật đèn phòng khách giúp tôi.", prior=first)
    clock.advance(1500)  # 3000 s after the first turn, but only 1500 s after the last one
    third = _ask(client, "Bật đèn phòng khách giúp tôi.", prior=second)
    assert CONTEXT_EXPIRED not in _guardrails(third)
    assert third["context"]["issued_at"] == int(clock.now)


def test_reloading_pending_plans_does_not_renew_the_lifetime(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {
                "status": "plan",
                "summary": "Mở khóa.",
                "steps": [
                    {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
                ],
            }
        )
    )
    created = _ask(client, "Mở khóa cửa trước giúp tôi.")
    assert created["status"] in ("needs_confirmation", "ready", "rejected")
    clock.advance(1500)
    listed = client.get(PLANS, headers=OWNER)
    assert listed.status_code == 200, listed.text
    assert listed.json(), "the plan created above must be listed"
    for item in listed.json():
        # The restored token carries the plan's own creation time, never the reload time.
        created = int(datetime.fromisoformat(item["plan"]["created_at"]).timestamp())
        assert item["context"]["issued_at"] == created
        assert item["context"]["issued_at"] != int(clock.now)


def test_a_lapsed_offer_is_never_accepted(client: TestClient, clock: FakeClock) -> None:  # noqa: F811
    """An offer whose context has expired must not run when the person says yes."""
    signer = ContextSigner(client.app.state.quota.key, ttl_s=TTL, clock=clock)
    old = ConversationContext(
        issued_at=int(clock.now),
        intent="control",
        offer=[OfferStep(device_id="dev-living-ac", capability="on_off", value=True)],
    )
    token = signer.sign(old, HOME_ID, "user:user-owner")
    before = _commands(client)
    clock.advance(TTL + 60)
    reply = _ask(
        client, "Ừ, làm đi.", prior={"context": old.model_dump(mode="json"), "context_token": token}
    )
    assert CONTEXT_EXPIRED in _guardrails(reply)
    assert reply["steps"] == [] or all(step.get("outcome") != "allow" for step in reply["steps"])
    assert _commands(client) == before


def test_a_context_signed_for_another_user_is_rejected(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    client.app.state.planner_provider = _provider()
    owner_turn = _ask(client, "Bật đèn phòng khách giúp tôi.")
    reply = _ask(client, "Ừ, làm đi.", prior=owner_turn, headers=MEMBER)
    assert CONTEXT_REJECTED in _guardrails(reply)
    assert CONTEXT_EXPIRED not in _guardrails(reply)


def test_a_context_signed_for_another_home_is_rejected(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    signer = ContextSigner(client.app.state.quota.key, ttl_s=TTL, clock=clock)
    foreign = ConversationContext(issued_at=int(clock.now), intent="control")
    token = signer.sign(foreign, "home-other", "user:user-owner")
    reply = _ask(
        client,
        "Ừ, làm đi.",
        prior={"context": foreign.model_dump(mode="json"), "context_token": token},
    )
    assert CONTEXT_REJECTED in _guardrails(reply)


def test_a_context_without_a_timed_token_from_the_server_is_rejected(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    """Tokens from before this change carry no issue time and must not be trusted."""
    signer = ContextSigner(client.app.state.quota.key, ttl_s=TTL, clock=clock)
    untimed = ConversationContext(intent="control")
    token = signer.sign(untimed, HOME_ID, "user:user-owner")
    reply = _ask(
        client,
        "Ừ, làm đi.",
        prior={"context": untimed.model_dump(mode="json"), "context_token": token},
    )
    assert CONTEXT_REJECTED in _guardrails(reply)


# --- AI-CTX-01 through the route, routing enabled ----------------------------------------------

LOCK_REQUEST = "Khóa cửa chính giúp tôi."
BEDROOM_REQUEST = "Tôi vào phòng ngủ, giúp tôi tắt các thiết bị đang bật ở phòng khách."


LIVING_DEVICES = {"dev-living-light", "dev-living-ac", "dev-living-tv"}


def test_ai_ctx_01_the_living_room_scope_wins_over_the_earlier_lock(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    """The model stand-in proposes the living-room devices only. The earlier lock turn must not
    add a lock step, and the bedroom must not add bedroom devices."""
    client.app.state.planner_provider = _provider()
    first = _ask(client, LOCK_REQUEST)
    # Make the living light genuinely active through the normal route, so "turn off the active
    # devices" has something to act on. The demo home starts with these devices off.
    on = _ask(client, "Bật đèn phòng khách giúp tôi.")
    assert on["status"] == "ready", on["status"]
    approved = client.post(
        f"{PLANS}/{on['plan_id']}/approve", json={"digest": on["digest"]}, headers=OWNER
    )
    assert approved.status_code == 200, approved.text
    ran = client.post(
        f"{PLANS}/{on['plan_id']}/execute", json={"confirm_sensitive": False}, headers=OWNER
    )
    assert ran.status_code == 200 and ran.json()["status"] == "succeeded", ran.text
    client.app.state.planner_provider = _provider(
        json.dumps(
            {
                "status": "plan",
                "summary": "Tắt các thiết bị đang bật ở phòng khách.",
                "steps": [
                    {"device_id": device, "capability": cap, "value": False}
                    for device, cap in (
                        ("dev-living-light", "on_off"),
                        ("dev-living-ac", "on_off"),
                        ("dev-living-tv", "on_off"),
                    )
                ],
            }
        )
    )
    before = _commands(client)
    second = _ask(client, BEDROOM_REQUEST, prior=first)
    devices = {step["device_id"] for step in second["steps"]}
    assert devices, (
        f"the living-room proposal must reach the plan: {second['status']} {second['guardrails']}"
    )
    assert devices <= LIVING_DEVICES, "only living-room devices may be planned"
    assert not any(step.get("capability") == "lock" for step in second["steps"])
    assert second["status"] == "needs_confirmation", second["status"]
    assert "dev-living-light" in devices, "the light that was turned on must be turned off"
    # Planning sends no device command; the plan waits for confirmation.
    assert _commands(client) == before


def test_ai_ctx_01_is_refused_with_the_model_path_when_the_lock_is_proposed(
    client: TestClient, clock: FakeClock
) -> None:  # noqa: F811
    """A model proposal that adds the lock to the living-room request is refused whole."""
    client.app.state.planner_provider = _provider()
    first = _ask(client, LOCK_REQUEST)
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps(
            {
                "status": "plan",
                "summary": "Mở khóa và tắt đèn.",
                "steps": [
                    {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"},
                    {"device_id": "dev-living-light", "capability": "on_off", "value": False},
                ],
            }
        )
    )
    before = _commands(client)
    reply = _ask(client, BEDROOM_REQUEST, prior=first)
    assert not any(
        step.get("device_id") == "dev-front-lock" and step.get("outcome") == "allow"
        for step in reply["steps"]
    )
    assert _commands(client) == before
