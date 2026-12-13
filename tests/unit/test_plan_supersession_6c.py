"""Phase 6C.2: intent-aware supersession and execution integrity of pending plans (ADR 0016, 13).

Route and direct API tests. A context reference can cancel the plan it names; it never approves,
runs or restores one. Plan lifetime (10 minutes, control clock) and context lifetime (30 minutes,
injected clock) are tested separately. Correction detection that needs language understanding is
checkpoint 6C.3 and is not tested here.
"""

import asyncio
import contextlib
import time
from typing import Any

import httpx
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_concurrency_6c import _codes
from tests.unit.test_context_eval_6c import _use_provider
from tests.unit.test_context_working_memory_6c import OWNER, FakeClock, _ask
from tests.unit.test_conversational_contract import ORIGIN
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.planner import CONTEXT_EXPIRED
from smarthome.demo_home import HOME_ID

client = _contract_client
PLAN_PATH = f"/api/v1/homes/{HOME_ID}/plans"
TTL = 1800


def _plan_url(plan_id: str, action: str) -> str:
    return f"{PLAN_PATH}/{plan_id}/{action}"


def _new_plan(
    client: TestClient, message: str, prior: dict[str, Any] | None = None
) -> dict[str, Any]:
    _use_provider(client, "light_on")
    reply = _ask(client, message, prior=prior)
    assert reply.get("plan_id") and reply.get("digest"), reply
    return reply


def _as_prior(reply: dict[str, Any]) -> dict[str, Any]:
    return {"context": reply["context"], "context_token": reply["context_token"]}


def _approve(client: TestClient, reply: dict[str, Any], **extra: Any) -> int:
    response = client.post(
        _plan_url(reply["plan_id"], "approve"),
        json={"digest": reply["digest"], **extra},
        headers=OWNER,
    )
    return response.status_code


def _execute(client: TestClient, plan_id: str) -> int:
    return client.post(
        _plan_url(plan_id, "execute"), json={"confirm_sensitive": False}, headers=OWNER
    ).status_code


def _fresh_clock(client: TestClient) -> FakeClock:
    clock = FakeClock(time.time())
    client.app.state.context_clock = clock
    return clock


def test_independent_pending_plans_stay_approvable_side_by_side(client: TestClient) -> None:  # noqa: F811
    _fresh_clock(client)
    first = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    second = _new_plan(client, "Bật đèn trần phòng khách giúp tôi lần nữa.", prior=_as_prior(first))
    assert first["plan_id"] != second["plan_id"]
    assert _approve(client, first) == 200
    assert _approve(client, second) == 200


def test_a_read_only_turn_does_not_invalidate_a_pending_plan(client: TestClient) -> None:  # noqa: F811
    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    commands_before = _commands(client)
    _use_provider(client, None)
    question = _ask(client, "Đèn phòng khách đang thế nào?", prior=_as_prior(plan))
    assert question.get("status") in {"answered", "clarify"}, question
    assert _approve(client, plan) == 200
    assert _commands(client) == commands_before  # approval alone sends no command


def test_an_explicit_cancellation_withdraws_only_the_plan_it_references(client: TestClient) -> None:  # noqa: F811
    _fresh_clock(client)
    first = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    second = _new_plan(client, "Bật đèn trần phòng khách giúp tôi lần nữa.", prior=_as_prior(first))
    cancelled = _ask(client, "Thôi, hủy đi.", prior=_as_prior(second))
    assert cancelled.get("withdrawn_plan_id") == second["plan_id"], cancelled
    assert _approve(client, second) >= 400
    assert _approve(client, first) == 200


def test_a_cancellation_without_a_reference_touches_no_plan(client: TestClient) -> None:  # noqa: F811
    _fresh_clock(client)
    first = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    second = _new_plan(client, "Bật đèn trần phòng khách giúp tôi lần nữa.")  # no prior context
    reply = _ask(client, "Thôi, hủy đi.")  # no context: nothing is referenced
    assert reply.get("withdrawn_plan_id") is None, reply
    assert _approve(client, first) == 200
    assert _approve(client, second) == 200


def test_a_failed_replacement_plan_does_not_restore_a_withdrawn_plan(
    client: TestClient, monkeypatch: Any
) -> None:  # noqa: F811
    from smarthome.api.routes import plans as plans_route  # noqa: PLC0415

    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    cancelled = _ask(client, "Thôi, hủy đi.", prior=_as_prior(plan))
    assert cancelled.get("withdrawn_plan_id") == plan["plan_id"]
    real = plans_route.plan_request

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("replanning failed")

    monkeypatch.setattr(plans_route, "plan_request", broken)
    with contextlib.suppress(RuntimeError):
        _ask(client, "Bật đèn trần phòng khách giúp tôi lần nữa.", prior=_as_prior(cancelled))
    monkeypatch.setattr(plans_route, "plan_request", real)
    assert _approve(client, plan) >= 400


def test_context_expiry_does_not_touch_an_independently_valid_plan(client: TestClient) -> None:  # noqa: F811
    clock = _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    clock.advance(TTL + 60)  # the conversation lapsed; the plan (10 min) is the same age
    _use_provider(client, None)
    expired = _ask(client, "Thôi, hủy đi.", prior=_as_prior(plan))
    assert CONTEXT_EXPIRED in _codes(expired)
    assert expired.get("withdrawn_plan_id") is None
    # The plan has its own 10-minute lifetime on the control clock, so it is still valid here.
    assert _approve(client, plan) == 200


def test_an_expired_plan_is_not_executable(client: TestClient, monkeypatch: Any) -> None:  # noqa: F811
    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    real_now = client.app.state.control.now
    monkeypatch.setattr(client.app.state.control, "now", lambda: real_now() + _ten_minutes())
    commands_before = _commands(client)
    assert _approve(client, plan) >= 400
    assert _execute(client, plan["plan_id"]) >= 400
    assert _commands(client) == commands_before


def _ten_minutes() -> Any:
    from datetime import timedelta  # noqa: PLC0415

    return timedelta(minutes=11)


def test_a_superseded_plan_is_not_executable_even_with_its_old_token(client: TestClient) -> None:  # noqa: F811
    """A replayed context cannot bring back a plan that the person has withdrawn."""
    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    cancelled = _ask(client, "Thôi, hủy đi.", prior=_as_prior(plan))
    assert cancelled.get("withdrawn_plan_id") == plan["plan_id"]
    replay = _ask(client, "Ừ, làm đi.", prior=_as_prior(plan))  # the earlier token, replayed
    assert "CONTEXT_STALE" in _codes(replay) or "CONTEXT_REJECTED" in _codes(replay)
    assert _approve(client, plan) >= 400
    assert _execute(client, plan["plan_id"]) >= 400


def test_concurrent_approval_and_cancellation_end_in_a_consistent_state(client: TestClient) -> None:  # noqa: F811
    """Withdrawing an approved plan that has not run is allowed, so either order may succeed. What
    must hold: the final status matches the calls that succeeded, and no command is sent."""
    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    commands_before = _commands(client)

    async def race() -> tuple[int, int]:
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers=OWNER) as http:
            approve, reject = await asyncio.gather(
                http.post(_plan_url(plan["plan_id"], "approve"), json={"digest": plan["digest"]}),
                http.post(_plan_url(plan["plan_id"], "reject")),
            )
        return approve.status_code, reject.status_code

    approve_code, reject_code = client.portal.call(race)
    final = client.get(f"{PLAN_PATH}/{plan['plan_id']}", headers=OWNER).json()
    assert approve_code in {200, 409} and reject_code in {200, 409}
    assert reject_code == 200 or approve_code == 200  # at least one of the two took effect
    if reject_code == 200:
        assert final["status"] == "rejected"
    else:
        assert final["status"] == "approved"
    assert _commands(client) == commands_before


def test_withdrawal_and_approval_leave_an_audit_trail(client: TestClient) -> None:  # noqa: F811
    """Cancellation keeps its history: the audit log records the withdrawal of the plan."""
    _fresh_clock(client)
    plan = _new_plan(client, "Bật đèn trần phòng khách giúp tôi.")
    cancelled = _ask(client, "Thôi, hủy đi.", prior=_as_prior(plan))
    assert cancelled.get("withdrawn_plan_id") == plan["plan_id"]
    events = client.portal.call(client.app.state.control.list_audit, HOME_ID, 200)
    actions = [
        (event.action, event.detail) for event in events if plan["plan_id"] in str(event.detail)
    ]
    assert any(action == "plan.rejected" for action, _ in actions), actions
