"""AI provider quota (V5.0.2): limits, windows, abuse controls, the budgeted provider and the HTTP
behaviour. Memory store and provider doubles only; no live AI call is ever made."""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion, LlmError
from smarthome.agent.quota import (
    Attempt,
    AttemptState,
    BudgetedProvider,
    MemoryQuotaStore,
    QuotaExceededError,
    QuotaLimits,
    QuotaPool,
    QuotaScope,
    QuotaService,
    QuotaSubject,
    QuotaUnavailableError,
    RequestTooLargeError,
    UnbudgetedCallError,
    decide,
    quota_window,
)
from smarthome.api.main import create_app
from smarthome.core.config import ConfigError, Settings
from smarthome.demo_home import HOME_ID

# These tests exercise the model path: the V5.0.3 deterministic router is off, so every
# request reaches the scripted provider, and the per-minute request limit is lifted.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}

ORIGIN = "http://testserver"
OWNER = {"X-Dev-User": "user-owner"}
MEMBER = {"X-Dev-User": "user-member"}
GUEST = {"X-Dev-User": "user-guest"}
H = f"/api/v1/homes/{HOME_ID}"
# 10:00 Pacific (standard time) on a plain day.
T0 = datetime(2026, 12, 9, 18, 0, tzinfo=UTC)

LIMITS = QuotaLimits(
    global_daily=6,
    global_per_minute=4,
    private_daily=4,
    demo_daily=4,
    visitor_daily=3,
    visitor_per_minute=2,
    concurrency=1,
    tokens_per_minute=10_000,
    max_prompt_chars=40_000,
    provider_daily=10,
    provider_per_minute=5,
    provider_tokens_per_minute=20_000,
    reserved_daily=2,
    timezone="America/Los_Angeles",
)
PRIVATE = QuotaSubject(QuotaPool.PRIVATE, "a" * 32, None)


def demo(visitor: str = "b", network: str = "c") -> QuotaSubject:
    return QuotaSubject(QuotaPool.DEMO, visitor * 32, network * 32)


class Clock:
    def __init__(self, now: datetime = T0) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def service(limits: QuotaLimits = LIMITS, clock: Clock | None = None) -> QuotaService:
    return QuotaService(MemoryQuotaStore(), limits, key=b"k" * 32, clock=clock or Clock())


def use(quota: QuotaService, subject: QuotaSubject, tokens: int = 100) -> Attempt:
    """Reserve and complete one call, as a finished provider attempt."""
    attempt = asyncio.run(quota.reserve(subject, tokens))
    asyncio.run(quota.finish(attempt, True, None))
    return attempt


def refused(quota: QuotaService, subject: QuotaSubject, tokens: int = 100) -> QuotaExceededError:
    with pytest.raises(QuotaExceededError) as caught:
        asyncio.run(quota.reserve(subject, tokens))
    return caught.value


# ---- windows -------------------------------------------------------------------------------


def test_provider_day_is_the_pacific_calendar_day() -> None:
    window = quota_window(T0, "America/Los_Angeles")
    assert window.day == date(2026, 12, 9)
    assert window.resets_at == datetime(2026, 12, 10, 8, 0, tzinfo=UTC)  # midnight PST
    # 07:59 UTC on the 10th is still the 9th in Pacific time.
    assert quota_window(datetime(2026, 12, 10, 7, 59, tzinfo=UTC), LIMITS.timezone).day == T0.date()


def test_provider_day_follows_daylight_saving_time() -> None:
    summer = quota_window(datetime(2026, 7, 1, 12, 0, tzinfo=UTC), LIMITS.timezone)
    assert summer.resets_at == datetime(2026, 7, 2, 7, 0, tzinfo=UTC)  # midnight PDT


def test_day_budget_resets_at_pacific_midnight() -> None:
    clock = Clock(datetime(2026, 12, 10, 7, 50, tzinfo=UTC))
    quota = service(clock=clock)
    for _ in range(LIMITS.private_daily):
        use(quota, PRIVATE)
        clock.advance(61)
    denied = refused(quota, PRIVATE)
    assert denied.scope is QuotaScope.POOL_DAY
    clock.now = datetime(2026, 12, 10, 8, 0, 1, tzinfo=UTC)
    use(quota, PRIVATE)  # a new provider day


# ---- exact boundaries ----------------------------------------------------------------------


def test_private_pool_admits_exactly_its_daily_budget() -> None:
    clock = Clock()
    quota = service(clock=clock)
    for _ in range(LIMITS.private_daily):
        use(quota, PRIVATE)
        clock.advance(61)
    denied = refused(quota, PRIVATE)
    assert denied.scope is QuotaScope.POOL_DAY
    assert denied.retry_after_s == int((quota.window().resets_at - clock.now).total_seconds())


def test_global_day_caps_both_pools_together() -> None:
    clock = Clock()
    quota = service(clock=clock)
    for index in range(LIMITS.global_daily):
        subject = PRIVATE if index % 2 == 0 else demo(visitor=str(index), network=str(index))
        use(quota, subject)
        clock.advance(61)
    assert refused(quota, PRIVATE).scope is QuotaScope.GLOBAL_DAY
    assert refused(quota, demo("x", "y")).scope is QuotaScope.GLOBAL_DAY


def test_demo_pool_is_separate_from_the_private_pool() -> None:
    clock = Clock()
    limits = QuotaLimits(**{**LIMITS.__dict__, "global_daily": 8, "provider_daily": 10})
    quota = service(limits, clock)
    for index in range(limits.demo_daily):
        use(quota, demo(visitor=str(index), network=str(index)))
        clock.advance(61)
    assert refused(quota, demo("x", "y")).scope is QuotaScope.POOL_DAY
    use(quota, PRIVATE)  # the private budget is untouched


def test_rolling_minute_admits_again_exactly_sixty_seconds_later() -> None:
    clock = Clock()
    quota = service(clock=clock)
    first = use(quota, PRIVATE)
    clock.advance(10)
    for index in range(LIMITS.global_per_minute - 1):
        use(quota, demo(visitor=str(index), network=str(index)))
    denied = refused(quota, demo("x", "y"))
    assert denied.scope is QuotaScope.GLOBAL_MINUTE
    assert denied.retry_after_s == 50
    clock.now = first.created_at + timedelta(seconds=59.999)
    assert refused(quota, demo("x", "y")).scope is QuotaScope.GLOBAL_MINUTE
    # A row counts for 60 s: exactly when the retry delay ends, the next call is admitted.
    clock.now = first.created_at + timedelta(seconds=60)
    use(quota, demo("x", "y"))


# ---- demo visitors and abuse resistance ------------------------------------------------------


def test_demo_visitor_minute_and_day_limits() -> None:
    clock = Clock()
    quota = service(clock=clock)
    visitor = demo()
    use(quota, visitor)
    use(quota, visitor)
    assert refused(quota, visitor).scope is QuotaScope.VISITOR_MINUTE
    clock.advance(61)
    use(quota, visitor)
    clock.advance(61)
    assert refused(quota, visitor).scope is QuotaScope.VISITOR_DAY


def test_new_session_on_the_same_network_does_not_get_a_new_allowance() -> None:
    clock = Clock()
    quota = service(clock=clock)
    for index in range(LIMITS.visitor_daily):
        use(quota, demo(visitor=str(index), network="n"))  # a fresh sign-in every time
        clock.advance(61)
    assert refused(quota, demo(visitor="z", network="n")).scope is QuotaScope.NETWORK_DAY
    use(quota, demo(visitor="z", network="m"))  # another network still has its allowance


def test_one_call_in_flight_per_visitor_and_per_network() -> None:
    clock = Clock()
    quota = service(clock=clock)
    asyncio.run(quota.reserve(demo("v", "n"), 100))  # still running
    assert refused(quota, demo("v", "n")).scope is QuotaScope.CONCURRENCY
    assert refused(quota, demo("w", "n")).scope is QuotaScope.CONCURRENCY
    asyncio.run(quota.reserve(PRIVATE, 100))
    assert refused(quota, PRIVATE).scope is QuotaScope.CONCURRENCY


def test_a_stuck_in_flight_attempt_stops_blocking_but_still_counts() -> None:
    clock = Clock()
    quota = service(clock=clock)
    asyncio.run(quota.reserve(PRIVATE, 100))  # never finished (for example a crash)
    clock.advance(61)
    use(quota, PRIVATE)
    snapshot = asyncio.run(quota.snapshot())
    assert sum(1 for row in snapshot[2] if row.counted) == 2


def test_concurrent_reservations_never_exceed_the_limit() -> None:
    quota = service()

    async def burst() -> list[object]:
        subjects = [demo(visitor=str(i), network=str(i)) for i in range(12)]
        return await asyncio.gather(
            *(quota.reserve(subject, 100) for subject in subjects), return_exceptions=True
        )

    results = asyncio.run(burst())
    granted = [r for r in results if isinstance(r, Attempt)]
    assert len(granted) == LIMITS.global_per_minute
    assert all(isinstance(r, QuotaExceededError) for r in results if r not in granted)


# ---- tokens ----------------------------------------------------------------------------------


def test_token_budget_uses_the_estimate_until_the_provider_reports() -> None:
    clock = Clock()
    quota = service(clock=clock)
    first = asyncio.run(quota.reserve(PRIVATE, 6_000))
    denied = refused(quota, demo(), 6_000)
    assert denied.scope is QuotaScope.TOKENS_MINUTE
    # The provider reports far fewer tokens: the reported total replaces the estimate.
    asyncio.run(quota.finish(first, True, Completion("{}", input_tokens=900, output_tokens=100)))
    use(quota, demo(), 6_000)


def test_partial_token_report_keeps_the_estimate() -> None:
    quota = service()
    first = asyncio.run(quota.reserve(PRIVATE, 6_000))
    asyncio.run(quota.finish(first, True, Completion("{}", input_tokens=900, output_tokens=None)))
    assert refused(quota, demo(), 6_000).scope is QuotaScope.TOKENS_MINUTE


def test_decide_is_pure_and_admits_an_empty_ledger() -> None:
    assert decide(LIMITS, PRIVATE, quota_window(T0, LIMITS.timezone), T0, [], 100) is None


# ---- denials are counted, never stored one by one ----------------------------------------------


def test_denials_are_counted_per_pool_and_scope() -> None:
    quota = service()
    asyncio.run(quota.reserve(PRIVATE, 100))
    for _ in range(3):
        refused(quota, PRIVATE)
    _, _, _, denied = asyncio.run(quota.snapshot())
    assert [(d.pool, d.scope, d.count) for d in denied] == [
        (QuotaPool.PRIVATE, QuotaScope.CONCURRENCY, 3)
    ]


# ---- subjects come from server-side facts only ------------------------------------------------


def test_subjects_are_keyed_digests_not_raw_identifiers() -> None:
    quota = service()
    subject = quota.subject_for(
        demo=True, user_id="user-owner", session_id="session-1", client_ip="203.0.113.7"
    )
    assert subject.pool is QuotaPool.DEMO
    assert "session-1" not in subject.subject_key and "203.0.113.7" not in str(subject.network_key)
    assert len(subject.subject_key) == 32
    other = quota.subject_for(
        demo=True, user_id="user-owner", session_id="session-2", client_ip="203.0.113.7"
    )
    assert other.subject_key != subject.subject_key and other.network_key == subject.network_key
    # An unknown peer shares one bucket instead of escaping the network limit.
    unknown = quota.subject_for(demo=True, user_id="u", session_id="s", client_ip=None)
    assert (
        unknown.network_key
        == quota.subject_for(demo=True, user_id="v", session_id="t", client_ip=None).network_key
    )
    private = quota.subject_for(demo=False, user_id="u", session_id="s", client_ip="203.0.113.7")
    assert private.pool is QuotaPool.PRIVATE and private.network_key is None


# ---- the budgeted provider ------------------------------------------------------------------


class FakeProvider:
    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, *replies: str | LlmError | Completion) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, LlmError):
            raise reply
        if isinstance(reply, Completion):
            return reply
        return Completion(reply, input_tokens=40, output_tokens=10)


def budgeted(inner: FakeProvider, quota: QuotaService, **kwargs: Any) -> BudgetedProvider:
    def reserve(tokens: int) -> Attempt:
        return asyncio.run(quota.reserve(PRIVATE, tokens))

    def finish(attempt: Attempt, sent: bool, completion: Completion | None) -> None:
        asyncio.run(quota.finish(attempt, sent, completion))

    return BudgetedProvider(
        inner, reserve=reserve, finish=finish, max_prompt_chars=kwargs.get("max_chars", 1000)
    )


def _rows(quota: QuotaService) -> list[Attempt]:
    return asyncio.run(quota.snapshot())[2]


def test_failed_provider_call_still_counts() -> None:
    quota = service()
    wrapper = budgeted(FakeProvider(LlmError("down", "unavailable")), quota)
    with pytest.raises(LlmError):
        wrapper.complete_detailed("s", "u")
    [row] = _rows(quota)
    assert row.state is AttemptState.COMPLETED and not row.reported


def test_successful_call_records_reported_tokens_separately_from_the_estimate() -> None:
    quota = service()
    budgeted(FakeProvider("{}"), quota).complete_detailed("s" * 10, "u" * 10)
    [row] = _rows(quota)
    assert (row.input_tokens, row.output_tokens) == (40, 10)
    assert row.estimated_tokens == 10 + 1024  # 20 chars / 2 + MAX_OUTPUT_TOKENS


def test_a_retry_is_never_an_unbudgeted_call() -> None:
    quota = service()
    inner = FakeProvider("{}", "{}")
    wrapper = budgeted(inner, quota)
    wrapper.complete_detailed("s", "u")
    with pytest.raises(UnbudgetedCallError):
        wrapper.complete_detailed("s", "u")
    assert inner.calls == 1 and len(_rows(quota)) == 1


def test_oversized_prompt_is_refused_before_any_reservation() -> None:
    quota = service()
    inner = FakeProvider("{}")
    with pytest.raises(RequestTooLargeError):
        budgeted(inner, quota, max_chars=10).complete_detailed("s" * 6, "u" * 6)
    assert inner.calls == 0 and _rows(quota) == []


def test_refused_reservation_never_reaches_the_provider() -> None:
    quota = service()
    asyncio.run(quota.reserve(PRIVATE, 100))  # in flight: the next one is refused
    inner = FakeProvider("{}")
    with pytest.raises(QuotaExceededError):
        budgeted(inner, quota).complete_detailed("s", "u")
    assert inner.calls == 0


class BrokenStore(MemoryQuotaStore):
    async def reserve(self, *args: Any, **kwargs: Any) -> Attempt:
        raise OSError("database unreachable")

    async def day_rows(self, day: date) -> list[Attempt]:
        raise OSError("database unreachable")


def test_unavailable_ledger_fails_closed() -> None:
    quota = QuotaService(BrokenStore(), LIMITS, key=b"k" * 32, clock=Clock())
    with pytest.raises(QuotaUnavailableError):
        asyncio.run(quota.reserve(PRIVATE, 100))
    with pytest.raises(QuotaUnavailableError):
        asyncio.run(quota.snapshot())


# ---- settings ------------------------------------------------------------------------------


def _settings(**values: Any) -> Settings:
    return Settings(_env_file=None, environment="test", **values)


def test_default_budgets_match_the_confirmed_free_tier_with_a_reserve() -> None:
    settings = _settings()
    assert settings.ai_quota_global_daily + settings.ai_quota_reserved_daily == 500
    assert settings.ai_quota_global_per_minute == 10 < settings.ai_provider_per_minute_limit
    assert (settings.ai_quota_private_daily, settings.ai_quota_demo_daily) == (200, 200)
    assert (
        settings.ai_quota_demo_visitor_daily,
        settings.ai_quota_demo_visitor_per_minute,
        settings.ai_quota_concurrency,
    ) == (10, 3, 1)
    assert settings.ai_quota_timezone == "America/Los_Angeles"


@pytest.mark.parametrize(
    "values",
    [
        {"ai_quota_global_daily": 450},  # 450 + 100 reserved > 500
        {"ai_quota_global_per_minute": 16},
        {"ai_quota_tokens_per_minute": 260_000},
        {"ai_quota_demo_daily": 401},
        {"ai_quota_demo_visitor_daily": 201},
        {"ai_quota_key": "too-short"},
    ],
)
def test_budgets_above_the_provider_limits_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises((ConfigError, ValueError)):
        _settings(**values)


def test_live_ai_outside_local_test_needs_a_quota_key() -> None:
    strict = {
        "environment": "staging",
        "database_url": "postgresql://u:p@127.0.0.1:5432/db",
        "allowed_origins": ("https://demo.example",),
        "llm_provider": "gemini",
        "llm_api_key": "test-key-not-real",
    }
    with pytest.raises(ConfigError, match="AI_QUOTA_KEY"):
        Settings(_env_file=None, **strict)
    Settings(_env_file=None, **strict, ai_quota_key="q" * 32)
    # Live AI off: no key needed, so the current deployment configuration still starts.
    Settings(_env_file=None, **{**strict, "llm_provider": "none", "llm_api_key": None})


# ---- HTTP: planning under quota, and the quota endpoints --------------------------------------

_PLAN_REPLY = json.dumps(
    {
        "status": "plan",
        "summary": "Tắt đèn",
        "steps": [
            {"device_id": "dev-living-light", "capability": "on_off", "value": False, "why": "x"}
        ],
    }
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


def _ask(
    client: TestClient, headers: dict[str, str] = OWNER, message: str = "tắt đèn phòng khách"
) -> Any:
    return client.post(
        f"{H}/plans", json={"message": message}, headers={**headers, "Origin": ORIGIN}
    )


# The simulated living light starts off: a reply that turns it off is already satisfied, so the
# request that must end in a runnable plan asks for the change that is actually needed.
_PLAN_ON_REPLY = json.dumps(
    {
        "status": "plan",
        "summary": "Bật đèn",
        "steps": [
            {"device_id": "dev-living-light", "capability": "on_off", "value": True, "why": "x"}
        ],
    }
)


def test_disabled_ai_reserves_nothing(client: TestClient) -> None:
    assert _ask(client).json()["status"] == "llm_unavailable"
    assert _rows(client.app.state.quota) == []
    body = client.get(f"{H}/ai-quota", headers=OWNER).json()
    assert body["enabled"] is False and body["today"]["remaining"] == 0


def test_each_planning_request_reserves_one_attempt(client: TestClient) -> None:
    client.app.state.planner_provider = FakeProvider(LlmError("x", "unavailable"), _PLAN_ON_REPLY)
    assert _ask(client).json()["status"] == "llm_unavailable"
    assert _ask(client, OWNER, "bật đèn phòng khách").json()["status"] == "ready"
    rows = _rows(client.app.state.quota)
    assert [row.state for row in rows] == [AttemptState.COMPLETED] * 2
    body = client.get(f"{H}/ai-quota", headers=OWNER).json()
    assert body["pool"] == "private" and body["today"]["used"] == 2
    assert body["today"]["remaining"] == 198


def test_exhausted_quota_answers_429_with_retry_and_never_calls(client: TestClient) -> None:
    inner = FakeProvider(_PLAN_REPLY)
    client.app.state.planner_provider = inner
    quota: QuotaService = client.app.state.quota
    client.app.state.quota = QuotaService(
        quota.store, QuotaLimits(**{**quota.limits.__dict__, "private_daily": 0}), key=b"k" * 32
    )
    resp = _ask(client)
    assert resp.status_code == 429
    detail = resp.json()["detail"]
    assert detail["code"] == "AI_QUOTA_EXCEEDED" and detail["scope"] == "pool_day"
    assert int(resp.headers["Retry-After"]) == detail["retry_after_s"] > 0
    assert "Thử lại sau khoảng" in detail["message"]
    assert inner.calls == 0
    # A refused request writes no AI interaction record.
    assert (
        asyncio.run(client.app.state.ai_interactions.list_in_range(HOME_ID, since=None, until=None))
        == []
    )


def test_unavailable_quota_answers_503_and_never_calls(client: TestClient) -> None:
    inner = FakeProvider(_PLAN_REPLY)
    client.app.state.planner_provider = inner
    client.app.state.quota = QuotaService(BrokenStore(), LIMITS, key=b"k" * 32)
    resp = _ask(client)
    assert resp.status_code == 503 and resp.json()["detail"]["code"] == "AI_QUOTA_UNAVAILABLE"
    assert inner.calls == 0
    assert client.get(f"{H}/ai-quota", headers=OWNER).status_code == 503


def test_guest_cannot_plan_or_read_the_assistant_quota(client: TestClient) -> None:
    client.app.state.planner_provider = FakeProvider(_PLAN_REPLY)
    assert _ask(client, GUEST).status_code == 403
    assert client.get(f"{H}/ai-quota", headers=GUEST).status_code == 403
    assert client.get(f"{H}/ai-quota", headers=MEMBER).status_code == 200


def test_quota_summary_is_owner_only_and_shows_the_system_to_private_owners(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = FakeProvider(_PLAN_REPLY)
    _ask(client)
    assert client.get(f"{H}/ai-quota/summary", headers=MEMBER).status_code == 403
    assert client.get(f"{H}/ai-quota/summary", headers=GUEST).status_code == 403
    body = client.get(f"{H}/ai-quota/summary", headers=OWNER).json()
    assert body["visibility"] == "system" and body["enabled"] is True
    assert body["system"]["daily"] == {"limit": 400, "used": 1, "remaining": 399}
    assert [pool["pool"] for pool in body["pools"]] == ["private", "demo"]
    private = body["pools"][0]
    assert private["completed"] == 1 and private["reported_attempts"] == 1
    assert private["reported_input_tokens"] == 40 and private["token_reporting_coverage"] == 1.0
    assert private["estimated_tokens"] > private["reported_input_tokens"]
    assert body["provider_attempts"] == 1
    assert body["limits"]["reserved_daily"] == 100


def test_quota_endpoints_hide_raw_keys(client: TestClient) -> None:
    client.app.state.planner_provider = FakeProvider(_PLAN_REPLY)
    _ask(client)
    [row] = _rows(client.app.state.quota)
    for path in ("/ai-quota", "/ai-quota/summary"):
        text = client.get(f"{H}{path}", headers=OWNER).text
        assert row.subject_key not in text and "user-owner" not in text
