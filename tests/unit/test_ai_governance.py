"""Governance dashboard metrics (G3): calculation rules, full-range aggregation, date filters,
owner-only access and household isolation. Synthetic records only; no provider is called.
"""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.governance import percentile, summarize
from smarthome.agent.interactions import AiInteraction, ValidationSummary
from smarthome.agent.plan import PlanStatus
from smarthome.api.main import create_app
from smarthome.control.policy import POLICY_VERSION
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
REGISTRY = f"/api/v1/homes/{HOME_ID}/ai-interactions"
SUMMARY = f"{REGISTRY}/summary"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
OTHER_HOME = "home-not-this-one"


def _record(
    index: int,
    *,
    created: datetime | None = None,
    status: PlanStatus = PlanStatus.READY,
    provider: str | None = "gemini",
    model: str | None = "gemini-3.5-flash-lite",
    latency_ms: int = 100,
    input_tokens: int | None = 120,
    output_tokens: int | None = 40,
    policy_version: str = POLICY_VERSION,
    plan_id: str | None = None,
    home_id: str = HOME_ID,
) -> AiInteraction:
    return AiInteraction(
        id=f"ai-{index:04d}",
        home_id=home_id,
        actor_user_id="user-member",
        created_at=created or datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        provider=provider,
        model=model,
        status=status,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        validation=ValidationSummary(proposed_steps=1, allowed=1),
        policy_version=policy_version,
        plan_id=plan_id,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None, environment="test", dev_identity_enabled=True, allowed_origins=(ORIGIN,)
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        c.app.state.planner_provider = None
        yield c


def _seed(client: TestClient, *items: AiInteraction) -> None:
    store = client.app.state.ai_interactions
    for item in items:
        asyncio.run(store.record(item))


def _summary(
    client: TestClient, query: str = "", headers: dict[str, str] = OWNER
) -> dict[str, Any]:
    resp = client.get(f"{SUMMARY}{query}", headers=headers)
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


# ---- calculation rules (pure functions) -----------------------------------------------------


def test_percentile_uses_nearest_rank_and_is_none_without_values() -> None:
    values = list(range(1, 21))  # 1..20
    assert percentile(values, 50) == 10
    assert percentile(values, 95) == 19
    assert percentile([7], 95) == 7
    assert percentile([], 50) is None


def test_error_rate_counts_only_system_failures_not_valid_outcomes() -> None:
    items = [
        _record(1, status=PlanStatus.READY),
        _record(2, status=PlanStatus.CLARIFY),  # a valid outcome, not an error
        _record(3, status=PlanStatus.REJECTED),  # a valid outcome, not an error
        _record(4, status=PlanStatus.LLM_UNAVAILABLE, provider=None, model=None),
        _record(5, status=PlanStatus.INVALID_OUTPUT),
    ]
    summary = summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    )
    assert summary.total == 5
    assert summary.error_count == 2
    assert summary.error_rate == pytest.approx(0.4)


def test_empty_range_reports_no_values_instead_of_zeros() -> None:
    summary = summarize(
        [],
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    )
    assert summary.total == 0
    assert summary.error_rate is None
    assert summary.p50_latency_ms is None
    assert summary.p95_latency_ms is None
    assert summary.tokens.coverage is None
    assert summary.tokens.input_tokens is None
    assert summary.models == []


def test_token_totals_sum_only_reported_values_and_show_coverage() -> None:
    items = [
        _record(1, input_tokens=100, output_tokens=20),
        _record(2, input_tokens=None, output_tokens=None),  # provider did not report
        _record(3, input_tokens=50, output_tokens=None),  # half reported: not complete
    ]
    tokens = summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    ).tokens
    assert tokens.records == 3
    assert tokens.reported_records == 1
    assert tokens.coverage == pytest.approx(1 / 3)
    assert tokens.input_tokens == 150  # 100 + 50: every reported input value
    assert tokens.output_tokens == 20


def test_unknown_provider_and_latency_percentiles_are_grouped_per_model() -> None:
    items = [
        _record(i, latency_ms=latency) for i, latency in enumerate([100, 200, 300, 400], start=1)
    ] + [_record(9, provider=None, model=None, status=PlanStatus.LLM_UNAVAILABLE)]
    models = summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    ).models
    gemini = next(row for row in models if row.provider == "gemini")
    unknown = next(row for row in models if row.provider == "unknown")
    assert gemini.requests == 4
    assert gemini.p50_latency_ms == 200
    assert gemini.p95_latency_ms == 400
    assert unknown.model == "unknown"
    assert unknown.errors == 1


def test_ready_and_stored_plan_outcomes_are_reported_separately() -> None:
    items = [
        _record(1, status=PlanStatus.READY, plan_id="plan-a"),
        _record(2, status=PlanStatus.READY),
        _record(3, status=PlanStatus.NEEDS_CONFIRMATION, plan_id="plan-b"),
    ]
    summary = summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={"succeeded": 1, "pending_approval": 1},
        retention_days=180,
    )
    assert summary.ready_count == 2
    assert summary.stored_plan_count == 2
    outcomes = {row.status: row.count for row in summary.stored_plan_outcomes}
    assert outcomes == {"pending_approval": 1, "succeeded": 1}
    assert summary.retention_enforcement == "manual"


def test_daily_counts_use_utc_days_and_unknown_policy_versions_stay_visible() -> None:
    items = [
        _record(1, created=datetime(2026, 12, 1, 23, 30, tzinfo=UTC)),
        _record(2, created=datetime(2026, 12, 1, 0, 5, tzinfo=UTC)),
        _record(3, created=datetime(2026, 12, 2, 9, 0, tzinfo=UTC), policy_version="unknown"),
    ]
    summary = summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    )
    assert [(day.day.isoformat(), day.count) for day in summary.daily] == [
        ("2026-12-01", 2),
        ("2026-12-02", 1),
    ]
    assert {row.policy_version: row.count for row in summary.policy_versions} == {
        POLICY_VERSION: 2,
        "unknown": 1,
    }


# ---- API: full-range aggregation, pagination, filters, access -----------------------------


def test_summary_counts_every_record_not_only_the_first_page(client: TestClient) -> None:
    _seed(client, *(_record(i) for i in range(1, 26)))
    page = client.get(f"{REGISTRY}?limit=5", headers=OWNER).json()
    assert len(page["items"]) == 5
    summary = _summary(client)
    assert summary["total"] == 25
    assert summary["ready_count"] == 25


def test_summary_respects_inclusive_calendar_days_in_utc(client: TestClient) -> None:
    _seed(
        client,
        _record(1, created=datetime(2026, 11, 30, 23, 59, 59, tzinfo=UTC)),  # before range
        _record(2, created=datetime(2026, 12, 1, 0, 0, 0, tzinfo=UTC)),  # first instant of from
        _record(3, created=datetime(2026, 12, 2, 23, 59, 59, tzinfo=UTC)),  # last instant of to
        _record(4, created=datetime(2026, 12, 3, 0, 0, 0, tzinfo=UTC)),  # after range
    )
    summary = _summary(client, "?from=2026-12-01&to=2026-12-02")
    assert summary["total"] == 2
    assert summary["from_date"] == "2026-12-01"
    assert summary["to_date"] == "2026-12-02"


def test_list_endpoint_applies_the_same_date_filter_and_keeps_paging(client: TestClient) -> None:
    _seed(
        client,
        *(_record(i, created=datetime(2026, 12, 1, i % 23, tzinfo=UTC)) for i in range(1, 8)),
        _record(90, created=datetime(2026, 12, 5, 10, tzinfo=UTC)),
    )
    first = client.get(f"{REGISTRY}?from=2026-12-01&to=2026-12-01&limit=3", headers=OWNER).json()
    assert len(first["items"]) == 3
    assert first["next_cursor"] is not None
    second = client.get(
        f"{REGISTRY}?from=2026-12-01&to=2026-12-01&limit=3&cursor={first['next_cursor']}",
        headers=OWNER,
    ).json()
    seen = {item["id"] for item in first["items"] + second["items"]}
    assert len(seen) == 6
    assert "ai-0090" not in seen


def test_invalid_range_is_rejected_with_a_safe_code(client: TestClient) -> None:
    resp = client.get(f"{SUMMARY}?from=2026-12-05&to=2026-12-01", headers=OWNER)
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "INVALID_RANGE"


def test_empty_household_range_returns_null_metrics(client: TestClient) -> None:
    summary = _summary(client, "?from=2026-01-01&to=2026-01-31")
    assert summary["total"] == 0
    assert summary["error_rate"] is None
    assert summary["p95_latency_ms"] is None
    assert summary["tokens"]["coverage"] is None


def test_summary_is_owner_only_for_members_and_guests(client: TestClient) -> None:
    guest = {"x-dev-user": "user-guest", "Origin": ORIGIN}
    assert client.get(SUMMARY, headers=MEMBER).status_code == 403
    assert client.get(SUMMARY, headers=guest).status_code == 403
    assert client.get(SUMMARY).status_code in (401, 403)


def test_summary_excludes_records_of_other_households(client: TestClient) -> None:
    _seed(
        client,
        _record(1),
        _record(2, home_id=OTHER_HOME, status=PlanStatus.LLM_UNAVAILABLE, provider=None),
    )
    summary = _summary(client)
    assert summary["total"] == 1
    assert summary["error_count"] == 0


def test_summary_states_policy_version_and_manual_retention(client: TestClient) -> None:
    _seed(client, _record(1, policy_version="unknown"))
    summary = _summary(client)
    assert summary["policy_version"] == POLICY_VERSION
    assert summary["retention_enforcement"] == "manual"
    assert summary["retention_days"] == 180
    assert {row["policy_version"] for row in summary["policy_versions"]} == {"unknown"}


def test_summary_never_contains_raw_text_or_identifiers(client: TestClient) -> None:
    _seed(client, _record(1, plan_id="plan-x"))
    body = _summary(client)
    serialized = str(body)
    for forbidden in ("actor_user_id", "device", "prompt", "reply", "message", "api_key"):
        assert forbidden not in serialized
