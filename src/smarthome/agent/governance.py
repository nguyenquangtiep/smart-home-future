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
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from smarthome.agent.interactions import AiInteraction
from smarthome.agent.plan import PlanStatus
from smarthome.agent.planner import INVALID_OUTPUT_CODE, NO_PROVIDER_CODE

UNKNOWN_LABEL = "unknown"


class InteractionOutcome(StrEnum):
    """What a record shows happened, judged only from the fields the planner wrote.

    ``llm_unavailable`` alone does not say whether a provider was called: the planner uses it both
    when no provider is configured and when the call failed. The outcome is decided from the status
    together with ``error_code`` and ``provider``. A record whose fields do not match exactly one of
    the patterns the planner writes is ``unknown``; it is never guessed into another class.
    """

    PLANNED = "planned"  # ready or needs_confirmation: the provider answered with a usable plan
    POLICY_REJECTED = "policy_rejected"  # the provider answered; the policy denied a step
    NO_PLAN = "no_plan"  # the provider answered validly but proposed nothing (clarify, unsupported)
    INVALID_OUTPUT = "invalid_output"  # the provider answered, but not in the plan schema
    PROVIDER_FAILURE = "provider_failure"  # the provider was called and returned no answer
    AI_DISABLED = "ai_disabled"  # no provider configured, so none was called
    UNKNOWN = "unknown"  # not enough evidence to classify (for example older or partial records)


# Outcomes that prove a provider was called. Only these form the provider-rate denominator.
PROVIDER_ATTEMPT_OUTCOMES = frozenset(
    {
        InteractionOutcome.PLANNED,
        InteractionOutcome.POLICY_REJECTED,
        InteractionOutcome.NO_PLAN,
        InteractionOutcome.INVALID_OUTPUT,
        InteractionOutcome.PROVIDER_FAILURE,
    }
)
# Codes the planner writes for outcomes that are not a provider failure reason.
_NON_PROVIDER_CODES = frozenset({NO_PROVIDER_CODE, INVALID_OUTPUT_CODE})
_ANSWERED = {
    PlanStatus.READY: InteractionOutcome.PLANNED,
    PlanStatus.NEEDS_CONFIRMATION: InteractionOutcome.PLANNED,
    PlanStatus.REJECTED: InteractionOutcome.POLICY_REJECTED,
    PlanStatus.CLARIFY: InteractionOutcome.NO_PLAN,
    PlanStatus.UNSUPPORTED: InteractionOutcome.NO_PLAN,
}


def classify_interaction(item: AiInteraction) -> InteractionOutcome:
    """Classify one record from evidence. A provider label alone never proves a call was made."""
    status, code, provider = item.status, item.error_code, item.provider
    if status is PlanStatus.LLM_UNAVAILABLE:
        if code == NO_PROVIDER_CODE and provider is None and item.model is None:
            return InteractionOutcome.AI_DISABLED
        # The planner writes a provider failure reason only after it called a configured provider.
        if provider is not None and code is not None and code not in _NON_PROVIDER_CODES:
            return InteractionOutcome.PROVIDER_FAILURE
        return InteractionOutcome.UNKNOWN
    if status is PlanStatus.INVALID_OUTPUT:
        if provider is not None and code == INVALID_OUTPUT_CODE:
            return InteractionOutcome.INVALID_OUTPUT
        return InteractionOutcome.UNKNOWN
    # A parsed answer from a configured provider: the planner writes no error code for these.
    if provider is not None and code is None:
        return _ANSWERED[status]
    return InteractionOutcome.UNKNOWN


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


class OutcomeCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    outcome: InteractionOutcome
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
        latencies = sorted(item.latency_ms for item in group)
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
    outcomes = {item.id: classify_interaction(item) for item in items}
    by_outcome = Counter(outcomes.values())
    attempts = sum(by_outcome[o] for o in PROVIDER_ATTEMPT_OUTCOMES)
    failures = by_outcome[InteractionOutcome.PROVIDER_FAILURE]
    invalid = by_outcome[InteractionOutcome.INVALID_OUTPUT]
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
        models=_model_usage(items, outcomes),
        tokens=_token_usage(items),
        daily=[DailyCount(day=day, count=count) for day, count in sorted(daily.items())],
        policy_versions=[
            PolicyVersionCount(policy_version=version, count=count)
            for version, count in sorted(versions.items())
        ],
        retention_days=retention_days,
    )
