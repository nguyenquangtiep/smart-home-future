"""What the AI Assistant shows about the caller's own provider attempts (V5.0.2 follow-up).

The Assistant must count only the caller's own attempts as "used", and report shared buffers
(pool, network, system) only as a limit on what is still available. Memory store and provider
doubles only; no live AI call is ever made.
"""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion
from smarthome.agent.quota import (
    MemoryQuotaStore,
    QuotaLimits,
    QuotaPool,
    QuotaService,
    QuotaSubject,
)
from smarthome.agent.quota_report import assistant_view
from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

# The model path: the deterministic router is off, so each planning request reaches the provider.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}
ORIGIN = "http://testserver"
OWNER = {"X-Dev-User": "user-owner"}
MEMBER = {"X-Dev-User": "user-member"}
H = f"/api/v1/homes/{HOME_ID}"


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class FakeProvider:
    """A scripted provider: each reply is returned once, and every call is counted."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        return Completion(self.replies.pop(0), input_tokens=40, output_tokens=10)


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
T0 = datetime(2026, 12, 9, 18, 0, tzinfo=UTC)  # 10:00 Pacific, a plain day


def _service(clock: Clock, limits: QuotaLimits = LIMITS) -> QuotaService:
    return QuotaService(MemoryQuotaStore(), limits, key=b"k" * 32, clock=clock)


def _use(quota: QuotaService, subject: QuotaSubject) -> None:
    attempt = asyncio.run(quota.reserve(subject, 100))
    asyncio.run(quota.finish(attempt, True, None))


def _view(quota: QuotaService, subject: QuotaSubject) -> Any:
    window, now, rows, _ = asyncio.run(quota.snapshot())
    return assistant_view(
        enabled=True, subject=subject, limits=quota.limits, window=window, now=now, rows=rows
    )


def _visitor(visitor: str, network: str) -> QuotaSubject:
    return QuotaSubject(QuotaPool.DEMO, visitor * 32, network * 32)


def _private(user: str) -> QuotaSubject:
    return QuotaSubject(QuotaPool.PRIVATE, user * 32, None)


# ---- used counts only the caller's own attempts ---------------------------------------------


def test_private_used_is_the_callers_own_attempts_not_the_whole_pool() -> None:
    clock = Clock(T0)
    quota = _service(clock)
    _use(quota, _private("a"))
    clock.advance(61)
    _use(quota, _private("a"))
    clock.advance(61)
    other = _view(quota, _private("c"))
    assert other.today.used == 0
    # The pool is shared: the other account still sees what is left of it.
    assert other.today.remaining == LIMITS.private_daily - 2
    assert other.personal_remaining is None
    assert other.shared_limited is True


def test_demo_used_ignores_other_visitors_on_the_same_network() -> None:
    clock = Clock(T0)
    quota = _service(clock)
    _use(quota, _visitor("b", "n"))
    clock.advance(61)
    _use(quota, _visitor("b", "n"))
    clock.advance(61)
    stranger = _view(quota, _visitor("a", "n"))
    assert stranger.today.used == 0
    assert stranger.personal_remaining == LIMITS.visitor_daily
    # The network cap still applies: the shared headroom is what limits the caller.
    assert stranger.today.remaining == LIMITS.visitor_daily - 2
    assert stranger.shared_limited is True


def test_personal_remaining_and_effective_remaining_differ_when_a_shared_buffer_binds() -> None:
    clock = Clock(T0)
    quota = _service(clock)
    # Other visitors on other networks use the whole demo pool.
    for index in range(LIMITS.demo_daily):
        _use(quota, _visitor(f"x{index}", f"m{index}"))
        clock.advance(61)
    view = _view(quota, _visitor("a", "z"))
    assert view.today.used == 0
    assert view.personal_remaining == LIMITS.visitor_daily
    assert view.today.remaining == 0
    assert view.shared_limited is True


def test_a_spent_personal_daily_cap_with_only_minute_pressure_is_not_a_shared_daily_limit() -> None:
    # The personal daily cap is spent. The shared daily buffers have room. Only the rolling minute
    # is full, because other visitors on another network used the last slots of the minute.
    minute_limits = QuotaLimits(
        **{**LIMITS.__dict__, "global_daily": 20, "demo_daily": 20, "global_per_minute": 2}
    )
    clock = Clock(T0 - timedelta(hours=2))
    quota = _service(clock, minute_limits)
    for _ in range(minute_limits.visitor_daily):
        _use(quota, _visitor("a", "n"))
        clock.advance(61)
    clock.now = T0
    for index in range(minute_limits.global_per_minute):
        _use(quota, _visitor(f"o{index}", f"m{index}"))
    view = _view(quota, _visitor("a", "n"))
    assert view.today.used == 3
    assert view.personal_remaining == 0
    assert view.today.remaining == 0
    assert view.shared_limited is False  # daily shared buffers are not what is exhausted
    assert view.minute.remaining == 0  # the minute pressure is shown on the minute allowance


def test_own_allowance_is_the_limit_when_no_shared_buffer_binds() -> None:
    clock = Clock(T0)
    quota = _service(clock)
    _use(quota, _visitor("a", "z"))
    clock.advance(61)
    view = _view(quota, _visitor("a", "z"))
    assert view.today.used == 1
    assert view.personal_remaining == LIMITS.visitor_daily - 1
    assert view.today.remaining == LIMITS.visitor_daily - 1
    assert view.shared_limited is False


def test_personal_used_resets_only_with_the_provider_day() -> None:
    clock = Clock(T0)
    quota = _service(clock)
    _use(quota, _visitor("a", "z"))
    clock.now = T0 + timedelta(days=1)  # next Pacific day
    assert _view(quota, _visitor("a", "z")).today.used == 0


# ---- HTTP: the Assistant endpoint, two signed-in accounts -----------------------------------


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


_PLAN_REPLY = json.dumps(
    {
        "status": "plan",
        "summary": "Tắt đèn",
        "steps": [
            {"device_id": "dev-living-light", "capability": "on_off", "value": False, "why": "x"}
        ],
    }
)


def test_member_does_not_see_the_owners_attempts_as_their_own(client: TestClient) -> None:
    provider = FakeProvider(_PLAN_REPLY, _PLAN_REPLY)
    client.app.state.planner_provider = provider
    for _ in range(2):
        resp = client.post(
            f"{H}/plans",
            json={"message": "tắt đèn phòng khách"},
            headers={**OWNER, "Origin": ORIGIN},
        )
        assert resp.status_code == 200
    assert provider.calls == 2
    owner_resp = client.get(f"{H}/ai-quota", headers=OWNER)
    member_resp = client.get(f"{H}/ai-quota", headers=MEMBER)
    owner, member = owner_resp.json(), member_resp.json()
    assert owner["today"]["used"] == 2
    assert member["today"]["used"] == 0
    assert member["personal_remaining"] is None
    assert member["shared_limited"] is True
    assert member["today"]["remaining"] == owner["today"]["remaining"]
    assert member["resets_at"] == owner["resets_at"]
    # A personalized allowance must never be kept by a shared cache.
    assert owner_resp.headers["cache-control"] == "private, no-store"
    assert member_resp.headers["cache-control"] == "private, no-store"
    summary = client.get(f"{H}/ai-quota/summary", headers=OWNER)
    assert summary.status_code == 200
    assert summary.headers["cache-control"] == "private, no-store"
