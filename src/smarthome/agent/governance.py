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

from smarthome.agent.interactions import AiInteraction
from smarthome.agent.plan import PlanStatus

# A request that failed inside the system, as opposed to a valid outcome such as "clarify" or
# "rejected". Only these count towards the error rate.
ERROR_STATUSES = frozenset({PlanStatus.LLM_UNAVAILABLE, PlanStatus.INVALID_OUTPUT})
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
    errors: int
    p50_latency_ms: int | None
    p95_latency_ms: int | None


class TokenUsage(BaseModel):
    """Only the counts a provider reported. ``coverage`` shows how much of the data they cover."""

    model_config = ConfigDict(frozen=True)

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
    error_count: int
    error_rate: float | None
    p50_latency_ms: int | None
    p95_latency_ms: int | None
    models: list[ModelUsage]
    tokens: TokenUsage
    daily: list[DailyCount]
    policy_versions: list[PolicyVersionCount]
    retention_days: int
    # The purge runs only when an operator runs the persistence purge command. Nothing schedules it.
    retention_enforcement: Literal["manual"] = "manual"


def percentile(sorted_values: list[int], pct: int) -> int | None:
    """Nearest-rank percentile. ``None`` when there are no values, so no number is shown."""
    if not sorted_values:
        return None
    rank = math.ceil(pct / 100 * len(sorted_values))
    return sorted_values[max(rank, 1) - 1]


def _model_usage(items: list[AiInteraction]) -> list[ModelUsage]:
    groups: dict[tuple[str, str], list[AiInteraction]] = {}
    for item in items:
        key = (item.provider or UNKNOWN_LABEL, item.model or UNKNOWN_LABEL)
        groups.setdefault(key, []).append(item)
    usage = []
    for (provider, model), group in groups.items():
        latencies = sorted(item.latency_ms for item in group)
        usage.append(
            ModelUsage(
                provider=provider,
                model=model,
                requests=len(group),
                errors=sum(1 for item in group if item.status in ERROR_STATUSES),
                p50_latency_ms=percentile(latencies, 50),
                p95_latency_ms=percentile(latencies, 95),
            )
        )
    return sorted(usage, key=lambda row: (-row.requests, row.provider, row.model))


def _token_usage(items: list[AiInteraction]) -> TokenUsage:
    reported = [
        item for item in items if item.input_tokens is not None and item.output_tokens is not None
    ]
    input_total = [item.input_tokens for item in items if item.input_tokens is not None]
    output_total = [item.output_tokens for item in items if item.output_tokens is not None]
    return TokenUsage(
        records=len(items),
        reported_records=len(reported),
        coverage=len(reported) / len(items) if items else None,
        input_tokens=sum(input_total) if input_total else None,
        output_tokens=sum(output_total) if output_total else None,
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
    error_count = sum(1 for item in items if item.status in ERROR_STATUSES)
    latencies = sorted(item.latency_ms for item in items)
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
        error_count=error_count,
        error_rate=error_count / total if total else None,
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        models=_model_usage(items),
        tokens=_token_usage(items),
        daily=[DailyCount(day=day, count=count) for day, count in sorted(daily.items())],
        policy_versions=[
            PolicyVersionCount(policy_version=version, count=count)
            for version, count in sorted(versions.items())
        ],
        retention_days=retention_days,
    )
