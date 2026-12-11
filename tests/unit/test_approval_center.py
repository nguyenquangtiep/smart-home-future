"""Authorization, confirmation and AI plan approval (V5.0.3).

* Ordinary owner commands run at once; nobody waits for "another owner".
* A sensitive command waits for an owner's confirmation. The owner may give it for their own
  command (self-confirmation); a member's request waits in the owner approval centre.
* The approval centre lists only actionable requests, is owner-only and household-scoped, and
  decides through the existing confirmation lifecycle (single use, expiry, policy re-run).
* An owner may confirm the sensitive steps of their own AI plan explicitly; members and demo
  sessions may not, and a plan still runs at most once.

Simulator devices and a scripted provider only.
"""

import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion
from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
APPROVALS = f"{BASE}/approvals"
PLANS = f"{BASE}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
GUEST = {"x-dev-user": "user-guest", "Origin": ORIGIN}

UNLOCK = {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}


class ScriptedProvider:
    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, steps: list[dict[str, Any]]) -> None:
        self._reply = json.dumps({"status": "plan", "summary": "Kế hoạch thử", "steps": steps})

    def complete(self, system: str, user: str) -> str:
        return self._reply

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self._reply)


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        yield c


def _submit(client: TestClient, body: dict[str, Any], user: dict[str, str]) -> dict[str, Any]:
    resp = client.post(f"{BASE}/commands", json=body, headers=user)
    assert resp.status_code == 202, resp.text
    return resp.json()


def _confirm(client: TestClient, command_id: str, approve: bool, user: dict[str, str]) -> Any:
    return client.post(
        f"{BASE}/commands/{command_id}/confirmation", json={"approve": approve}, headers=user
    )


def _wait(client: TestClient, command_id: str) -> dict[str, Any]:
    record = client.portal.call(client.app.state.control.wait_until_terminal, command_id, 3.0)
    return record.model_dump(mode="json")


def _plan(client: TestClient, steps: list[dict[str, Any]], user: dict[str, str]) -> dict[str, Any]:
    client.app.state.planner_provider = ScriptedProvider(steps)
    resp = client.post(
        PLANS, json={"message": "Bật đèn, điều hòa, rèm và mở khóa cửa giúp tôi."}, headers=user
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _approve(client: TestClient, plan: dict[str, Any], user: dict[str, str]) -> Any:
    return client.post(
        f"{PLANS}/{plan['plan_id']}/approve", json={"digest": plan["digest"]}, headers=user
    )


def _execute(client: TestClient, plan_id: str, user: dict[str, str], **body: Any) -> Any:
    return client.post(f"{PLANS}/{plan_id}/execute", json=body or None, headers=user)


# ---- manual commands ----------------------------------------------------------------------------


def test_owner_ordinary_command_runs_immediately_without_any_approval(client: TestClient) -> None:
    record = _submit(client, LIGHT_ON, OWNER)
    assert record["status"] != "awaiting_confirmation"
    assert _wait(client, record["id"])["status"] == "succeeded"
    assert client.get(APPROVALS, headers=OWNER).json() == {"count": 0, "items": []}


def test_owner_self_confirms_their_own_sensitive_command(client: TestClient) -> None:
    record = _submit(client, UNLOCK, OWNER)
    # The safety rule is not removed: even the owner's unlock waits for an explicit confirmation.
    assert record["status"] == "awaiting_confirmation"
    confirmed = _confirm(client, record["id"], True, OWNER)
    assert confirmed.status_code == 200, confirmed.text
    final = _wait(client, record["id"])
    assert final["status"] == "succeeded"
    assert final["confirmed_by"] == "user-owner" and final["actor_id"] == "user-owner"


def test_member_sensitive_request_enters_the_owner_approval_centre(client: TestClient) -> None:
    record = _submit(client, UNLOCK, MEMBER)
    assert record["status"] == "awaiting_confirmation"

    listed = client.get(APPROVALS, headers=OWNER)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["count"] == 1
    item = body["items"][0]
    assert item["command"]["id"] == record["id"]
    assert item["requester_name"] == "Thành viên" and item["requester_role"] == "member"
    assert item["device_name"] == "Khóa cửa chính"
    assert item["room_name"] and item["room_id"]
    assert item["safety"] == "security"
    assert item["command"]["reasons"][0]["code"] == "CONFIRMATION_REQUIRED"
    assert item["expires_at"] == record["confirmation_expires_at"]

    # The member cannot confirm their own request.
    refused = _confirm(client, record["id"], True, MEMBER)
    assert refused.status_code == 403

    approved = _confirm(client, record["id"], True, OWNER)
    assert approved.status_code == 200, approved.text
    assert _wait(client, record["id"])["status"] == "succeeded"
    # Processed: gone from the centre, still in history and audit.
    assert client.get(APPROVALS, headers=OWNER).json()["count"] == 0
    history = client.get(f"{BASE}/commands", headers=OWNER).json()
    assert any(c["id"] == record["id"] and c["confirmed_by"] == "user-owner" for c in history)
    audit = client.get(f"{BASE}/audit", headers=OWNER).json()
    assert any(
        e["action"] == "confirmation.approved" and e["command_id"] == record["id"] for e in audit
    )


def test_rejected_request_is_cancelled_and_never_sent(client: TestClient) -> None:
    record = _submit(client, UNLOCK, MEMBER)
    rejected = _confirm(client, record["id"], False, OWNER)
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "cancelled"
    assert rejected.json()["dispatched_at"] is None
    assert client.get(APPROVALS, headers=OWNER).json()["count"] == 0


def test_already_processed_request_cannot_be_decided_again(client: TestClient) -> None:
    record = _submit(client, UNLOCK, MEMBER)
    assert _confirm(client, record["id"], True, OWNER).status_code == 200
    again = _confirm(client, record["id"], True, OWNER)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "NOT_AWAITING"
    late_reject = _confirm(client, record["id"], False, OWNER)
    assert late_reject.status_code == 409
    # One dispatch only.
    commands = client.get(f"{BASE}/commands", headers=OWNER).json()
    assert [c["id"] for c in commands].count(record["id"]) == 1


def test_expired_request_is_not_listed_and_never_executes(client: TestClient) -> None:
    client.app.state.control.confirmation_ttl = timedelta(milliseconds=1)
    record = _submit(client, UNLOCK, MEMBER)
    client.portal.call(_sleep, 0.05)
    assert client.get(APPROVALS, headers=OWNER).json() == {"count": 0, "items": []}
    late = _confirm(client, record["id"], True, OWNER)
    assert late.status_code == 409
    stored = client.get(f"{BASE}/commands/{record['id']}", headers=OWNER).json()
    assert stored["status"] == "expired" and stored["dispatched_at"] is None


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


def test_approval_centre_is_owner_only_and_household_scoped(client: TestClient) -> None:
    _submit(client, UNLOCK, MEMBER)
    for user in (MEMBER, GUEST):
        refused = client.get(APPROVALS, headers=user)
        assert refused.status_code == 403
        assert refused.json()["detail"]["code"] == "FORBIDDEN_ROLE"
    # Another household's centre looks absent, as every other home-scoped route does.
    assert client.get("/api/v1/homes/home-other/approvals", headers=OWNER).status_code == 404
    other_confirm = client.post(
        "/api/v1/homes/home-other/commands/x/confirmation", json={"approve": True}, headers=OWNER
    )
    assert other_confirm.status_code == 404
    # A guest cannot decide.
    pending = client.get(APPROVALS, headers=OWNER).json()["items"][0]["command"]["id"]
    assert _confirm(client, pending, True, GUEST).status_code == 403


# ---- AI plans -----------------------------------------------------------------------------------


def test_owner_confirms_the_sensitive_steps_of_their_own_plan_explicitly(
    client: TestClient,
) -> None:
    plan = _plan(client, [LIGHT_ON, UNLOCK], OWNER)
    assert plan["status"] == "needs_confirmation"
    assert _approve(client, plan, OWNER).status_code == 200

    done = _execute(client, plan["plan_id"], OWNER, confirm_sensitive=True)
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "succeeded", body
    assert [r["status"] for r in body["results"]] == ["succeeded", "succeeded"]
    unlock_command = body["results"][1]["command_id"]
    record = client.get(f"{BASE}/commands/{unlock_command}", headers=OWNER).json()
    assert record["confirmed_by"] == "user-owner"
    audit = client.get(f"{BASE}/audit", headers=OWNER).json()
    assert any(
        e["action"] == "confirmation.approved" and e["command_id"] == unlock_command for e in audit
    )
    assert any(
        e["action"] == "plan.step.finished" and e["detail"].get("self_confirmed") is True
        for e in audit
    )
    # A plan runs once, whatever the client sends again.
    again = _execute(client, plan["plan_id"], OWNER, confirm_sensitive=True)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "PLAN_ALREADY_EXECUTED"


def test_without_self_confirmation_the_sensitive_step_waits_for_the_owner(
    client: TestClient,
) -> None:
    plan = _plan(client, [UNLOCK, LIGHT_ON], OWNER)
    assert _approve(client, plan, OWNER).status_code == 200
    body = _execute(client, plan["plan_id"], OWNER).json()
    assert body["status"] == "stopped"
    assert body["results"][0]["status"] == "awaiting_confirmation"
    assert body["results"][1]["status"] == "not_run"
    # The waiting step is actionable in the approval centre.
    ids = [i["command"]["id"] for i in client.get(APPROVALS, headers=OWNER).json()["items"]]
    assert body["results"][0]["command_id"] in ids


def test_member_cannot_self_confirm_or_approve_a_sensitive_plan(client: TestClient) -> None:
    sensitive = _plan(client, [UNLOCK], MEMBER)
    refused = _approve(client, sensitive, MEMBER)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "OWNER_REQUIRED"

    safe = _plan(client, [LIGHT_ON], MEMBER)
    assert _approve(client, safe, MEMBER).status_code == 200
    forged = _execute(client, safe["plan_id"], MEMBER, confirm_sensitive=True)
    assert forged.status_code == 403
    assert forged.json()["detail"]["code"] == "OWNER_REQUIRED"
    # The refusal did not consume the plan: the member can still run it normally.
    assert _execute(client, safe["plan_id"], MEMBER).json()["status"] == "succeeded"


def test_owner_cannot_act_on_a_member_plan(client: TestClient) -> None:
    """A member's plan is never transferred to the owner, silently or otherwise."""
    plan = _plan(client, [LIGHT_ON], MEMBER)
    refused = _approve(client, plan, OWNER)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "PLAN_NOT_OWNER"


def test_failed_approval_never_executes(client: TestClient) -> None:
    plan = _plan(client, [LIGHT_ON], OWNER)
    bad = client.post(
        f"{PLANS}/{plan['plan_id']}/approve", json={"digest": "0" * 64}, headers=OWNER
    )
    assert bad.status_code == 409
    run = _execute(client, plan["plan_id"], OWNER)
    assert run.status_code == 409
    assert run.json()["detail"]["code"] == "PLAN_NOT_APPROVED"
    assert client.get(f"{BASE}/commands", headers=OWNER).json() == []
