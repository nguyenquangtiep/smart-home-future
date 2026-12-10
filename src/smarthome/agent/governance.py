"""Operational governance metrics (G3), computed from the AI interaction registry.

The functions here are pure: they take the complete set of records in the selected date range and
return counts, rates and percentiles. The API layer fetches the records; it never pages through them
to compute a metric. Every value that the system did not observe is ``None`` (or an explicit
"unknown" label), never an estimate.

These are operational metrics of what the planner did. They are not an accuracy measurement of a
language model: offline evaluation results live in the evaluation report, not here.
"""

import math
from collections import Counter
from datetime import UTC, date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from smarthome.agent.interactions import (
    ANSWERED_OUTCOMES,
    PROVIDER_ATTEMPT_OUTCOMES,
    AiInteraction,
    InteractionOutcome,
    classify_interaction,
)
from smarthome.agent.plan import PlanStatus

UNKNOWN_LABEL = "unknown"


class StatusCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    count: int


class ModelUsage(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str
    model: str
    requests: int
    # Records of this group that prove a provider call, and how those calls ended.
    provider_attempts: int
    provider_failures: int
    invalid_outputs: int
    # Over this group's provider attempts only.
    p50_latency_ms: int | None
    p95_latency_ms: int | None


class TokenUsage(BaseModel):
    """Only the counts a provider reported. ``coverage`` shows how much of the data they cover."""

    model_config = ConfigDict(frozen=True)

    # Answered provider attempts (the coverage denominator) and those with both counts reported.
    records: int
    reported_records: int
    coverage: float | None
    input_tokens: int | None
    output_tokens: int | None


class DailyCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    count: int


class PolicyVersionCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    policy_version: str
    count: int


class OutcomeCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    outcome: InteractionOutcome
    count: int


class RouteCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    # "deterministic", "llm", or "unknown" for records written before V5.0.3.
    route: str
    count: int


class GuardrailCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    count: int


class RoutingSummary(BaseModel):
    """V5.0.3: how requests were handled. Deterministic requests never count as provider
    attempts or provider failures; their latency is the whole request, with no provider call."""

    model_config = ConfigDict(frozen=True)

    routes: list[RouteCount]
    deterministic_count: int
    llm_count: int
    # Runnable plans (ready or needs_confirmation) versus advisory recommendations for later.
    executable_plan_count: int
    advisory_count: int
    answered_count: int
    clarify_count: int
    cancelled_count: int
    guardrails: list[GuardrailCount]
    deterministic_p50_latency_ms: int | None
    deterministic_p95_latency_ms: int | None


class GovernanceSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    from_date: date | None
    to_date: date | None
    policy_version: str
    total: int
    status_counts: list[StatusCount]
    ready_count: int
    stored_plan_count: int
    stored_plan_outcomes: list[StatusCount]
    # Every record in exactly one outcome; the counts add up to ``total``.
    outcome_counts: list[OutcomeCount]
    # Denominator of both provider rates: records that prove a provider was called.
    provider_attempts: int
    provider_failure_count: int
    # provider_failure_count / provider_attempts; None when there was no provider attempt.
    provider_failure_rate: float | None
    invalid_output_count: int
    # invalid_output_count / provider_attempts; None when there was no provider attempt.
    invalid_output_rate: float | None
    ai_disabled_count: int
    unknown_outcome_count: int
    # Application latency: every record, including disabled AI and unknown records.
    p50_latency_ms: int | None
    p95_latency_ms: int | None
    # Provider-attempt latency: only records that prove a provider was called. Disabled AI and
    # unknown records are excluded. It is the whole planning request of those records, not the
    # network call alone (the registry has no separate provider timer).
    provider_p50_latency_ms: int | None
    provider_p95_latency_ms: int | None
    models: list[ModelUsage]
    tokens: TokenUsage
    daily: list[DailyCount]
    policy_versions: list[PolicyVersionCount]
    retention_days: int
    routing: RoutingSummary
    # The purge runs only when an operator runs the persistence purge command. Nothing schedules it.
    retention_enforcement: Literal["manual"] = "manual"


def percentile(sorted_values: list[int], pct: int) -> int | None:
    """Nearest-rank percentile. ``None`` when there are no values, so no number is shown."""
    if not sorted_values:
        return None
    rank = math.ceil(pct / 100 * len(sorted_values))
    return sorted_values[max(rank, 1) - 1]


def _model_usage(
    items: list[AiInteraction], outcomes: dict[str, InteractionOutcome]
) -> list[ModelUsage]:
    groups: dict[tuple[str, str], list[AiInteraction]] = {}
    for item in items:
        # A disabled request used no provider or model, so it has no row in this table.
        if outcomes[item.id] is InteractionOutcome.AI_DISABLED:
            continue
        key = (item.provider or UNKNOWN_LABEL, item.model or UNKNOWN_LABEL)
        groups.setdefault(key, []).append(item)
    usage = []
    for (provider, model), group in groups.items():
        # Provider latency: only records that prove a call; unknown records are left out.
        latencies = sorted(
            item.latency_ms for item in group if outcomes[item.id] in PROVIDER_ATTEMPT_OUTCOMES
        )
        kinds = Counter(outcomes[item.id] for item in group)
        usage.append(
            ModelUsage(
                provider=provider,
                model=model,
                requests=len(group),
                provider_attempts=sum(kinds[o] for o in PROVIDER_ATTEMPT_OUTCOMES),
                provider_failures=kinds[InteractionOutcome.PROVIDER_FAILURE],
                invalid_outputs=kinds[InteractionOutcome.INVALID_OUTPUT],
                p50_latency_ms=percentile(latencies, 50),
                p95_latency_ms=percentile(latencies, 95),
            )
        )
    return sorted(usage, key=lambda row: (-row.requests, row.provider, row.model))


def _token_usage(items: list[AiInteraction], outcomes: dict[str, InteractionOutcome]) -> TokenUsage:
    """Token counts the provider reported. Coverage is measured over answered provider attempts
    only: a disabled request, a failed call or an unknown record cannot carry a provider report."""
    answered = [item for item in items if outcomes[item.id] in ANSWERED_OUTCOMES]
    reported = [
        item
        for item in answered
        if item.input_tokens is not None and item.output_tokens is not None
    ]
    input_total = [item.input_tokens for item in answered if item.input_tokens is not None]
    output_total = [item.output_tokens for item in answered if item.output_tokens is not None]
    return TokenUsage(
        records=len(answered),
        reported_records=len(reported),
        coverage=len(reported) / len(answered) if answered else None,
        input_tokens=sum(input_total) if input_total else None,
        output_tokens=sum(output_total) if output_total else None,
    )


def _routing(items: list[AiInteraction], by_status: Counter[PlanStatus]) -> RoutingSummary:
    routes = Counter(item.route or UNKNOWN_LABEL for item in items)
    guardrails = Counter(code for item in items for code in item.guardrail_codes)
    deterministic = sorted(item.latency_ms for item in items if item.route == "deterministic")
    return RoutingSummary(
        routes=[
            RouteCount(route=name, count=routes.get(name, 0))
            for name in ("deterministic", "llm", UNKNOWN_LABEL)
        ],
        deterministic_count=routes.get("deterministic", 0),
        llm_count=routes.get("llm", 0),
        executable_plan_count=by_status.get(PlanStatus.READY, 0)
        + by_status.get(PlanStatus.NEEDS_CONFIRMATION, 0),
        advisory_count=by_status.get(PlanStatus.ADVISORY, 0),
        answered_count=by_status.get(PlanStatus.ANSWERED, 0),
        clarify_count=by_status.get(PlanStatus.CLARIFY, 0),
        cancelled_count=by_status.get(PlanStatus.CANCELLED, 0),
        guardrails=[
            GuardrailCount(code=code, count=count) for code, count in sorted(guardrails.items())
        ],
        deterministic_p50_latency_ms=percentile(deterministic, 50),
        deterministic_p95_latency_ms=percentile(deterministic, 95),
    )


def summarize(
    items: list[AiInteraction],
    *,
    from_date: date | None,
    to_date: date | None,
    policy_version: str,
    plan_outcomes: dict[str, int],
    retention_days: int,
) -> GovernanceSummary:
    """Summarise every record passed in. The caller passes the complete selected range."""
    total = len(items)
    by_status = Counter(item.status for item in items)
    status_counts = [StatusCount(status=s.value, count=by_status.get(s, 0)) for s in PlanStatus]
    outcomes = {item.id: classify_interaction(item) for item in items}
    by_outcome = Counter(outcomes.values())
    attempts = sum(by_outcome[o] for o in PROVIDER_ATTEMPT_OUTCOMES)
    failures = by_outcome[InteractionOutcome.PROVIDER_FAILURE]
    invalid = by_outcome[InteractionOutcome.INVALID_OUTPUT]
    latencies = sorted(item.latency_ms for item in items)
    provider_latencies = sorted(
        item.latency_ms for item in items if outcomes[item.id] in PROVIDER_ATTEMPT_OUTCOMES
    )
    daily = Counter(item.created_at.astimezone(UTC).date() for item in items)
    versions = Counter(item.policy_version for item in items)
    return GovernanceSummary(
        from_date=from_date,
        to_date=to_date,
        policy_version=policy_version,
        total=total,
        status_counts=status_counts,
        ready_count=by_status.get(PlanStatus.READY, 0),
        stored_plan_count=sum(1 for item in items if item.plan_id is not None),
        stored_plan_outcomes=[
            StatusCount(status=status, count=count)
            for status, count in sorted(plan_outcomes.items())
        ],
        outcome_counts=[
            OutcomeCount(outcome=o, count=by_outcome.get(o, 0)) for o in InteractionOutcome
        ],
        provider_attempts=attempts,
        provider_failure_count=failures,
        provider_failure_rate=failures / attempts if attempts else None,
        invalid_output_count=invalid,
        invalid_output_rate=invalid / attempts if attempts else None,
        ai_disabled_count=by_outcome[InteractionOutcome.AI_DISABLED],
        unknown_outcome_count=by_outcome[InteractionOutcome.UNKNOWN],
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        provider_p50_latency_ms=percentile(provider_latencies, 50),
        provider_p95_latency_ms=percentile(provider_latencies, 95),
        models=_model_usage(items, outcomes),
        tokens=_token_usage(items, outcomes),
        daily=[DailyCount(day=day, count=count) for day, count in sorted(daily.items())],
        policy_versions=[
            PolicyVersionCount(policy_version=version, count=count)
            for version, count in sorted(versions.items())
        ],
        retention_days=retention_days,
        routing=_routing(items, by_status),
    )
