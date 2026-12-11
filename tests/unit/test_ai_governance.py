"""Governance dashboard metrics (G3): calculation rules, full-range aggregation, date filters,
owner-only access and household isolation. Synthetic records only; no provider is called.
"""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.governance import (
    InteractionOutcome,
    classify_interaction,
    percentile,
    summarize,
)
from smarthome.agent.interactions import AiInteraction, ValidationSummary
from smarthome.agent.llm import Completion, LlmError
from smarthome.agent.plan import PlanStatus
from smarthome.agent.planner import INVALID_OUTPUT_CODE, NO_PROVIDER_CODE
from smarthome.api.main import create_app
from smarthome.control.policy import POLICY_VERSION
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

# These tests exercise the model path: the V5.0.3 deterministic router is off, so every
# request reaches the scripted provider, and the per-minute request limit is lifted.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}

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
    error_code: str | None = None,
) -> AiInteraction:
    return AiInteraction(
        id=f"ai-{index:04d}",
        home_id=home_id,
        actor_user_id="user-member",
        created_at=created or datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        provider=provider,
        model=model,
        status=status,
        error_code=error_code,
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
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        **MODEL_PATH,
        allowed_origins=(ORIGIN,),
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


def _disabled(index: int, **kwargs: Any) -> AiInteraction:
    """What the planner writes when no provider is configured (the public demo)."""
    return _record(
        index,
        status=PlanStatus.LLM_UNAVAILABLE,
        provider=None,
        model=None,
        input_tokens=None,
        output_tokens=None,
        error_code=NO_PROVIDER_CODE,
        latency_ms=0,
        **kwargs,
    )


def _provider_failure(index: int, reason: str = "rate_limited", **kwargs: Any) -> AiInteraction:
    """What the planner writes when a configured provider raised LlmError."""
    return _record(
        index,
        status=PlanStatus.LLM_UNAVAILABLE,
        input_tokens=None,
        output_tokens=None,
        error_code=reason,
        **kwargs,
    )


def _invalid(index: int, **kwargs: Any) -> AiInteraction:
    return _record(
        index, status=PlanStatus.INVALID_OUTPUT, error_code=INVALID_OUTPUT_CODE, **kwargs
    )


def _summarize(items: list[AiInteraction]) -> Any:
    return summarize(
        items,
        from_date=None,
        to_date=None,
        policy_version=POLICY_VERSION,
        plan_outcomes={},
        retention_days=180,
    )


def _outcomes(summary: Any) -> dict[str, int]:
    return {row.outcome.value: row.count for row in summary.outcome_counts}


def test_classification_follows_the_records_the_planner_writes() -> None:
    assert classify_interaction(_disabled(1)) is InteractionOutcome.AI_DISABLED
    assert classify_interaction(_provider_failure(2)) is InteractionOutcome.PROVIDER_FAILURE
    assert classify_interaction(_invalid(3)) is InteractionOutcome.INVALID_OUTPUT
    assert classify_interaction(_record(4)) is InteractionOutcome.PLANNED
    needs = _record(5, status=PlanStatus.NEEDS_CONFIRMATION)
    assert classify_interaction(needs) is InteractionOutcome.PLANNED
    rejected = _record(6, status=PlanStatus.REJECTED)
    assert classify_interaction(rejected) is InteractionOutcome.POLICY_REJECTED
    for status in (PlanStatus.CLARIFY, PlanStatus.UNSUPPORTED):
        assert classify_interaction(_record(7, status=status)) is InteractionOutcome.NO_PLAN


@pytest.mark.parametrize(
    "record",
    [
        # llm_unavailable without an error code: disabled or failed cannot be told apart.
        _record(1, status=PlanStatus.LLM_UNAVAILABLE, provider=None, model=None),
        _record(2, status=PlanStatus.LLM_UNAVAILABLE),
        # A provider label alone does not prove a call: "disabled" code with a provider set.
        _record(3, status=PlanStatus.LLM_UNAVAILABLE, error_code=NO_PROVIDER_CODE),
        # A failure reason without a provider: no evidence of which provider was called.
        _record(4, status=PlanStatus.LLM_UNAVAILABLE, provider=None, error_code="unavailable"),
        _record(5, status=PlanStatus.INVALID_OUTPUT),  # no invalid_output code
        _record(6, status=PlanStatus.INVALID_OUTPUT, provider=None, error_code=INVALID_OUTPUT_CODE),
        _record(7, provider=None, model=None),  # a plan without a provider
        _record(8, error_code="rate_limited"),  # a plan carrying a failure code
    ],
)
def test_records_without_enough_evidence_are_unknown(record: AiInteraction) -> None:
    assert classify_interaction(record) is InteractionOutcome.UNKNOWN


def test_ai_disabled_only_has_no_provider_attempts_and_no_rate() -> None:
    summary = _summarize([_disabled(1), _disabled(2), _disabled(3)])
    assert summary.total == 3
    assert summary.ai_disabled_count == 3
    assert summary.provider_attempts == 0
    assert summary.provider_failure_count == 0
    assert summary.provider_failure_rate is None
    assert summary.invalid_output_rate is None
    assert summary.models == []  # no provider or model was used
    assert _outcomes(summary)["ai_disabled"] == 3


def test_provider_failures_from_a_deterministic_double_count_against_attempts_only() -> None:
    summary = _summarize([_provider_failure(1, "unreachable"), _provider_failure(2), _record(3)])
    assert summary.provider_attempts == 3
    assert summary.provider_failure_count == 2
    assert summary.provider_failure_rate == pytest.approx(2 / 3)
    assert summary.invalid_output_count == 0
    assert summary.invalid_output_rate == pytest.approx(0.0)


def test_invalid_output_is_separate_from_provider_failure() -> None:
    summary = _summarize([_invalid(1), _record(2)])
    assert summary.provider_attempts == 2
    assert summary.provider_failure_count == 0
    assert summary.provider_failure_rate == pytest.approx(0.0)
    assert summary.invalid_output_count == 1
    assert summary.invalid_output_rate == pytest.approx(0.5)


def test_successful_provider_calls_have_a_zero_rate_not_no_data() -> None:
    summary = _summarize([_record(1), _record(2, status=PlanStatus.NEEDS_CONFIRMATION)])
    assert summary.provider_attempts == 2
    assert summary.provider_failure_rate == pytest.approx(0.0)
    assert _outcomes(summary)["planned"] == 2


def test_mixed_outcomes_use_only_evidenced_attempts_as_denominator() -> None:
    items = [
        _record(1),  # planned
        _record(2, status=PlanStatus.CLARIFY),  # no plan, still a provider answer
        _record(3, status=PlanStatus.REJECTED),  # policy rejection, still a provider answer
        _invalid(4),
        _provider_failure(5),
        _disabled(6),
        _disabled(7),
        _record(8, status=PlanStatus.LLM_UNAVAILABLE, provider=None, model=None),  # unknown
    ]
    summary = _summarize(items)
    assert summary.total == 8
    assert sum(row.count for row in summary.outcome_counts) == summary.total
    assert _outcomes(summary) == {
        "planned": 1,
        "policy_rejected": 1,
        "no_plan": 1,
        "invalid_output": 1,
        "provider_failure": 1,
        "ai_disabled": 2,
        "unknown": 1,
        "deterministic": 0,
    }
    assert summary.provider_attempts == 5
    assert summary.provider_failure_rate == pytest.approx(1 / 5)
    assert summary.invalid_output_rate == pytest.approx(1 / 5)
    assert summary.ai_disabled_count == 2
    assert summary.unknown_outcome_count == 1
    gemini = next(row for row in summary.models if row.provider == "gemini")
    assert (gemini.requests, gemini.provider_attempts) == (5, 5)
    assert (gemini.provider_failures, gemini.invalid_outputs) == (1, 1)


def test_historical_records_without_evidence_stay_unknown_and_out_of_the_rate() -> None:
    # Older-looking records: a status without the fields that show what happened.
    legacy = [
        _record(1, status=PlanStatus.LLM_UNAVAILABLE, provider=None, model=None),
        _record(2, status=PlanStatus.INVALID_OUTPUT, policy_version="unknown"),
    ]
    summary = _summarize([*legacy, _record(3)])
    assert summary.unknown_outcome_count == 2
    assert summary.provider_attempts == 1
    assert summary.provider_failure_rate == pytest.approx(0.0)
    # The records themselves are kept and still counted in the totals.
    assert summary.total == 3
    assert {row.status: row.count for row in summary.status_counts}["llm_unavailable"] == 1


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
    assert summary.provider_attempts == 0
    assert summary.provider_failure_rate is None
    assert summary.invalid_output_rate is None
    assert all(row.count == 0 for row in summary.outcome_counts)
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
    # No error code: not enough evidence that a provider was called, so no attempt is counted.
    assert unknown.provider_attempts == 0
    assert unknown.provider_failures == 0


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
    assert summary["provider_attempts"] == 0
    assert summary["provider_failure_rate"] is None
    assert summary["invalid_output_rate"] is None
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
        _provider_failure(2, home_id=OTHER_HOME),
        _disabled(3, home_id=OTHER_HOME),
    )
    summary = _summary(client)
    assert summary["total"] == 1
    assert summary["provider_attempts"] == 1
    assert summary["provider_failure_count"] == 0
    assert summary["ai_disabled_count"] == 0


class _ScriptedProvider:
    """Deterministic provider double: each call returns the next scripted reply or raises."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, *replies: str | LlmError) -> None:
        self.replies = list(replies)

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        reply = self.replies.pop(0)
        if isinstance(reply, LlmError):
            raise reply
        return Completion(reply, input_tokens=10, output_tokens=5)


_PLAN_ON_REPLY = json.dumps(
    {
        "status": "plan",
        "summary": "Bật đèn",
        "steps": [
            {"device_id": "dev-living-light", "capability": "on_off", "value": True, "why": "x"}
        ],
    }
)
_PLAN_REPLY = json.dumps(
    {
        "status": "plan",
        "summary": "Tắt đèn",
        "steps": [
            {"device_id": "dev-living-light", "capability": "on_off", "value": False, "why": "x"}
        ],
    }
)


def test_planner_records_flow_into_the_right_outcomes(client: TestClient) -> None:
    plans = f"/api/v1/homes/{HOME_ID}/plans"

    def ask() -> str:
        resp = client.post(plans, json={"message": "Bật đèn phòng khách."}, headers=MEMBER)
        assert resp.status_code == 200, resp.text
        status: str = resp.json()["status"]
        return status

    client.app.state.planner_provider = None
    assert ask() == "llm_unavailable"  # AI disabled: nothing called
    disabled_only = _summary(client)
    assert disabled_only["ai_disabled_count"] == 1
    assert disabled_only["provider_attempts"] == 0
    assert disabled_only["provider_failure_rate"] is None

    client.app.state.planner_provider = _ScriptedProvider(
        LlmError("provider rate limit reached", "rate_limited"), "not json", _PLAN_ON_REPLY
    )
    assert [ask(), ask(), ask()] == ["llm_unavailable", "invalid_output", "ready"]
    summary = _summary(client)
    outcomes = {row["outcome"]: row["count"] for row in summary["outcome_counts"]}
    assert outcomes["ai_disabled"] == 1
    assert outcomes["provider_failure"] == 1
    assert outcomes["invalid_output"] == 1
    assert outcomes["planned"] == 1
    assert outcomes["unknown"] == 0
    assert summary["provider_attempts"] == 3
    assert summary["provider_failure_rate"] == pytest.approx(1 / 3)
    assert summary["invalid_output_rate"] == pytest.approx(1 / 3)
    assert [row["provider"] for row in summary["models"]] == ["gemini"]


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


# ---- V5.0.2: provider latency, token coverage and the authoritative outcome --------------------


def _slow(item: AiInteraction, latency_ms: int) -> AiInteraction:
    return item.model_copy(update={"latency_ms": latency_ms})


def test_provider_latency_excludes_disabled_and_unknown_records() -> None:
    items = [
        _slow(_disabled(1), 1),
        _slow(_disabled(2), 2),
        _record(3, latency_ms=900),
        _slow(_provider_failure(4), 8000),
        _record(5, provider=None, latency_ms=3),  # no evidence: unknown
    ]
    summary = _summarize(items)
    # Application latency still covers every record.
    assert (summary.p50_latency_ms, summary.p95_latency_ms) == (3, 8000)
    assert (summary.provider_p50_latency_ms, summary.provider_p95_latency_ms) == (900, 8000)
    [model] = [row for row in summary.models if row.provider == "gemini"]
    assert (model.p50_latency_ms, model.p95_latency_ms) == (900, 8000)


def test_provider_latency_is_null_when_ai_was_only_disabled() -> None:
    summary = _summarize([_slow(_disabled(1), 1), _slow(_disabled(2), 2)])
    assert summary.p50_latency_ms == 1
    assert summary.provider_p50_latency_ms is None and summary.provider_p95_latency_ms is None


def test_token_coverage_counts_only_answered_provider_attempts() -> None:
    items = [
        _disabled(1),
        _provider_failure(2),
        _record(3, input_tokens=100, output_tokens=20),
        _record(4, input_tokens=100, output_tokens=None),  # partial report
    ]
    tokens = _summarize(items).tokens
    assert (tokens.records, tokens.reported_records) == (2, 1)
    assert tokens.coverage == pytest.approx(0.5)
    assert tokens.input_tokens == 200 and tokens.output_tokens == 20


def test_token_coverage_is_null_without_answered_attempts() -> None:
    tokens = _summarize([_disabled(1), _provider_failure(2)]).tokens
    assert tokens.records == 0 and tokens.coverage is None


def test_api_returns_the_backend_outcome_for_each_record(client: TestClient) -> None:
    _seed(client, _disabled(1), _provider_failure(2), _record(3, provider=None))
    items = client.get(REGISTRY, headers=OWNER).json()["items"]
    assert {item["id"]: item["outcome"] for item in items} == {
        _disabled(1).id: "ai_disabled",
        _provider_failure(2).id: "provider_failure",
        _record(3).id: "unknown",
    }
    detail = client.get(f"{REGISTRY}/{_record(3).id}", headers=OWNER).json()
    assert detail["outcome"] == "unknown"
