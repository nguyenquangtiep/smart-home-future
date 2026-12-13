"""Safety and grounding gaps of V6 (final verification).

Model replies are scripted. These tests check that the already-satisfied rule can never make a
device look settled when its state is not trustworthy, that it cannot be used to slip an action past
authorization, and that an action left out of an approved plan cannot run later.
"""

from typing import Any

from fastapi.testclient import TestClient
from tests.unit import test_conversational_contract as contract
from tests.unit.test_conversational_contract import (
    OWNER,
    PLANS,
    ScriptedProvider,
    _commands,
    _reply,
)

from smarthome.agent.plan import PlanStatus, Proposal, ProposalStatus, ProposedStep, check_proposal
from smarthome.agent.planner import snapshot
from smarthome.control.policy import Actor
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.domain.state import Connectivity, DisplayStatus

client = contract.client  # the shared fixture

LIGHT_OFF = ProposedStep(
    device_id="dev-living-light", capability=CapabilityKind.ON_OFF, value=False
)
LOCK_LOCKED = ProposedStep(
    device_id="dev-front-lock", capability=CapabilityKind.LOCK, value="locked"
)
LIGHT_ON = ProposedStep(device_id="dev-living-light", capability=CapabilityKind.ON_OFF, value=True)


def _owner_snapshot(client: TestClient) -> Any:
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    return actor, snapshot(actor, client.app.state.control)


def _check(
    client: TestClient, actor: Actor, steps: list[ProposedStep], views: dict[str, Any]
) -> Any:
    snap = snapshot(actor, client.app.state.control)
    return check_proposal(
        Proposal(status=ProposalStatus.PLAN, steps=steps),
        actor,
        list(snap.devices),
        views,
    )


def _with_capability(view: Any, kind: CapabilityKind, **changes: Any) -> Any:
    caps = [
        cap.model_copy(update=changes) if cap.kind is kind else cap for cap in view.capabilities
    ]
    return view.model_copy(update={"capabilities": caps})


def test_offline_stale_or_unknown_state_is_never_already_satisfied(client: TestClient) -> None:
    actor, snap = _owner_snapshot(client)
    lock_view = snap.views["dev-front-lock"]
    variants = {
        "offline": lock_view.model_copy(update={"connectivity": Connectivity.OFFLINE}),
        "unknown connectivity": lock_view.model_copy(update={"connectivity": Connectivity.UNKNOWN}),
        "stale reading": _with_capability(
            lock_view, CapabilityKind.LOCK, status=DisplayStatus.STALE
        ),
        "unknown reading": _with_capability(
            lock_view, CapabilityKind.LOCK, status=DisplayStatus.UNKNOWN
        ),
    }
    for name, view in variants.items():
        status, steps, _ = _check(
            client, actor, [LOCK_LOCKED], {**snap.views, "dev-front-lock": view}
        )
        assert not steps[0].already_satisfied, name
        assert status is not PlanStatus.ANSWERED, name


def test_a_command_in_progress_is_not_treated_as_satisfied(client: TestClient) -> None:
    actor, snap = _owner_snapshot(client)
    light = snap.views["dev-living-light"]
    pending = _with_capability(light, CapabilityKind.ON_OFF, pending_command_id="cmd-in-flight")
    status, steps, _ = _check(
        client, actor, [LIGHT_OFF], {**snap.views, "dev-living-light": pending}
    )
    assert not steps[0].already_satisfied
    assert status is not PlanStatus.ANSWERED


def test_a_guest_gets_no_action_from_an_already_satisfied_request(client: TestClient) -> None:
    guest = Actor(user_id="user-guest", home_id=HOME_ID, role=Role.GUEST)
    _, snap = _owner_snapshot(client)
    status, steps, _ = _check(client, guest, [LIGHT_OFF], snap.views)
    # The light is already off, but a guest may not control it: the step is denied, never skipped
    # into a benign answer, and nothing becomes runnable.
    assert steps[0].outcome == "deny" and not steps[0].already_satisfied
    # C-6B-11: a role denial has its own status. It was REJECTED before; the change is intentional
    # and the safety property is unchanged: the denied plan is never runnable.
    assert status is PlanStatus.AUTHORIZATION_DENIED
    assert status not in (PlanStatus.READY, PlanStatus.NEEDS_CONFIRMATION)


def test_a_model_plan_that_is_already_satisfied_stores_no_step_for_approval(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            "plan",
            "Khóa cửa và bật đèn phòng khách.",
            steps=[LOCK_LOCKED.model_dump(mode="json"), LIGHT_ON.model_dump(mode="json")],
        )
    )
    created = client.post(
        PLANS, json={"message": "Khóa cửa và bật đèn phòng khách giúp tôi."}, headers=OWNER
    ).json()
    assert created["can_run"] is True and created["digest"] is not None
    approved = client.post(
        f"{PLANS}/{created['plan_id']}/approve", json={"digest": created["digest"]}, headers=OWNER
    )
    assert approved.status_code == 200, approved.text
    stored = client.get(f"{PLANS}/{created['plan_id']}", headers=OWNER).json()
    # Approval covers exactly the stored steps. The satisfied lock is not among them, so the
    # approved plan cannot send a lock command, and nothing was added after approval.
    assert [s["device_id"] for s in stored["steps"]] == ["dev-living-light"]
    executed = client.post(f"{PLANS}/{created['plan_id']}/execute", headers=OWNER)
    assert executed.status_code == 200, executed.text
    assert not [c for c in _commands(client) if c.device_id == "dev-front-lock"]


def test_an_advisory_reply_with_a_denied_step_is_never_runnable(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            "advisory",
            "Có thể mở khóa cửa khi bạn về.",
            steps=[{"device_id": "dev-ghost", "capability": "lock", "value": "unlocked"}],
        )
    )
    body = client.post(
        PLANS, json={"message": "Tối nay khi tôi về, nên mở khóa cửa giúp tôi nhé."}, headers=OWNER
    ).json()
    assert body["status"] == "advisory" and body["can_run"] is False
    assert body["digest"] is None and _commands(client) == []
