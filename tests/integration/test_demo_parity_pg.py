"""Demo functional parity (V5.0.4) against isolated PostgreSQL.

Demo accounts are shared by every visitor, so these tests check both sides of the change: the
same workflows as a private account (owner self-confirmation, mixed plans, member requests with
owner approval, scenes) and the boundaries between visitors (a visitor's group token decides who
may see or decide a request, and a demo session never changes shared state).

Each ``Browser`` is one visitor's cookie jar. Sign-ins from the same browser keep its demo group,
as they do in a real browser; two browsers are two unrelated visitors.
"""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from auth_helpers import ORIGIN, Stack
from test_ai_quota_pg import _LIGHT_ON, _UNLOCK, MODEL_PATH, PlanProvider
from test_demo_login_api import DemoWorld, _set_demo_passwords

from smarthome.auth.demo_login import DEMO_GROUP_COOKIE
from smarthome.control.scenes import Scene, SceneStep
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind

H = f"/api/v1/homes/{HOME_ID}"
HEATER_ON = {
    "device_id": "dev-water-heater",
    "capability": "on_off",
    "value": True,
    "why": "bình nóng lạnh",
}
BEDROOM_ON = {
    "device_id": "dev-bedroom-light",
    "capability": "on_off",
    "value": True,
    "why": "đèn phòng ngủ",
}
TV_ON = {"device_id": "dev-living-tv", "capability": "on_off", "value": True, "why": "tivi"}
REQUIRED_EXAMPLE = "Tôi muốn bật bình nóng lạnh và bật đèn phòng ngủ, bật tivi."


class Browser:
    """One visitor's browser: one cookie jar, so the demo group survives role switches."""

    def __init__(self, world: DemoWorld) -> None:
        self.client = world.client()
        self.csrf: str | None = None

    def sign_in(self, role: str) -> Any:
        headers = {"Origin": ORIGIN}
        if self.csrf is not None:
            headers["X-CSRF-Token"] = self.csrf  # a caller with a session must prove it
        resp = self.client.post("/api/v1/auth/demo-login", json={"role": role}, headers=headers)
        assert resp.status_code == 200, resp.text
        self.csrf = resp.json()["csrf_token"]
        return resp

    def _headers(self) -> dict[str, str]:
        assert self.csrf is not None, "sign in first"
        return {"Origin": ORIGIN, "X-CSRF-Token": self.csrf}

    def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.client.post(f"{H}{path}", json=body or {}, headers=self._headers())

    def get(self, path: str) -> Any:
        return self.client.get(f"{H}{path}", headers=self._headers())

    def put(self, path: str, body: dict[str, Any]) -> Any:
        return self.client.put(f"{H}{path}", json=body, headers=self._headers())

    def delete(self, path: str) -> Any:
        return self.client.delete(f"{H}{path}", headers=self._headers())

    def plan(self, message: str) -> Any:
        return self.post("/plans", {"message": message})


@pytest.fixture
def world(stack: Stack) -> Iterator[DemoWorld]:
    _set_demo_passwords(stack)
    demo = DemoWorld(stack, **MODEL_PATH)
    demo.app.state.planner_provider = PlanProvider(_LIGHT_ON)
    yield demo
    demo.stop()


def _approve_and_run(browser: Browser, plan: dict[str, Any], *, confirm: bool) -> Any:
    approved = browser.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]})
    assert approved.status_code == 200, approved.text
    return browser.post(f"/plans/{plan['plan_id']}/execute", {"confirm_sensitive": confirm})


def _pending_ids(browser: Browser) -> list[str]:
    body = browser.get("/approvals").json()
    return [item["command"]["id"] for item in body["items"]]


# ---- sensitive actions for a demo owner ---------------------------------------------------------


def test_demo_owner_confirms_its_own_sensitive_plan_step(world: DemoWorld) -> None:
    world.app.state.planner_provider = PlanProvider(_UNLOCK)
    owner = Browser(world)
    owner.sign_in("owner")
    plan = owner.plan("mở khóa cửa trước").json()
    assert plan["status"] == "needs_confirmation"
    executed = _approve_and_run(owner, plan, confirm=True)
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "succeeded"
    assert "session_binding" not in executed.text  # internal, never returned


def test_mixed_plan_runs_ordinary_steps_and_waits_for_the_sensitive_one(world: DemoWorld) -> None:
    world.app.state.planner_provider = PlanProvider(_LIGHT_ON, _UNLOCK)
    owner = Browser(world)
    owner.sign_in("owner")
    plan = owner.plan("bật đèn phòng khách và mở khóa cửa").json()
    run = _approve_and_run(owner, plan, confirm=False).json()
    assert [step["status"] for step in run["results"]] == ["succeeded", "awaiting_confirmation"]
    assert run["status"] == "stopped"
    # The waiting step is an ordinary command in the approval centre of the same visitor.
    pending = _pending_ids(owner)
    assert len(pending) == 1
    decided = owner.post(f"/commands/{pending[0]}/confirmation", {"approve": True})
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] in {"requested", "dispatched", "succeeded"}


def test_required_example_is_a_three_device_plan_with_owner_confirmation(world: DemoWorld) -> None:
    world.app.state.planner_provider = PlanProvider(HEATER_ON, BEDROOM_ON, TV_ON)
    owner = Browser(world)
    owner.sign_in("owner")
    plan = owner.plan(REQUIRED_EXAMPLE).json()
    assert plan["status"] == "needs_confirmation"
    assert len(plan["steps"]) == 3
    run = _approve_and_run(owner, plan, confirm=True).json()
    assert run["status"] == "succeeded"
    assert run["verified"] == 3


# ---- member requests and owner decisions --------------------------------------------------------


def test_member_request_is_approved_by_the_owner_of_the_same_visitor(world: DemoWorld) -> None:
    visitor = Browser(world)
    visitor.sign_in("member")
    record = visitor.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    assert record["status"] == "awaiting_confirmation"
    assert "session_binding" not in str(record)  # internal: never part of a response
    assert visitor.get("/approvals").status_code == 403  # a member never decides
    visitor.sign_in("owner")  # same browser: same visitor
    assert _pending_ids(visitor) == [record["id"]]
    decided = visitor.post(f"/commands/{record['id']}/confirmation", {"approve": True})
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] in {"requested", "dispatched", "succeeded"}


def test_member_request_can_be_rejected_by_the_owner(world: DemoWorld) -> None:
    visitor = Browser(world)
    visitor.sign_in("member")
    record = visitor.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    visitor.sign_in("owner")
    decided = visitor.post(f"/commands/{record['id']}/confirmation", {"approve": False})
    assert decided.status_code == 200 and decided.json()["status"] == "cancelled"
    assert _pending_ids(visitor) == []


def test_unrelated_visitor_cannot_see_or_decide_another_visitors_request(world: DemoWorld) -> None:
    first = Browser(world)
    first.sign_in("member")
    record = first.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    stranger = Browser(world)
    stranger.sign_in("owner")
    assert _pending_ids(stranger) == []
    for approve in (True, False):
        refused = stranger.post(f"/commands/{record['id']}/confirmation", {"approve": approve})
        assert refused.status_code == 404, refused.text
    # The request is untouched and still decidable by its own visitor.
    first.sign_in("owner")
    assert _pending_ids(first) == [record["id"]]


def test_a_request_can_be_decided_only_once(world: DemoWorld) -> None:
    visitor = Browser(world)
    visitor.sign_in("member")
    record = visitor.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    visitor.sign_in("owner")
    assert visitor.post(f"/commands/{record['id']}/confirmation", {"approve": False}).status_code
    again = visitor.post(f"/commands/{record['id']}/confirmation", {"approve": True})
    assert again.status_code == 409


def test_an_expired_request_cannot_be_approved(
    world: DemoWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor = Browser(world)
    visitor.sign_in("member")
    record = visitor.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    visitor.sign_in("owner")
    control = world.app.state.control
    later = control.now() + timedelta(days=1)
    monkeypatch.setattr(control, "_clock", lambda: later)
    assert _pending_ids(visitor) == []
    expired = visitor.post(f"/commands/{record['id']}/confirmation", {"approve": True})
    assert expired.status_code == 409, expired.text


# ---- scenes inside the demo isolation boundary --------------------------------------------------


def test_demo_owner_manages_its_own_scenes_and_others_cannot_see_them(world: DemoWorld) -> None:
    owner = Browser(world)
    owner.sign_in("owner")
    created = _create_scene(owner, "Đi ngủ")
    assert created.status_code == 201, created.text
    assert "session_binding" not in created.text  # internal: never part of a response
    scene_id = created.json()["id"]
    assert scene_id in [s["id"] for s in owner.get("/scenes").json()]
    run = owner.post(f"/scenes/{scene_id}/runs")
    assert run.status_code == 202, run.text

    stranger = Browser(world)
    stranger.sign_in("owner")
    assert scene_id not in [s["id"] for s in stranger.get("/scenes").json()]
    assert stranger.get(f"/scenes/{scene_id}").status_code == 404
    assert stranger.post(f"/scenes/{scene_id}/runs").status_code == 404
    assert stranger.put(f"/scenes/{scene_id}", _scene_body("Hỏng")).status_code == 404
    assert stranger.delete(f"/scenes/{scene_id}").status_code == 404
    assert scene_id not in [r["scene_id"] for r in stranger.get("/scene-runs").json()]

    # The owner still has it, unchanged by the stranger's attempts.
    assert owner.get(f"/scenes/{scene_id}").json()["name"] == "Đi ngủ"
    assert owner.delete(f"/scenes/{scene_id}").status_code == 204


def test_demo_owner_cannot_change_a_household_scene(world: DemoWorld) -> None:
    shared = Scene(
        id="scene-household",
        home_id=HOME_ID,
        name="Nhà chung",
        steps=[
            SceneStep(device_id="dev-living-light", capability=CapabilityKind.ON_OFF, value=True)
        ],
        created_at=world.app.state.control.now(),
        updated_at=world.app.state.control.now(),
    )
    # The household scene is written straight to the store: the API cannot create one (V5.0.4).
    world._lifespan.portal.call(world.app.state.scenes._store.save_scene, shared)
    owner = Browser(world)
    owner.sign_in("owner")
    assert owner.get("/scenes/scene-household").status_code == 200  # visible to everyone
    assert owner.put("/scenes/scene-household", _scene_body("Đổi tên")).status_code == 403
    assert owner.delete("/scenes/scene-household").status_code == 403
    assert owner.post("/scenes/scene-household/runs").status_code == 202  # running is allowed


def test_demo_guest_cannot_decide_or_change_scenes(world: DemoWorld) -> None:
    guest = Browser(world)
    guest.sign_in("guest")
    assert _create_scene(guest, "Khách").status_code == 403
    assert guest.get("/approvals").status_code == 403


# ---- the demo group cookie ----------------------------------------------------------------------


def test_demo_login_issues_a_group_that_survives_role_switches(world: DemoWorld) -> None:
    browser = Browser(world)
    first = browser.sign_in("member")
    group = first.cookies.get(DEMO_GROUP_COOKIE)
    assert group is not None and len(group) == 43
    second = browser.sign_in("owner")
    assert second.cookies.get(DEMO_GROUP_COOKIE) in (None, group)  # kept, not reissued
    assert browser.client.cookies.get(DEMO_GROUP_COOKIE) == group


def test_a_malformed_group_cookie_is_not_trusted(world: DemoWorld) -> None:
    victim = Browser(world)
    victim.sign_in("member")
    record = victim.post(
        "/commands", {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"}
    ).json()
    attacker = Browser(world)
    attacker.client.cookies.set(DEMO_GROUP_COOKIE, "not-a-real-group")
    attacker.sign_in("owner")
    assert _pending_ids(attacker) == []
    assert (
        attacker.post(f"/commands/{record['id']}/confirmation", {"approve": True}).status_code
        == 404
    )


# ---- helpers ------------------------------------------------------------------------------------


def _scene_body(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "steps": [{"device_id": "dev-living-light", "capability": "on_off", "value": True}],
    }


def _create_scene(browser: Browser, name: str) -> Any:
    return browser.post("/scenes", _scene_body(name))


# ---- simulator-only boundary --------------------------------------------------------------------


def test_demo_visitor_is_refused_in_a_home_that_is_not_simulator_only(
    world: DemoWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor = Browser(world)
    visitor.sign_in("owner")
    pending = visitor.post(
        "/commands", {"device_id": "dev-living-light", "capability": "on_off", "value": True}
    )
    assert pending.status_code == 202, pending.text
    created = _create_scene(visitor, "Ánh sáng")
    assert created.status_code == 201, created.text
    control = world.app.state.control
    monkeypatch.setattr(control, "home_is_simulator_only", lambda home_id: False)
    for resp in (
        visitor.post(
            "/commands", {"device_id": "dev-living-light", "capability": "on_off", "value": False}
        ),
        visitor.post(f"/commands/{pending.json()['id']}/confirmation", {"approve": True}),
        visitor.post(f"/scenes/{created.json()['id']}/runs"),
    ):
        assert resp.status_code == 403, resp.text
        assert resp.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"
