"""Phase 6C.2: deterministic handling of ambiguous and contextual references (ADR 0016, 12).

Route tests with routing enabled. Each request is a neutral wording the router already reads as a
control request or as a question. Nothing here adds a sentence rule. The checks are structural: the
reply asks for clarification or proposes nothing that can run, no command is sent, and no stale or
unknown reference is kept in the next context.
"""

import time
from typing import Any

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_working_memory_6c import FakeClock, _ask, _provider
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.context import ContextSigner, ConversationContext
from smarthome.demo_home import HOME_ID

client = _contract_client
BINDING = "user:user-owner"


def _fresh(client: TestClient) -> FakeClock:
    clock = FakeClock(time.time())
    client.app.state.context_clock = clock
    client.app.state.planner_provider = _provider()
    return clock


def _signed(client: TestClient, clock: FakeClock, context: ConversationContext) -> dict[str, Any]:
    signer = ContextSigner(client.app.state.quota.key, ttl_s=1800, clock=clock)
    stamped = context.model_copy(update={"issued_at": int(clock.now)})
    return {
        "context": stamped.model_dump(mode="json"),
        "context_token": signer.sign(stamped, HOME_ID, BINDING),
    }


def _assert_no_runnable_step(reply: dict[str, Any]) -> None:
    assert reply.get("status") not in {"ready", "needs_confirmation"} or not reply.get("steps")


def test_several_matching_devices_are_asked_about_and_nothing_runs(
    client: TestClient,
) -> None:  # noqa: F811
    _fresh(client)
    before = _commands(client)
    reply = _ask(client, "Tắt điều hòa giúp tôi.")
    assert reply["status"] == "clarify"
    _assert_no_runnable_step(reply)
    assert _commands(client) == before


def test_several_matching_lights_without_a_room_are_asked_about(
    client: TestClient,
) -> None:  # noqa: F811
    _fresh(client)
    before = _commands(client)
    reply = _ask(client, "Bật đèn giúp tôi.")
    assert reply["status"] == "clarify"
    assert _commands(client) == before


def test_a_named_room_that_does_not_exist_is_asked_about_not_guessed(
    client: TestClient,
) -> None:  # noqa: F811
    _fresh(client)
    before = _commands(client)
    reply = _ask(client, "Bật đèn phòng tắm giúp tôi.")
    assert reply["status"] == "clarify"
    assert _commands(client) == before


def test_a_request_with_no_target_and_no_context_is_asked_about(
    client: TestClient,
) -> None:  # noqa: F811
    _fresh(client)
    before = _commands(client)
    reply = _ask(client, "Bật giúp tôi.")
    assert reply["status"] == "clarify"
    assert _commands(client) == before


def test_removed_devices_and_rooms_in_context_are_dropped_before_use(
    client: TestClient,
) -> None:  # noqa: F811
    clock = _fresh(client)
    prior = _signed(
        client,
        clock,
        ConversationContext(
            intent="control", device_ids=["dev-removed-lamp"], room_id="room-removed"
        ),
    )
    before = _commands(client)
    reply = _ask(client, "Bật đèn giúp tôi.", prior=prior)
    assert "dev-removed-lamp" not in reply["context"].get("device_ids", [])
    assert reply["context"].get("room_id") != "room-removed"
    assert reply["status"] == "clarify"
    assert _commands(client) == before


def test_conflicting_references_in_context_are_not_resolved_into_a_command(
    client: TestClient,
) -> None:  # noqa: F811
    """A device that is not in the room the context names is a conflict. The request is asked about,
    or the reply carries no runnable step. No command is sent."""
    clock = _fresh(client)
    prior = _signed(
        client,
        clock,
        ConversationContext(
            intent="control",
            device_ids=["dev-living-light"],
            room_id="room-bedroom",
        ),
    )
    before = _commands(client)
    reply = _ask(client, "Tắt đèn giúp tôi.", prior=prior)
    _assert_no_runnable_step(reply)
    assert _commands(client) == before


def test_an_explicit_target_overrides_an_earlier_device_and_room(
    client: TestClient,
) -> None:  # noqa: F811
    clock = _fresh(client)
    prior = _signed(
        client,
        clock,
        ConversationContext(
            intent="control", device_ids=["dev-living-light"], room_id="room-living"
        ),
    )
    reply = _ask(client, "Bật đèn phòng ngủ giúp tôi.", prior=prior)
    assert reply["context"].get("room_id") == "room-bedroom"
    assert "dev-living-light" not in reply["context"].get("device_ids", [])
