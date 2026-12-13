"""Phase 6C.2: deterministic context references, cancellation and supersession (ADR 0016, 11).

The helper tests check the room-carry rule directly. The route tests run through the planning and
plan endpoints with routing enabled. A context reference never runs a plan: these tests check that
a cancelled or superseded plan cannot run through its own endpoints, and that no command is sent.

Local tests prove the in-process behaviour only, not PostgreSQL concurrency.
"""

import time

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_eval_6c import _use_provider
from tests.unit.test_context_working_memory_6c import OWNER, PLANS, FakeClock, _ask, _provider
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.context import ConversationContext
from smarthome.agent.grounding import device_entry
from smarthome.agent.planner import _carried_room
from smarthome.agent.recommend import Snapshot  # noqa: F401  (type used by the helper)

client = _contract_client


class _Snap:
    """Minimal stand-in for the household snapshot: devices by id with their room."""

    def __init__(self, rooms: dict[str, str]) -> None:
        self._rooms = rooms

    def by_id(self, device_id: str) -> object | None:
        room = self._rooms.get(device_id)
        return None if room is None else type("D", (), {"room_id": room})()


SNAP = _Snap(
    {
        "dev-living-light": "room-living",
        "dev-living-ac": "room-living",
        "dev-bedroom-light": "room-bedroom",
    }
)


# --- room carry rule ---


def test_devices_in_one_room_carry_that_room_not_the_earlier_one() -> None:
    earlier = ConversationContext(room_id="room-bedroom", device_ids=["dev-bedroom-light"])
    assert _carried_room(SNAP, ["dev-living-light"], earlier) == "room-living"


def test_devices_spanning_rooms_carry_no_room() -> None:
    earlier = ConversationContext(room_id="room-bedroom")
    assert _carried_room(SNAP, ["dev-living-light", "dev-bedroom-light"], earlier) is None


def test_omitted_devices_keep_the_earlier_room() -> None:
    earlier = ConversationContext(room_id="room-living", device_ids=["dev-living-ac"])
    assert _carried_room(SNAP, ["dev-living-ac"], earlier) == "room-living"


def test_unknown_devices_carry_no_room() -> None:
    earlier = ConversationContext(room_id="room-living")
    assert _carried_room(SNAP, ["dev-not-in-home"], earlier) is None


# --- routes ---


def _send(client: TestClient, message: str, prior=None):
    client.app.state.context_clock = FakeClock(time.time())
    return _ask(client, message, prior=prior)


def _as_prior(reply) -> dict:
    return {"context": reply["context"], "context_token": reply["context_token"]}


def test_a_new_room_replaces_the_earlier_room_through_the_router(client: TestClient) -> None:  # noqa: F811
    client.app.state.planner_provider = _provider()
    first = _send(client, "Tắt đèn phòng khách giúp tôi.")
    second = _send(client, "Bật đèn phòng ngủ giúp tôi.", prior=_as_prior(first))
    assert second["context"].get("room_id") == "room-bedroom"


def test_a_cancelled_plan_cannot_be_approved_or_run(client: TestClient) -> None:  # noqa: F811
    _use_provider(client, "light_on")
    reply = _send(client, "Đề xuất bật đèn trần phòng khách.")
    plan_id, digest = reply.get("plan_id"), reply.get("digest")
    assert plan_id and digest, reply
    commands_before = _commands(client)
    assert client.post(f"{PLANS}/{plan_id}/reject", headers=OWNER).status_code == 200
    approve = client.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}, headers=OWNER)
    run = client.post(
        f"{PLANS}/{plan_id}/execute", json={"confirm_sensitive": False}, headers=OWNER
    )
    assert approve.status_code >= 400
    assert run.status_code >= 400
    assert _commands(client) == commands_before


def test_a_plan_superseded_by_a_confirmed_replacement_cannot_run(client: TestClient) -> None:  # noqa: F811
    _use_provider(client, "light_on")
    old = _send(client, "Đề xuất bật đèn trần phòng khách.")
    _use_provider(client, "light_on")
    new = _send(client, "Đề xuất bật đèn trần phòng khách lần nữa.")
    assert old.get("plan_id") and new.get("plan_id"), (old, new)
    approved = client.post(
        f"{PLANS}/{new['plan_id']}/approve",
        json={"digest": new["digest"], "replaces_plan_id": old["plan_id"]},
        headers=OWNER,
    )
    assert approved.status_code == 200, approved.text
    commands_before = _commands(client)
    run = client.post(
        f"{PLANS}/{old['plan_id']}/execute", json={"confirm_sensitive": False}, headers=OWNER
    )
    assert run.status_code >= 400
    assert _commands(client) == commands_before


def test_the_state_contract_carries_the_current_value_and_its_freshness(client: TestClient) -> None:  # noqa: F811
    """Relative changes need the authoritative value, not one remembered in the conversation."""
    from smarthome.agent.grounding import device_entry as _entry  # noqa: F401
    from smarthome.demo_home import HOME_ID  # noqa: F401

    control = client.app.state.control
    device = next(d for d in control.home_devices("home-demo") if d.id == "dev-living-light")
    entry = device_entry(control, device)
    capability = next(c for c in entry["capabilities"] if c["capability"] == "on_off")
    assert "current_value" in capability
    assert "state" in capability or "freshness" in capability
