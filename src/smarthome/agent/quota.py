"""AI provider quota (V5.0.2): every live provider call is reserved in a durable ledger first.

Why: the Gemini free tier is a small, shared budget (requests per minute, tokens per minute,
requests per day per Google project). A public demo must not be able to spend it, and a burst must
not exceed it. So a provider call happens only after a reservation that checks, atomically:

* the global budget (per provider day and per rolling minute), kept below Google's limits with a
  daily reserve left outside the application;
* the pool budget: private accounts and public demo sessions have separate daily budgets;
* for demo sessions, the visitor (the server-side session) and the network (a keyed digest of the
  trusted peer address) each per day, per rolling minute and in flight;
* concurrency: one call in flight per account or visitor;
* an estimated token budget per rolling minute, replaced by the provider's reported counts when
  the call returns.

Every reserved attempt counts, including failed calls: Google counts them too. A second call in
the same request needs its own reservation (``BudgetedProvider``), so a retry is never free.
If the ledger cannot be read or written, no provider call is made (fail closed).

The provider day is the calendar day in ``America/Los_Angeles`` (midnight Pacific time), the time
Google documents for resetting per-day limits. Rolling minutes are the last 60 seconds.

Raw IP addresses and session identifiers are never stored: only an HMAC digest with a server key.
"""

import hashlib
import hmac
import math
import secrets
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Protocol
from zoneinfo import ZoneInfo

from smarthome.agent.llm import MAX_OUTPUT_TOKENS, Completion, LlmProvider
from smarthome.agent.tool_contract import ModelTurn, ToolSpec, TranscriptItem
from smarthome.core.config import Settings
from smarthome.core.logging import get_logger

logger = get_logger("agent.quota")

MINUTE = timedelta(seconds=60)
# An attempt still "in flight" after this long is treated as finished for the concurrency check
# (the provider timeout is at most 30 s), so a crashed request cannot lock a visitor out. It still
# counts against every day and minute budget.
STALE_IN_FLIGHT = timedelta(seconds=60)
# Conservative estimate used for the token reservation before the provider reports real counts:
# Vietnamese text and JSON household data tokenise densely, so 2 characters per token.
CHARS_PER_TOKEN_ESTIMATE = 2


class QuotaPool(StrEnum):
    PRIVATE = "private"  # authenticated private accounts (not a public demo session)
    DEMO = "demo"  # public demo sessions


class QuotaScope(StrEnum):
    """Which limit refused a reservation. Stable codes: shown to clients and stored."""

    GLOBAL_DAY = "global_day"
    GLOBAL_MINUTE = "global_minute"
    POOL_DAY = "pool_day"
    VISITOR_DAY = "visitor_day"
    VISITOR_MINUTE = "visitor_minute"
    NETWORK_DAY = "network_day"
    NETWORK_MINUTE = "network_minute"
    CONCURRENCY = "concurrency"
    TOKENS_MINUTE = "tokens_minute"


class AttemptState(StrEnum):
    IN_FLIGHT = "in_flight"  # reserved; the provider call may be running
    COMPLETED = "completed"  # the provider was called (answered or failed)
    RELEASED = "released"  # reserved but the provider was never called; does not count


COUNTED_STATES = frozenset({AttemptState.IN_FLIGHT, AttemptState.COMPLETED})


class QuotaExceededError(Exception):
    def __init__(self, scope: QuotaScope, retry_after_s: int) -> None:
        super().__init__(scope.value)
        self.scope = scope
        self.retry_after_s = retry_after_s


class QuotaUnavailableError(Exception):
    """The quota ledger could not be used. No provider call is made."""


class RequestTooLargeError(Exception):
    """The prompt is larger than the configured limit. Nothing was reserved or sent."""


class UnbudgetedCallError(RuntimeError):
    """A provider call beyond the calls this request reserved for. Never sent."""


@dataclass(frozen=True)
class QuotaLimits:
    global_daily: int
    global_per_minute: int
    private_daily: int
    demo_daily: int
    visitor_daily: int
    visitor_per_minute: int
    concurrency: int
    tokens_per_minute: int
    max_prompt_chars: int
    provider_daily: int
    provider_per_minute: int
    provider_tokens_per_minute: int
    reserved_daily: int
    timezone: str

    @classmethod
    def from_settings(cls, settings: Settings) -> "QuotaLimits":
        return cls(
            global_daily=settings.ai_quota_global_daily,
            global_per_minute=settings.ai_quota_global_per_minute,
            private_daily=settings.ai_quota_private_daily,
            demo_daily=settings.ai_quota_demo_daily,
            visitor_daily=settings.ai_quota_demo_visitor_daily,
            visitor_per_minute=settings.ai_quota_demo_visitor_per_minute,
            concurrency=settings.ai_quota_concurrency,
            tokens_per_minute=settings.ai_quota_tokens_per_minute,
            max_prompt_chars=settings.ai_max_prompt_chars,
            provider_daily=settings.ai_provider_daily_limit,
            provider_per_minute=settings.ai_provider_per_minute_limit,
            provider_tokens_per_minute=settings.ai_provider_tokens_per_minute,
            reserved_daily=settings.ai_quota_reserved_daily,
            timezone=settings.ai_quota_timezone,
        )

    def pool_daily(self, pool: QuotaPool) -> int:
        return self.private_daily if pool is QuotaPool.PRIVATE else self.demo_daily


@dataclass(frozen=True)
class QuotaSubject:
    """Who a reservation is for. Keys are HMAC digests, never raw identifiers or addresses."""

    pool: QuotaPool
    subject_key: str  # the account (private) or the server-side session (demo)
    network_key: str | None  # demo only: the trusted peer address


@dataclass(frozen=True)
class Attempt:
    """One ledger row: a reserved provider call."""

    id: str
    created_at: datetime
    quota_day: date
    pool: QuotaPool
    subject_key: str
    network_key: str | None
    state: AttemptState
    estimated_tokens: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    finished_at: datetime | None = None

    @property
    def counted(self) -> bool:
        return self.state in COUNTED_STATES

    @property
    def reported(self) -> bool:
        return self.input_tokens is not None and self.output_tokens is not None

    def budget_tokens(self) -> int:
        """Tokens charged to the per-minute budget: the reported total when the provider gave
        both counts, otherwise the estimate reserved before the call."""
        if self.reported:
            assert self.input_tokens is not None and self.output_tokens is not None
            return self.input_tokens + self.output_tokens
        return self.estimated_tokens


@dataclass(frozen=True)
class QuotaWindow:
    day: date  # the provider day, in the quota timezone
    resets_at: datetime  # the next midnight of that timezone, in UTC


def quota_window(now: datetime, timezone: str) -> QuotaWindow:
    zone = ZoneInfo(timezone)
    local = now.astimezone(zone)
    next_midnight = datetime.combine(local.date() + timedelta(days=1), time(), tzinfo=zone)
    return QuotaWindow(day=local.date(), resets_at=next_midnight.astimezone(UTC))


def _seconds_until(at: datetime, now: datetime) -> int:
    return max(1, math.ceil((at - now).total_seconds()))


def _minute_retry(rows: list[Attempt], limit: int, now: datetime) -> int:
    """Seconds until enough of the last minute's rows age out to admit one more."""
    ordered = sorted(row.created_at for row in rows)
    release = ordered[len(ordered) - limit] if len(ordered) >= limit else ordered[0]
    return _seconds_until(release + MINUTE, now)


def decide(
    limits: QuotaLimits,
    subject: QuotaSubject,
    window: QuotaWindow,
    now: datetime,
    rows: Iterable[Attempt],
    estimated_tokens: int,
) -> tuple[QuotaScope, int] | None:
    """The first limit a new reservation would break, with a retry delay; ``None`` to admit.

    ``rows`` are the counted ledger rows of the provider day plus any of the last minute. The same
    function serves the memory and the PostgreSQL store, so both enforce exactly the same rules.
    """
    counted = [row for row in rows if row.counted]
    today = [row for row in counted if row.quota_day == window.day]
    minute = [row for row in counted if row.created_at > now - MINUTE]
    in_flight = [
        row
        for row in counted
        if row.state is AttemptState.IN_FLIGHT and row.created_at > now - STALE_IN_FLIGHT
    ]
    day_retry = _seconds_until(window.resets_at, now)

    def concurrency_retry(busy: list[Attempt]) -> int:
        return _seconds_until(min(row.created_at for row in busy) + STALE_IN_FLIGHT, now)

    mine = [row for row in in_flight if row.subject_key == subject.subject_key]
    if len(mine) >= limits.concurrency:
        return QuotaScope.CONCURRENCY, concurrency_retry(mine)
    if subject.pool is QuotaPool.DEMO:
        net = subject.network_key
        net_busy = [row for row in in_flight if net is not None and row.network_key == net]
        if net is not None and len(net_busy) >= limits.concurrency:
            return QuotaScope.CONCURRENCY, concurrency_retry(net_busy)
        visitor_minute = [row for row in minute if row.subject_key == subject.subject_key]
        if len(visitor_minute) >= limits.visitor_per_minute:
            return QuotaScope.VISITOR_MINUTE, _minute_retry(
                visitor_minute, limits.visitor_per_minute, now
            )
        net_minute = [row for row in minute if net is not None and row.network_key == net]
        if net is not None and len(net_minute) >= limits.visitor_per_minute:
            return QuotaScope.NETWORK_MINUTE, _minute_retry(
                net_minute, limits.visitor_per_minute, now
            )
        if sum(1 for row in today if row.subject_key == subject.subject_key) >= (
            limits.visitor_daily
        ):
            return QuotaScope.VISITOR_DAY, day_retry
        if net is not None and sum(1 for row in today if row.network_key == net) >= (
            limits.visitor_daily
        ):
            return QuotaScope.NETWORK_DAY, day_retry
    if sum(1 for row in today if row.pool is subject.pool) >= limits.pool_daily(subject.pool):
        return QuotaScope.POOL_DAY, day_retry
    if len(minute) >= limits.global_per_minute:
        return QuotaScope.GLOBAL_MINUTE, _minute_retry(minute, limits.global_per_minute, now)
    if len(today) >= limits.global_daily:
        return QuotaScope.GLOBAL_DAY, day_retry
    spent = sum(row.budget_tokens() for row in minute)
    if spent + estimated_tokens > limits.tokens_per_minute:
        # Admit again once enough of the oldest rows leave the minute.
        needed = spent + estimated_tokens - limits.tokens_per_minute
        freed = 0
        for row in sorted(minute, key=lambda r: r.created_at):
            freed += row.budget_tokens()
            if freed >= needed:
                return QuotaScope.TOKENS_MINUTE, _seconds_until(row.created_at + MINUTE, now)
        return QuotaScope.TOKENS_MINUTE, 60
    return None


@dataclass(frozen=True)
class DenialCount:
    pool: QuotaPool
    scope: QuotaScope
    count: int


class QuotaStore(Protocol):
    """Durable quota ledger. ``reserve`` checks and records in one atomic step."""

    durable: bool

    async def reserve(
        self,
        subject: QuotaSubject,
        estimated_tokens: int,
        now: datetime,
        limits: QuotaLimits,
        attempt_id: str,
    ) -> Attempt:
        """Record an in-flight attempt, or count a denial and raise ``QuotaExceededError``."""
        ...

    async def finish(
        self,
        attempt_id: str,
        state: AttemptState,
        input_tokens: int | None,
        output_tokens: int | None,
        now: datetime,
    ) -> None: ...

    async def day_rows(self, day: date) -> list[Attempt]: ...

    async def recent_rows(self, since: datetime) -> list[Attempt]: ...

    async def denials(self, day: date) -> list[DenialCount]: ...

    async def purge(self, before: date) -> int: ...

    async def close(self) -> None: ...


class MemoryQuotaStore:
    """Development and tests only: counters are lost when the process stops."""

    durable = False

    def __init__(self) -> None:
        self._rows: dict[str, Attempt] = {}
        self._denials: Counter[tuple[date, QuotaPool, QuotaScope]] = Counter()

    async def reserve(
        self,
        subject: QuotaSubject,
        estimated_tokens: int,
        now: datetime,
        limits: QuotaLimits,
        attempt_id: str,
    ) -> Attempt:
        # No await between the check and the insert: atomic within the event loop.
        window = quota_window(now, limits.timezone)
        rows = [
            row
            for row in self._rows.values()
            if row.counted and (row.quota_day == window.day or row.created_at > now - MINUTE)
        ]
        denial = decide(limits, subject, window, now, rows, estimated_tokens)
        if denial is not None:
            self._denials[(window.day, subject.pool, denial[0])] += 1
            raise QuotaExceededError(*denial)
        attempt = Attempt(
            id=attempt_id,
            created_at=now,
            quota_day=window.day,
            pool=subject.pool,
            subject_key=subject.subject_key,
            network_key=subject.network_key,
            state=AttemptState.IN_FLIGHT,
            estimated_tokens=estimated_tokens,
        )
        self._rows[attempt.id] = attempt
        return attempt

    async def finish(
        self,
        attempt_id: str,
        state: AttemptState,
        input_tokens: int | None,
        output_tokens: int | None,
        now: datetime,
    ) -> None:
        row = self._rows.get(attempt_id)
        if row is None or row.state is not AttemptState.IN_FLIGHT:
            return
        self._rows[attempt_id] = replace(
            row,
            state=state,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            finished_at=now,
        )

    async def day_rows(self, day: date) -> list[Attempt]:
        return [row for row in self._rows.values() if row.quota_day == day]

    async def recent_rows(self, since: datetime) -> list[Attempt]:
        return [row for row in self._rows.values() if row.created_at > since]

    async def denials(self, day: date) -> list[DenialCount]:
        return [
            DenialCount(pool=pool, scope=scope, count=count)
            for (when, pool, scope), count in sorted(self._denials.items())
            if when == day
        ]

    async def purge(self, before: date) -> int:
        old = [key for key, row in self._rows.items() if row.quota_day < before]
        for key in old:
            del self._rows[key]
        for key in [key for key in self._denials if key[0] < before]:
            del self._denials[key]
        return len(old)

    async def close(self) -> None:
        return None


@dataclass
class QuotaService:
    """Reservations for live provider calls, and the usage numbers the dashboards show."""

    store: QuotaStore
    limits: QuotaLimits
    key: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def _digest(self, kind: str, value: str) -> str:
        message = f"{kind}:{value}".encode()
        return hmac.new(self.key, message, hashlib.sha256).hexdigest()[:32]

    def subject_for(
        self, *, demo: bool, user_id: str, session_id: str | None, client_ip: str | None
    ) -> QuotaSubject:
        """Built only from server-side facts: the authenticated session and the trusted peer.

        A demo account is shared by every visitor, so the visitor is the server-side session; a
        new sign-in gets a new session, which is why the network digest is limited as well. A
        missing peer address shares one "unknown" bucket rather than escaping the network limit.
        """
        if not demo:
            return QuotaSubject(QuotaPool.PRIVATE, self._digest("user", user_id), None)
        visitor = (
            self._digest("session", session_id) if session_id else self._digest("user", user_id)
        )
        return QuotaSubject(QuotaPool.DEMO, visitor, self._digest("ip", client_ip or "unknown"))

    def window(self) -> QuotaWindow:
        return quota_window(self.clock(), self.limits.timezone)

    async def reserve(self, subject: QuotaSubject, estimated_tokens: int) -> Attempt:
        try:
            return await self.store.reserve(
                subject, estimated_tokens, self.clock(), self.limits, str(uuid.uuid4())
            )
        except QuotaExceededError as denied:
            logger.info(
                "AI_QUOTA_DENIED pool=%s scope=%s retry_after_s=%d",
                subject.pool.value,
                denied.scope.value,
                denied.retry_after_s,
            )
            raise
        except Exception as exc:
            # Fail closed: without a working ledger no provider call is made.
            logger.error("AI_QUOTA_UNAVAILABLE error=%s", type(exc).__name__)
            raise QuotaUnavailableError from None

    async def finish(self, attempt: Attempt, sent: bool, completion: Completion | None) -> None:
        await self.store.finish(
            attempt.id,
            AttemptState.COMPLETED if sent else AttemptState.RELEASED,
            completion.input_tokens if completion else None,
            completion.output_tokens if completion else None,
            self.clock(),
        )

    async def snapshot(self) -> tuple[QuotaWindow, datetime, list[Attempt], list[DenialCount]]:
        """The provider day's rows plus the last minute's, and the day's denial counts."""
        now = self.clock()
        window = quota_window(now, self.limits.timezone)
        try:
            today = await self.store.day_rows(window.day)
            recent = await self.store.recent_rows(now - MINUTE)
            denied = await self.store.denials(window.day)
        except Exception as exc:
            logger.error("AI_QUOTA_UNAVAILABLE error=%s", type(exc).__name__)
            raise QuotaUnavailableError from None
        rows = {row.id: row for row in [*today, *recent]}
        return window, now, list(rows.values()), denied


class BudgetedProvider:
    """The configured provider, as seen by one planning request.

    Each call checks the prompt size, reserves quota, calls the provider, then records the outcome
    and the token counts it reported. The planner makes one call; a second call (a retry) would
    need another reservation, and beyond ``max_calls`` it is refused without being sent.
    """

    def __init__(
        self,
        inner: LlmProvider,
        *,
        reserve: Callable[[int], Attempt],
        finish: Callable[[Attempt, bool, Completion | None], None],
        max_prompt_chars: int,
        max_calls: int = 1,
    ) -> None:
        self._inner = inner
        self._reserve = reserve
        self._finish = finish
        self._max_prompt_chars = max_prompt_chars
        self._max_calls = max_calls
        self.calls = 0

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def model(self) -> str:
        return self._inner.model

    @property
    def requires_intent(self) -> bool:
        # Forwarded explicitly: the planner reads this flag on the wrapper, and a live provider's
        # plans must keep the intent contract even when the call is budgeted.
        return bool(getattr(self._inner, "requires_intent", False))

    @property
    def supports_tools(self) -> bool:
        # Forwarded so the planner can choose the tool loop for a budgeted provider. Each loop turn
        # is a call.
        return getattr(self._inner, "supports_tools", False) is True

    def complete_turn(
        self, system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
    ) -> ModelTurn:
        """One tool-calling turn, budgeted like a text call: a reservation before the call, the
        counts after it.
        A loop of N turns therefore needs N calls in the budget (``max_calls``)."""
        if self.calls >= self._max_calls:
            raise UnbudgetedCallError("provider call beyond this request's budget")
        prompt_chars = (
            len(system)
            + sum(len(repr(item)) for item in transcript)
            + sum(len(repr(spec)) for spec in tools)
        )
        if prompt_chars > self._max_prompt_chars:
            raise RequestTooLargeError
        estimated = math.ceil(prompt_chars / CHARS_PER_TOKEN_ESTIMATE) + MAX_OUTPUT_TOKENS
        attempt = self._reserve(estimated)
        self.calls += 1
        turn: ModelTurn | None = None
        try:
            turn = self._inner.complete_turn(system, transcript, tools)  # type: ignore[attr-defined]
            return turn
        finally:
            usage = Completion(
                text="",
                input_tokens=turn.input_tokens if turn else None,
                output_tokens=turn.output_tokens if turn else None,
                model_version=turn.model_version if turn else None,
            )
            self._record(attempt, usage if turn is not None else None)

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        if self.calls >= self._max_calls:
            raise UnbudgetedCallError("provider call beyond this request's budget")
        prompt_chars = len(system) + len(user)
        if prompt_chars > self._max_prompt_chars:
            raise RequestTooLargeError
        estimated = math.ceil(prompt_chars / CHARS_PER_TOKEN_ESTIMATE) + MAX_OUTPUT_TOKENS
        attempt = self._reserve(estimated)  # raises when refused; nothing is sent then
        self.calls += 1
        completion: Completion | None = None
        try:
            # A failed call (LlmError) still counts: the request reached the provider.
            completion = self._inner.complete_detailed(system, user)
            return completion
        finally:
            self._record(attempt, completion)

    def _record(self, attempt: Attempt, completion: Completion | None) -> None:
        try:
            self._finish(attempt, True, completion)
        except Exception as exc:
            # The row stays in flight, so it still counts: the safe side of a lost update.
            logger.error("AI_QUOTA_FINISH_FAILED error=%s", type(exc).__name__)


def quota_key(settings: Settings) -> bytes:
    """The HMAC key for quota digests. A random per-process key when none is configured, which
    is accepted only where live AI is off or the environment is local/test (see Settings)."""
    if settings.ai_quota_key is not None:
        return settings.ai_quota_key.get_secret_value().encode()
    return secrets.token_bytes(32)
