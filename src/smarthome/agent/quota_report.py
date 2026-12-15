"""What the AI Assistant and the Governance Dashboard show about the AI quota (V5.0.2).

Two views, both built only from the quota ledger (no request text, no raw identifiers):

* ``assistant_view``: the caller's own allowance. A demo visitor sees their visitor allowance; a
  private account sees the private pool. ``remaining`` is the smallest of every budget that would
  apply to the caller's next request, so it can be lower than ``limit - used``.
* ``summary_view``: the owner's dashboard section. A private owner sees the whole system; a demo
  owner sees only the demo pool, never private usage or the system totals that include it.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from smarthome.agent.quota import (
    MINUTE,
    STALE_IN_FLIGHT,
    Attempt,
    AttemptState,
    DenialCount,
    QuotaLimits,
    QuotaPool,
    QuotaSubject,
    QuotaWindow,
)


class Allowance(BaseModel):
    model_config = ConfigDict(frozen=True)

    limit: int
    used: int
    remaining: int


class PersonalUsage(BaseModel):
    """The caller's own provider attempts in the current provider day (a failed call counts; a
    refused request does not). ``limit`` and ``remaining`` are the caller's own daily cap, and are
    None when the caller has no personal cap (a private account shares one pool). No other person's
    attempts are counted here."""

    used: int
    limit: int | None
    remaining: int | None


class AvailableNow(BaseModel):
    """What the limits leave open at this instant, after shared buffers. This is not a promise that
    the next request will run: a concurrency refusal, a shared limit used by someone else, or the
    provider can still refuse it.

    ``today`` is the daily headroom until the provider day resets, ignoring the rolling minute.
    ``rolling_minute`` is the headroom in the last 60 seconds only. It recovers as older attempts
    leave that window, so it is temporary pressure, not a daily shortage. ``in_flight`` is True
    while the caller's own attempt is running."""

    today: int
    rolling_minute: int
    in_flight: bool


class AssistantQuota(BaseModel):
    """The caller's own view (API v1 contract).

    Primary fields: ``personal`` (own usage and own cap), ``available_now`` (effective headroom,
    daily and rolling-minute kept apart), ``rolling_minute_limit``, ``resets_at`` and ``timezone``
    (the provider-day reset instant and the configured zone it follows).

    Legacy fields, kept for compatibility and not used by the updated UI: ``today``, ``minute``,
    ``personal_remaining``, ``shared_limited`` and ``in_flight``. ``shared_limited`` is True when a
    shared daily buffer, not the caller's own daily allowance, is what limits the daily headroom.
    """

    enabled: bool
    pool: QuotaPool
    day: date
    resets_at: datetime
    timezone: str
    personal: PersonalUsage
    available_now: AvailableNow
    rolling_minute_limit: int
    # Legacy (kept for existing clients).
    today: Allowance
    minute: Allowance
    personal_remaining: int | None
    shared_limited: bool
    in_flight: bool


class PoolQuota(BaseModel):
    pool: QuotaPool
    daily: Allowance
    # Ledger states today: in flight, called (answered or failed), reserved but never called.
    in_flight: int
    completed: int
    released: int
    denied: int
    # Token counts. The estimate is what was reserved before each call; the reported counts are
    # what the provider returned, only for calls that reported both.
    estimated_tokens: int
    reported_attempts: int
    reported_input_tokens: int
    reported_output_tokens: int
    token_reporting_coverage: float | None


class SystemQuota(BaseModel):
    daily: Allowance
    minute: Allowance
    tokens_minute: Allowance


class DeniedCount(BaseModel):
    pool: QuotaPool
    scope: str
    count: int


class ConfiguredLimits(BaseModel):
    provider_daily: int
    provider_per_minute: int
    provider_tokens_per_minute: int
    reserved_daily: int
    global_daily: int
    global_per_minute: int
    private_daily: int
    demo_daily: int
    visitor_daily: int
    visitor_per_minute: int
    concurrency: int
    tokens_per_minute: int
    max_prompt_chars: int


class QuotaSummary(BaseModel):
    enabled: bool
    visibility: Literal["system", "demo"]
    day: date
    resets_at: datetime
    timezone: str
    system: SystemQuota | None
    pools: list[PoolQuota]
    denied: list[DeniedCount]
    provider_attempts: int
    limits: ConfiguredLimits


def _allowance(limit: int, used: int, remaining: int | None = None) -> Allowance:
    left = max(limit - used, 0) if remaining is None else max(min(remaining, limit - used), 0)
    return Allowance(limit=limit, used=used, remaining=left)


def _counted(rows: list[Attempt]) -> list[Attempt]:
    return [row for row in rows if row.counted]


def assistant_view(
    *,
    enabled: bool,
    subject: QuotaSubject,
    limits: QuotaLimits,
    window: QuotaWindow,
    now: datetime,
    rows: list[Attempt],
) -> AssistantQuota:
    counted = _counted(rows)
    today = [row for row in counted if row.quota_day == window.day]
    minute = [row for row in counted if row.created_at > now - MINUTE]
    pool_today = [row for row in today if row.pool is subject.pool]
    # "Used" is the caller's own provider attempts only. Shared buffers (pool, network, system)
    # never add to it; they only limit what is still available.
    mine_today = [row for row in pool_today if row.subject_key == subject.subject_key]
    mine_minute = [
        row for row in minute if row.pool is subject.pool and row.subject_key == subject.subject_key
    ]
    pool_day_left = limits.pool_daily(subject.pool) - len(pool_today)
    system_day_left = limits.global_daily - len(today)
    system_minute_left = limits.global_per_minute - len(minute)

    if subject.pool is QuotaPool.DEMO:
        net = subject.network_key
        net_today = [row for row in today if net is not None and row.network_key == net]
        net_minute = [row for row in minute if net is not None and row.network_key == net]
        personal_day = limits.visitor_daily - len(mine_today)
        personal_minute = limits.visitor_per_minute - len(mine_minute)
        shared_day = min(
            [pool_day_left, system_day_left]
            + ([limits.visitor_daily - len(net_today)] if net is not None else [])
        )
        shared_minute = min(
            [system_minute_left]
            + ([limits.visitor_per_minute - len(net_minute)] if net is not None else [])
        )
        day = _allowance(limits.visitor_daily, len(mine_today), min(personal_day, shared_day))
        per_minute = _allowance(
            limits.visitor_per_minute, len(mine_minute), min(personal_minute, shared_minute)
        )
        personal_remaining: int | None = max(personal_day, 0)
        # Daily only: a minute-only squeeze is shown by ``minute.remaining`` and is not a daily
        # shortage of the shared buffers.
        shared_limited = shared_day < personal_day
    else:
        # Private accounts share one pool with no per-account cap: the pool is the whole limit.
        day = _allowance(limits.private_daily, len(mine_today), min(pool_day_left, system_day_left))
        per_minute = _allowance(limits.global_per_minute, len(mine_minute), system_minute_left)
        personal_remaining = None
        shared_limited = True
    busy = any(
        row.subject_key == subject.subject_key
        and row.state is AttemptState.IN_FLIGHT
        and row.created_at > now - STALE_IN_FLIGHT
        for row in counted
    )
    # Primary contract. ``day.remaining`` and ``per_minute.remaining`` are already the effective
    # headroom: the smaller of the caller's own cap and every shared buffer that applies.
    personal = PersonalUsage(
        used=len(mine_today),
        limit=None if personal_remaining is None else limits.visitor_daily,
        remaining=personal_remaining,
    )
    return AssistantQuota(
        enabled=enabled,
        pool=subject.pool,
        day=window.day,
        resets_at=window.resets_at,
        timezone=limits.timezone,
        personal=personal,
        available_now=AvailableNow(
            today=day.remaining if enabled else 0,
            rolling_minute=per_minute.remaining if enabled else 0,
            in_flight=busy,
        ),
        rolling_minute_limit=per_minute.limit,
        today=day if enabled else _allowance(day.limit, day.used, 0),
        minute=per_minute if enabled else _allowance(per_minute.limit, per_minute.used, 0),
        personal_remaining=personal_remaining,
        shared_limited=shared_limited,
        in_flight=busy,
    )


def _pool_quota(
    pool: QuotaPool, limits: QuotaLimits, today: list[Attempt], denied: list[DenialCount]
) -> PoolQuota:
    rows = [row for row in today if row.pool is pool]
    states = {state: sum(1 for row in rows if row.state is state) for state in AttemptState}
    called = [row for row in rows if row.state is AttemptState.COMPLETED]
    reported = [row for row in called if row.reported]
    return PoolQuota(
        pool=pool,
        daily=_allowance(limits.pool_daily(pool), sum(1 for row in rows if row.counted)),
        in_flight=states[AttemptState.IN_FLIGHT],
        completed=states[AttemptState.COMPLETED],
        released=states[AttemptState.RELEASED],
        denied=sum(item.count for item in denied if item.pool is pool),
        estimated_tokens=sum(row.estimated_tokens for row in rows if row.counted),
        reported_attempts=len(reported),
        reported_input_tokens=sum(row.input_tokens or 0 for row in reported),
        reported_output_tokens=sum(row.output_tokens or 0 for row in reported),
        token_reporting_coverage=len(reported) / len(called) if called else None,
    )


def summary_view(
    *,
    enabled: bool,
    include_private: bool,
    limits: QuotaLimits,
    window: QuotaWindow,
    now: datetime,
    rows: list[Attempt],
    denied: list[DenialCount],
) -> QuotaSummary:
    today = [row for row in rows if row.quota_day == window.day]
    pools = [QuotaPool.PRIVATE, QuotaPool.DEMO] if include_private else [QuotaPool.DEMO]
    visible_denied = [item for item in denied if item.pool in pools]
    system = None
    if include_private:
        counted = _counted(rows)
        minute = [row for row in counted if row.created_at > now - MINUTE]
        used_today = sum(1 for row in counted if row.quota_day == window.day)
        system = SystemQuota(
            daily=_allowance(limits.global_daily, used_today),
            minute=_allowance(limits.global_per_minute, len(minute)),
            tokens_minute=_allowance(
                limits.tokens_per_minute, sum(row.budget_tokens() for row in minute)
            ),
        )
    pool_rows = [_pool_quota(pool, limits, today, visible_denied) for pool in pools]
    return QuotaSummary(
        enabled=enabled,
        visibility="system" if include_private else "demo",
        day=window.day,
        resets_at=window.resets_at,
        timezone=limits.timezone,
        system=system,
        pools=pool_rows,
        denied=[
            DeniedCount(pool=item.pool, scope=item.scope.value, count=item.count)
            for item in visible_denied
        ],
        provider_attempts=sum(pool.completed + pool.in_flight for pool in pool_rows),
        limits=ConfiguredLimits(
            provider_daily=limits.provider_daily,
            provider_per_minute=limits.provider_per_minute,
            provider_tokens_per_minute=limits.provider_tokens_per_minute,
            reserved_daily=limits.reserved_daily,
            global_daily=limits.global_daily,
            global_per_minute=limits.global_per_minute,
            private_daily=limits.private_daily,
            demo_daily=limits.demo_daily,
            visitor_daily=limits.visitor_daily,
            visitor_per_minute=limits.visitor_per_minute,
            concurrency=limits.concurrency,
            tokens_per_minute=limits.tokens_per_minute,
            max_prompt_chars=limits.max_prompt_chars,
        ),
    )
