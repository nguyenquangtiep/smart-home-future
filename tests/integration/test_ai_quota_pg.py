"""AI quota ledger and safe demo AI execution on PostgreSQL (V5.0.2, migration 0007).

Isolated test databases only (``SMARTHOME_TEST_DATABASE_URL``), synthetic demo accounts, the
simulator, and a deterministic provider double: no live AI call and no real device.
"""

import asyncio
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from auth_helpers import ORIGIN, Stack, run
from fastapi.testclient import TestClient
from test_demo_login_api import DemoWorld, _set_demo_passwords

from smarthome.agent.llm import Completion
from smarthome.agent.quota import (
    Attempt,
    AttemptState,
    QuotaExceededError,
    QuotaLimits,
    QuotaPool,
    QuotaScope,
    QuotaSubject,
)
from smarthome.api.security import COOKIE_NAME
from smarthome.demo_home import HOME_ID
from smarthome.persistence import migrate
from smarthome.persistence.ai_quota_store import PostgresQuotaStore
from smarthome.persistence.postgres import connect

H = f"/api/v1/homes/{HOME_ID}"
T0 = datetime(2026, 12, 9, 18, 0, tzinfo=UTC)
LIMITS = QuotaLimits(
    global_daily=6,
    global_per_minute=4,
    private_daily=4,
    demo_daily=4,
    visitor_daily=3,
    visitor_per_minute=2,
    concurrency=1,
    tokens_per_minute=100_000,
    max_prompt_chars=40_000,
    provider_daily=10,
    provider_per_minute=5,
    provider_tokens_per_minute=200_000,
    reserved_daily=2,
    timezone="America/Los_Angeles",
)


# The demo pool is as large as the global day, so the rolling minute is the binding limit.
# These tests exercise the provider and quota path: the V5.0.3 deterministic router is off so
# every request reaches the scripted provider. test_deterministic_* below keeps it on.
MODEL_PATH = {"ai_intent_router_enabled": False}
BURST = QuotaLimits(**{**LIMITS.__dict__, "demo_daily": 6})


def _subject(index: int, pool: QuotaPool = QuotaPool.DEMO) -> QuotaSubject:
    key = f"{index:032x}"
    return QuotaSubject(pool, key, key if pool is QuotaPool.DEMO else None)


def _open(dsn: str) -> PostgresQuotaStore:
    return run(PostgresQuotaStore.open(dsn))


# ---- the ledger --------------------------------------------------------------------------------


def test_concurrent_reservations_from_two_instances_never_exceed_the_limit(pg_dsn: str) -> None:
    """Two stores (two connections, as during a zero-downtime handover) reserve at once."""
    stores = [_open(pg_dsn), _open(pg_dsn)]

    def attempt(index: int) -> str:
        store = stores[index % 2]
        try:
            asyncio.run(store.reserve(_subject(index), 100, T0, BURST, f"a-{index}"))
            return "granted"
        except QuotaExceededError as denied:
            return denied.scope.value

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(attempt, range(12)))
    finally:
        for store in stores:
            run(store.close())
    assert results.count("granted") == BURST.global_per_minute
    assert set(results) - {"granted"} == {QuotaScope.GLOBAL_MINUTE.value}
    with connect(pg_dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM ai_quota_attempts").fetchone()["n"] == 4
        denied = conn.execute("SELECT scope, count FROM ai_quota_denials").fetchall()
    assert denied == [{"scope": "global_minute", "count": 8}]


def test_counters_survive_a_restart(pg_dsn: str) -> None:
    store = _open(pg_dsn)
    for index in range(LIMITS.private_daily):
        at = T0 + timedelta(seconds=61 * index)
        attempt = run(store.reserve(_subject(9, QuotaPool.PRIVATE), 100, at, LIMITS, f"p-{index}"))
        run(store.finish(attempt.id, AttemptState.COMPLETED, 10, 5, at))
    run(store.close())

    reopened = _open(pg_dsn)  # a new process after a restart
    try:
        later = T0 + timedelta(minutes=30)
        with pytest.raises(QuotaExceededError) as caught:
            run(reopened.reserve(_subject(9, QuotaPool.PRIVATE), 100, later, LIMITS, "p-next"))
        assert caught.value.scope is QuotaScope.POOL_DAY
        rows = run(reopened.day_rows(T0.date()))
        assert len(rows) == 4 and all(row.reported for row in rows)
    finally:
        run(reopened.close())


def test_exact_daily_boundary_and_reset_on_postgres(pg_dsn: str) -> None:
    store = _open(pg_dsn)
    try:
        at = T0
        for index in range(LIMITS.global_daily):
            pool = QuotaPool.PRIVATE if index < 3 else QuotaPool.DEMO
            attempt = run(store.reserve(_subject(index, pool), 100, at, LIMITS, f"d-{index}"))
            run(store.finish(attempt.id, AttemptState.COMPLETED, None, None, at))
            at += timedelta(seconds=61)
        with pytest.raises(QuotaExceededError) as caught:
            run(store.reserve(_subject(50), 100, at, LIMITS, "d-over"))
        assert caught.value.scope is QuotaScope.GLOBAL_DAY
        # Midnight Pacific (08:00 UTC in December) starts a new provider day.
        next_day = datetime(2026, 12, 10, 8, 0, 1, tzinfo=UTC)
        granted = run(store.reserve(_subject(50), 100, next_day, LIMITS, "d-next"))
        assert isinstance(granted, Attempt) and granted.quota_day.isoformat() == "2026-12-10"
        assert run(store.purge(granted.quota_day)) == 6
    finally:
        run(store.close())


def test_released_attempts_do_not_count_and_stores_reject_raw_keys(pg_dsn: str) -> None:
    store = _open(pg_dsn)
    try:
        attempt = run(store.reserve(_subject(1), 100, T0, LIMITS, "r-1"))
        run(store.finish(attempt.id, AttemptState.RELEASED, None, None, T0))
        run(store.reserve(_subject(1), 100, T0, LIMITS, "r-2"))  # not blocked by the release
        raw = QuotaSubject(QuotaPool.DEMO, "203.0.113.7", None)
        with pytest.raises(Exception, match="check"):
            run(store.reserve(raw, 100, T0 + timedelta(seconds=61), LIMITS, "r-3"))
    finally:
        run(store.close())


def test_migration_0007_downgrades_and_upgrades_cleanly(empty_pg_dsn: str) -> None:
    # The head moves with every new migration; the rollback must still cover 0007 and above.
    head = migrate.latest_version()
    with connect(empty_pg_dsn) as conn:
        migrate.upgrade(conn)
        assert migrate.current_version(conn) == head
        assert migrate.downgrade(conn, 6) == list(range(head, 6, -1))
        tables = conn.execute("SELECT to_regclass('ai_quota_attempts') AS t").fetchone()["t"]
        column = conn.execute(
            "SELECT count(*) AS n FROM information_schema.columns"
            " WHERE table_name = 'plans' AND column_name = 'session_binding'"
        ).fetchone()["n"]
        assert tables is None and column == 0
        assert migrate.upgrade(conn) == list(range(7, head + 1))
        assert migrate.current_version(conn) == head


# ---- safe demo AI execution over HTTP ------------------------------------------------------------

_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True, "why": "x"}
_UNLOCK = {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked", "why": "x"}


class PlanProvider:
    """Deterministic provider double: always proposes the given steps."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, *steps: dict[str, Any]) -> None:
        self.reply = json.dumps({"status": "plan", "summary": "Kế hoạch thử", "steps": list(steps)})
        self.calls = 0
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        self.prompts.append(user)
        return Completion(self.reply, input_tokens=300, output_tokens=60)


class Visitor:
    """One demo sign-in: its own server-side session, cookie and CSRF token."""

    def __init__(self, world: DemoWorld, role: str) -> None:
        resp = world.client().post(
            "/api/v1/auth/demo-login", json={"role": role}, headers={"Origin": ORIGIN}
        )
        assert resp.status_code == 200, resp.text
        self.client: TestClient = world.client(cookie=resp.cookies.get(COOKIE_NAME))
        self.headers = {"Origin": ORIGIN, "X-CSRF-Token": resp.json()["csrf_token"]}

    def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.client.post(f"{H}{path}", json=body or {}, headers=self.headers)

    def get(self, path: str) -> Any:
        return self.client.get(f"{H}{path}", headers=self.headers)

    def plan(self, message: str = "bật đèn phòng khách") -> Any:
        return self.post("/plans", {"message": message})


@pytest.fixture
def world(stack: Stack) -> Iterator[DemoWorld]:
    _set_demo_passwords(stack)
    demo = DemoWorld(stack, **MODEL_PATH)
    demo.app.state.planner_provider = PlanProvider(_LIGHT_ON)
    yield demo
    demo.stop()


def test_demo_owner_plans_approves_and_runs_on_the_simulator(world: DemoWorld) -> None:
    owner = Visitor(world, "owner")
    plan = owner.plan().json()
    assert plan["status"] == "ready" and plan["can_run"] is True
    approved = owner.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]})
    assert approved.status_code == 200, approved.text
    executed = owner.post(f"/plans/{plan['plan_id']}/execute")
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "succeeded"
    # The binding is internal: it never appears in a response.
    assert "session_binding" not in executed.text
    # Execution went through the normal command path, recorded like any command.
    history = owner.get("/commands").json()
    items = history["items"] if isinstance(history, dict) else history
    assert any(item["device_id"] == "dev-living-light" for item in items)


def test_demo_member_can_plan_and_run_its_own_plan(world: DemoWorld) -> None:
    member = Visitor(world, "member")
    plan = member.plan().json()
    assert (
        member.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]}).status_code
        == 200
    )
    assert member.post(f"/plans/{plan['plan_id']}/execute").json()["status"] == "succeeded"


def test_another_session_of_the_same_demo_account_cannot_touch_the_plan(world: DemoWorld) -> None:
    first = Visitor(world, "owner")
    second = Visitor(world, "owner")  # another visitor, same shared account
    plan = first.plan().json()
    plan_id = plan["plan_id"]
    assert second.get(f"/plans/{plan_id}").status_code == 404
    assert second.post(f"/plans/{plan_id}/approve", {"digest": plan["digest"]}).status_code == 404
    assert second.post(f"/plans/{plan_id}/reject").status_code == 404
    assert first.post(f"/plans/{plan_id}/approve", {"digest": plan["digest"]}).status_code == 200
    assert second.post(f"/plans/{plan_id}/execute").status_code == 404
    assert first.post(f"/plans/{plan_id}/execute").json()["status"] == "succeeded"


def test_demo_owner_may_approve_its_own_sensitive_plan(world: DemoWorld) -> None:
    """V5.0.4: demo owners get the same confirmation workflow as private owners."""
    world.app.state.planner_provider = PlanProvider(_UNLOCK)
    owner = Visitor(world, "owner")
    plan = owner.plan("Mở khóa cửa chính giúp tôi.").json()
    assert plan["status"] == "needs_confirmation"
    approved = owner.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]})
    assert approved.status_code == 200, approved.text


def test_a_member_never_gets_a_sensitive_plan_confirmed(world: DemoWorld) -> None:
    """V5.0.4: a member's sensitive plan needs the owner; the member cannot approve it."""
    world.app.state.planner_provider = PlanProvider(_UNLOCK)
    member = Visitor(world, "member")
    plan = member.plan("Mở khóa cửa chính giúp tôi.").json()
    refused = member.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]})
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "OWNER_REQUIRED"


def test_an_unrequested_sensitive_step_never_becomes_runnable(world: DemoWorld) -> None:
    """The gate blocks a lock step the message did not ask for, even when the model proposes it."""
    world.app.state.planner_provider = PlanProvider(_UNLOCK)
    owner = Visitor(world, "owner")
    reply = owner.plan("bật đèn phòng khách").json()
    assert reply["status"] == "clarify" and reply["can_run"] is False
    assert reply["steps"] == []


def test_demo_conversations_never_mix_between_visitors(world: DemoWorld) -> None:
    """V5.0.3: two visitors of the same shared demo account; the server keeps no conversation,
    so one visitor's earlier turns never reach the other's prompt."""
    provider: PlanProvider = world.app.state.planner_provider
    first = Visitor(world, "owner")
    second = Visitor(world, "owner")
    marker = "Cuộc trò chuyện riêng của khách thứ nhất"
    history = [
        {"role": "user", "text": marker},
        {"role": "assistant", "text": "Bạn muốn phòng nào?"},
    ]
    assert (
        first.post("/plans", {"message": "Phòng khách nha.", "history": history}).status_code == 200
    )
    assert second.post("/plans", {"message": "Phòng khách nha."}).status_code == 200
    assert marker in provider.prompts[0]
    assert marker not in provider.prompts[1] and "<conversation>" not in provider.prompts[1]
    # Nothing of the conversation is stored with the interaction record.
    with connect(world.stack.dsn) as conn:
        rows = conn.execute("SELECT to_jsonb(ai_interactions)::text AS row FROM ai_interactions")
        assert all(marker not in row["row"] for row in rows)


def test_demo_guest_is_blocked_from_ai_planning(world: DemoWorld) -> None:
    guest = Visitor(world, "guest")
    assert guest.plan().status_code == 403
    assert guest.get("/ai-quota").status_code == 403
    assert guest.get("/ai-quota/summary").status_code == 403
    assert world.app.state.planner_provider.calls == 0


def test_demo_ai_is_refused_when_the_home_is_not_simulator_only(
    world: DemoWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = Visitor(world, "owner")
    plan = owner.plan().json()
    control = world.app.state.control
    monkeypatch.setattr(control, "home_is_simulator_only", lambda home_id: False)
    for resp in (
        owner.plan(),
        owner.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]}),
        owner.post(f"/plans/{plan['plan_id']}/execute"),
    ):
        assert resp.status_code == 403
        assert resp.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"
    assert world.app.state.planner_provider.calls == 1


def test_other_demo_writes_stay_refused(world: DemoWorld) -> None:
    owner = Visitor(world, "owner")
    behaviour = owner.client.put(
        f"{H}/simulator/devices/dev-living-light/behavior",
        json={"behavior": "silent"},
        headers=owner.headers,
    )
    assert behaviour.status_code == 403
    assert behaviour.json()["detail"]["code"] == "DEMO_SESSION_LIMITED"


def test_demo_visitor_quota_holds_across_new_sign_ins(stack: Stack) -> None:
    _set_demo_passwords(stack)
    world = DemoWorld(stack, ai_quota_demo_visitor_daily=2, **MODEL_PATH)
    provider = PlanProvider(_LIGHT_ON)
    world.app.state.planner_provider = provider
    try:
        first = Visitor(world, "owner")
        assert first.plan().status_code == 200
        assert first.plan().status_code == 200
        third = first.plan()
        assert third.status_code == 429
        assert third.json()["detail"]["scope"] == "visitor_day"
        assert "Retry-After" in third.headers
        # A new sign-in is a new session, but the same network keeps the same allowance.
        second = Visitor(world, "member")
        again = second.plan()
        assert again.status_code == 429 and again.json()["detail"]["scope"] == "network_day"
        assert provider.calls == 2
        mine = first.get("/ai-quota").json()
        assert mine["pool"] == "demo" and mine["today"] == {"limit": 2, "used": 2, "remaining": 0}
        # The first session has spent its own daily cap, so that cap is what limits it.
        assert mine["personal_remaining"] == 0 and mine["shared_limited"] is False
        # Two sessions on one network: the second session's own use is 0, and the shared network
        # cap (spent by the first session) is what limits it, not the first session's count.
        theirs = second.get("/ai-quota")
        assert theirs.status_code == 200
        assert theirs.json()["today"] == {"limit": 2, "used": 0, "remaining": 0}
        assert theirs.json()["personal_remaining"] == 2 and theirs.json()["shared_limited"] is True
        assert theirs.headers["cache-control"] == "private, no-store"
    finally:
        world.stop()


def test_demo_owner_summary_never_shows_private_usage(world: DemoWorld) -> None:
    quota = world.app.state.quota
    private = QuotaSubject(QuotaPool.PRIVATE, "f" * 32, None)
    attempt = world._lifespan.portal.call(quota.reserve, private, 500)
    world._lifespan.portal.call(quota.finish, attempt, True, None)
    owner = Visitor(world, "owner")
    owner.plan()
    body = owner.get("/ai-quota/summary").json()
    assert body["visibility"] == "demo" and body["system"] is None
    assert [pool["pool"] for pool in body["pools"]] == ["demo"]
    assert body["pools"][0]["completed"] == 1 and body["provider_attempts"] == 1
    assert all(item["pool"] == "demo" for item in body["denied"])
    # The demo visitor's own view counts only demo usage.
    assert owner.get("/ai-quota").json()["today"]["used"] == 1


def test_demo_plans_stay_inside_the_demo_home(world: DemoWorld) -> None:
    owner = Visitor(world, "owner")
    plan_id = owner.plan().json()["plan_id"]
    other = owner.client.get(f"/api/v1/homes/home-other/plans/{plan_id}", headers=owner.headers)
    assert other.status_code == 404
    with connect(world.stack.dsn) as conn:
        row = conn.execute("SELECT session_binding FROM plans WHERE id = %s", (plan_id,)).fetchone()
    assert row is not None and len(row["session_binding"]) == 64


# ---- private account in its own home ----------------------------------------------------------

PRIVATE_HOME = "home-private"
PRIVATE_EMAIL = "owner@private.example"
PRIVATE_PASSWORD = "private-owner-passphrase-0123"


def _provision_private_owner(stack: Stack) -> None:
    """The documented procedure: a separate simulated home, then its owner through the store the
    `python -m smarthome.auth create-owner` command uses (password hashed, never stored raw)."""
    from smarthome.auth import passwords
    from smarthome.auth.store import PostgresAuthStore
    from smarthome.persistence.seed import seed_private_home

    assert run(seed_private_home(stack.settings, PRIVATE_HOME, "Nhà riêng")) == "created"
    assert run(seed_private_home(stack.settings, PRIVATE_HOME, "Nhà riêng")) == "exists"

    async def owner() -> None:
        store = await PostgresAuthStore.open(stack.dsn)
        hashed = await passwords.hash_password(PRIVATE_PASSWORD)
        await store.create_owner(
            PRIVATE_HOME, PRIVATE_EMAIL, "Chủ nhà riêng", hashed, stack.clock()
        )
        await store.close()

    run(owner())


def test_private_owner_uses_ai_in_a_home_demo_accounts_never_see(stack: Stack) -> None:
    _set_demo_passwords(stack)
    _provision_private_owner(stack)
    world = DemoWorld(stack, **MODEL_PATH)
    world.app.state.planner_provider = PlanProvider(
        {**_LIGHT_ON, "device_id": f"{PRIVATE_HOME}-dev-living-light"}
    )
    try:
        login = world.client().post(
            "/api/v1/auth/login",
            json={"email": PRIVATE_EMAIL, "password": PRIVATE_PASSWORD},
            headers={"Origin": ORIGIN},
        )
        assert login.status_code == 200, login.text
        assert [home["id"] for home in login.json()["homes"]] == [PRIVATE_HOME]
        private = world.client(cookie=login.cookies.get(COOKIE_NAME))
        headers = {"Origin": ORIGIN, "X-CSRF-Token": login.json()["csrf_token"]}
        base = f"/api/v1/homes/{PRIVATE_HOME}"
        plan = private.post(f"{base}/plans", json={"message": "bật đèn"}, headers=headers).json()
        assert plan["status"] == "ready"
        assert private.get(f"{base}/ai-quota", headers=headers).json()["pool"] == "private"
        system = private.get(f"{base}/ai-quota/summary", headers=headers).json()
        assert system["visibility"] == "system" and system["system"]["daily"]["used"] == 1

        demo_owner = Visitor(world, "owner")
        # The private home does not exist for demo accounts, and neither do its records.
        assert (
            demo_owner.client.get(
                f"{base}/plans/{plan['plan_id']}", headers=demo_owner.headers
            ).status_code
            == 404
        )
        assert (
            demo_owner.client.get(f"{base}/ai-interactions", headers=demo_owner.headers).status_code
            == 404
        )
        assert demo_owner.get("/ai-interactions").json()["items"] == []
        # V5.0.3: approval centres are household-scoped in both directions.
        assert (
            demo_owner.client.get(f"{base}/approvals", headers=demo_owner.headers).status_code
            == 404
        )
        assert private.get(f"{H}/approvals", headers=headers).status_code == 404
        assert private.get(f"{base}/approvals", headers=headers).json()["count"] == 0
        summary = demo_owner.get("/ai-quota/summary").json()
        assert summary["system"] is None and [p["pool"] for p in summary["pools"]] == ["demo"]
        assert summary["pools"][0]["completed"] == 0
        # The private home is served by a simulator only, like the demo home.
        assert world.app.state.control.home_is_simulator_only(PRIVATE_HOME)
    finally:
        world.stop()


# ---- V5.0.3: deterministic router on PostgreSQL ----------------------------------------------


@pytest.fixture
def routed_world(stack: Stack) -> Iterator[DemoWorld]:
    _set_demo_passwords(stack)
    demo = DemoWorld(stack)  # router on (the default)
    demo.app.state.planner_provider = PlanProvider(_LIGHT_ON)
    yield demo
    demo.stop()


def test_deterministic_demo_plan_uses_no_quota_and_is_recorded_as_such(
    routed_world: DemoWorld,
) -> None:
    owner = Visitor(routed_world, "owner")
    plan = owner.plan().json()
    assert plan["route"] == "deterministic" and plan["status"] == "ready"
    assert routed_world.app.state.planner_provider.calls == 0
    assert owner.get("/ai-quota").json()["today"]["used"] == 0
    approved = owner.post(f"/plans/{plan['plan_id']}/approve", {"digest": plan["digest"]})
    assert approved.status_code == 200, approved.text
    assert owner.post(f"/plans/{plan['plan_id']}/execute").json()["status"] == "succeeded"
    record = owner.get("/ai-interactions").json()["items"][0]
    assert record["route"] == "deterministic" and record["outcome"] == "deterministic"
    assert record["guardrail_codes"] == []
    summary = owner.get("/ai-interactions/summary").json()
    assert summary["provider_attempts"] == 0 and summary["routing"]["deterministic_count"] == 1


def test_context_of_one_demo_session_is_refused_in_another(routed_world: DemoWorld) -> None:
    first = Visitor(routed_world, "owner")
    asked = first.post("/plans", {"message": "Bật điều hòa và đặt nhiệt độ 27 độ."}).json()
    assert asked["status"] == "clarify"
    second = Visitor(routed_world, "owner")  # same demo account, another visitor's session
    body = {
        "message": "Phòng khách nha.",
        "context": asked["context"],
        "context_token": asked["context_token"],
    }
    replayed = second.post("/plans", body).json()
    assert "CONTEXT_REJECTED" in replayed["guardrails"]
    # Without the context the turn goes to the (scripted) model; nothing of the AC request leaks.
    assert all(step["device_id"] != "dev-living-ac" for step in replayed["steps"])
    # The session that received the context can still use it.
    resumed = first.post("/plans", body).json()
    assert resumed["status"] == "ready" and len(resumed["steps"]) == 2


def test_future_request_is_advisory_and_stores_no_plan_on_postgres(
    routed_world: DemoWorld,
) -> None:
    owner = Visitor(routed_world, "owner")
    reply = owner.post("/plans", {"message": "Bật đèn phòng khách lúc 11h đêm"}).json()
    assert reply["status"] == "advisory" and reply["can_run"] is False
    assert owner.get(f"/plans/{reply['plan_id']}").status_code == 404
    record = owner.get("/ai-interactions").json()["items"][0]
    assert record["status"] == "advisory" and "TEMPORAL_ADVISORY" in record["guardrail_codes"]
