"""V5 release check (G3 over PostgreSQL): dashboard metrics come from the real database, through the
real login endpoint, with owner-only access, household isolation and persistence across a restart.

Synthetic data only. Needs SMARTHOME_TEST_DATABASE_URL (each test gets a fresh migrated database).
"""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from auth_helpers import SECOND_HOME, Stack, add_second_home
from test_auth_api import PASSWORDS, World, email_of

from smarthome.agent.interactions import AiInteraction, ValidationSummary
from smarthome.agent.plan import PlanStatus
from smarthome.control.plans import PlanStatus as StoredPlanStatus
from smarthome.control.plans import PlanStep, StoredPlan
from smarthome.control.policy import POLICY_VERSION
from smarthome.demo_home import HOME_ID

H = f"/api/v1/homes/{HOME_ID}/ai-interactions"
SUMMARY = f"{H}/summary"
BASE = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


@pytest.fixture
def world(stack: Stack) -> Iterator[World]:
    """Demo household with owner, member and guest; a second household with its own owner."""
    add_second_home(stack.dsn)
    stack.create_user(email_of("owner"), PASSWORDS["owner"], "owner")
    stack.create_user(email_of("member"), PASSWORDS["member"], "member")
    stack.create_user(email_of("guest"), PASSWORDS["guest"], "guest")
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    started = World(stack).start()
    yield started
    started.stop()


def _record(
    index: int, at: datetime, status: PlanStatus, home_id: str = HOME_ID, **extra: object
) -> AiInteraction:
    fields: dict[str, object] = {
        "id": f"ai-rel-{home_id}-{index:03d}",
        "home_id": home_id,
        "actor_user_id": "user-member",
        "created_at": at,
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "status": status,
        "latency_ms": 100 + index * 10,
        "input_tokens": 100,
        "output_tokens": 30,
        "validation": ValidationSummary(proposed_steps=1, allowed=1),
        "policy_version": POLICY_VERSION,
        "plan_id": None,
    }
    fields.update(extra)
    return AiInteraction(**fields)  # type: ignore[arg-type]


def _seed_home_a(world: World) -> None:
    """Thirty synthetic records over five days: one disabled request, one provider failure, one
    stored plan.

    The plan is stored first, because the registry's foreign key requires the plan row to exist
    before a record may point at it. The planner follows the same order.
    """
    store = world.app.state.ai_interactions
    plan_at = BASE + timedelta(days=1, hours=7)
    asyncio.run(
        world.app.state.plan_store.create(
            StoredPlan(
                id="plan-rel-1",
                home_id=HOME_ID,
                status=StoredPlanStatus.SUCCEEDED,
                created_by="user-member",
                created_at=plan_at,
                expires_at=plan_at + timedelta(minutes=15),
                steps=[
                    PlanStep(
                        device_id="dev-living-light",
                        device_name="Đèn phòng khách",
                        capability="on_off",
                        value=False,
                    )
                ],
                digest="0" * 64,  # the digest format the database requires (64 hex characters)
            )
        )
    )
    cycle = [PlanStatus.READY, PlanStatus.CLARIFY, PlanStatus.REJECTED]
    for index in range(30):
        status = PlanStatus.LLM_UNAVAILABLE if index in (4, 11) else cycle[index % 3]
        extra: dict[str, object] = {"plan_id": "plan-rel-1" if index == 7 else None}
        if index == 4:  # what the planner writes when no provider is configured
            extra.update(provider=None, model=None, error_code="provider_disabled")
        if index == 11:  # what the planner writes when the configured provider failed
            extra.update(error_code="unavailable", input_tokens=None, output_tokens=None)
        if index == 7:
            status = PlanStatus.READY
        at = BASE + timedelta(days=index % 5, hours=index)
        asyncio.run(store.record(_record(index, at, status, **extra)))


def test_owner_summary_matches_the_postgres_rows(world: World) -> None:
    _seed_home_a(world)
    summary = world.api("owner").get(SUMMARY).json()

    rows = world.stack.rows(
        "SELECT status, latency_ms FROM ai_interactions WHERE home_id = %s", HOME_ID
    )
    assert summary["total"] == len(rows) == 30
    assert sum(1 for r in rows if r["status"] == "llm_unavailable") == 2
    assert summary["ai_disabled_count"] == 1
    assert summary["provider_failure_count"] == 1
    assert summary["provider_attempts"] == 29  # the disabled request called no provider
    assert summary["provider_failure_rate"] == pytest.approx(1 / 29)
    assert summary["unknown_outcome_count"] == 0
    assert summary["ready_count"] == sum(1 for r in rows if r["status"] == "ready")
    latencies = sorted(r["latency_ms"] for r in rows)
    assert summary["p50_latency_ms"] == latencies[14]  # nearest rank: ceil(0.50 * 30) = 15th value
    assert summary["p95_latency_ms"] == latencies[28]  # nearest rank: ceil(0.95 * 30) = 29th value
    assert summary["stored_plan_count"] == 1
    outcomes = {row["status"]: row["count"] for row in summary["stored_plan_outcomes"]}
    assert outcomes == {"succeeded": 1}
    assert summary["retention_enforcement"] == "manual"
    assert summary["policy_version"] == POLICY_VERSION


def test_date_range_is_inclusive_by_day_and_pages_cover_the_whole_range(world: World) -> None:
    _seed_home_a(world)
    owner = world.api("owner")
    day_two = owner.get(f"{SUMMARY}?from=2026-12-02&to=2026-12-02").json()
    expected = world.stack.rows(
        "SELECT count(*) AS n FROM ai_interactions WHERE home_id = %s "
        "AND created_at >= '2026-12-02T00:00Z' AND created_at < '2026-12-03T00:00Z'",
        HOME_ID,
    )[0]["n"]
    assert day_two["total"] == expected > 0

    seen: list[str] = []
    cursor: str | None = None
    while True:
        query = "?from=2026-12-02&to=2026-12-02&limit=2" + (f"&cursor={cursor}" if cursor else "")
        page = owner.get(f"{H}{query}").json()
        seen.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == day_two["total"]


def test_members_and_guests_cannot_read_governance_data(world: World) -> None:
    _seed_home_a(world)
    for role in ("member", "guest"):
        api = world.api(role)
        assert api.get(SUMMARY).status_code == 403
        assert api.get(H).status_code == 403
    assert world.api().get(SUMMARY).status_code in (401, 403)


def test_households_are_isolated(world: World) -> None:
    _seed_home_a(world)
    asyncio.run(
        world.app.state.ai_interactions.record(
            _record(
                900,
                BASE,
                PlanStatus.LLM_UNAVAILABLE,
                home_id=SECOND_HOME,
                provider=None,
                model=None,
                error_code="provider_disabled",
            )
        )
    )
    home_a = world.api("owner").get(SUMMARY).json()
    assert home_a["total"] == 30
    assert home_a["ai_disabled_count"] == 1
    assert home_a["provider_failure_count"] == 1

    home_b = world.api("other").get(f"/api/v1/homes/{SECOND_HOME}/ai-interactions/summary").json()
    assert home_b["total"] == 1
    assert home_b["ai_disabled_count"] == 1
    assert home_b["provider_attempts"] == 0
    assert home_b["provider_failure_rate"] is None

    # The owner of household B has no membership in household A.
    assert world.api("other").get(SUMMARY).status_code in (403, 404)


def test_summary_survives_an_application_restart(stack: Stack) -> None:
    add_second_home(stack.dsn)
    stack.create_user(email_of("owner"), PASSWORDS["owner"], "owner")
    first = World(stack).start()
    try:
        _seed_home_a(first)
        before = first.api("owner").get(SUMMARY).json()
    finally:
        first.stop()

    second = World(stack).start()
    try:
        after = second.api("owner").get(SUMMARY).json()
    finally:
        second.stop()
    assert after["total"] == before["total"] == 30
    assert after["outcome_counts"] == before["outcome_counts"]
    assert after["provider_failure_rate"] == before["provider_failure_rate"]
    assert after["stored_plan_outcomes"] == before["stored_plan_outcomes"]
