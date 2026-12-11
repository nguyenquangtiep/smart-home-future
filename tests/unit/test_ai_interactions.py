"""AI interaction registry (G1): one record per planning request, including failed ones.

Covers: token usage from the real provider code (HTTP mocked, no network), failed and invalid
replies, the no-provider case, the owner-only read API, keyset pagination and filters, sensitive
data exclusion, household isolation and the retention purge. Synthetic household data only.
"""

import asyncio
import io
import json
import urllib.error
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from smarthome.agent.interactions import (
    UNKNOWN_POLICY_VERSION,
    AiInteraction,
    ValidationSummary,
    decode_cursor,
    encode_cursor,
)
from smarthome.agent.llm import AnthropicProvider, Completion, GeminiProvider
from smarthome.api.main import create_app
from smarthome.control.policy import POLICY_VERSION
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.persistence.ai_interaction_store import MemoryInteractionStore

# These tests exercise the model path: the V5.0.3 deterministic router is off, so every
# request reaches the scripted provider, and the per-minute request limit is lifted.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}

ORIGIN = "https://home.example"
H = f"/api/v1/homes/{HOME_ID}"
PLAN = f"{H}/plans"
REGISTRY = f"{H}/ai-interactions"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
REQUEST_MARKER = "MARKER-REQUEST-TEXT-7731"
REPLY_MARKER = "MARKER-RAW-REPLY-9942"
KEY = "AIza-sentinel-key-do-not-store"
LIGHT_ON_JSON = json.dumps(
    {
        "status": "plan",
        "intent": "act",
        "summary": f"Bật đèn {REPLY_MARKER}",
        "steps": [
            {
                "device_id": "dev-living-light",
                "capability": "on_off",
                "value": True,
            }
        ],
    }
)
LIGHT_OFF_JSON = json.dumps(
    {
        "status": "plan",
        "intent": "act",
        "summary": f"Tắt đèn {REPLY_MARKER}",
        "steps": [
            {
                "device_id": "dev-living-light",
                "capability": "on_off",
                "value": False,
                "why": "Tắt đèn phòng khách",
            }
        ],
    }
)


def _gemini_payload(text: str, prompt: int = 120, candidates: int = 40) -> dict[str, Any]:
    return {
        "candidates": [{"content": {"parts": [{"text": text}]}}],
        "usageMetadata": {
            "promptTokenCount": prompt,
            "candidatesTokenCount": candidates,
            "totalTokenCount": prompt + candidates,
        },
    }


class _Reply:
    """Stands in for urlopen: a context manager whose read() returns the JSON body."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._buffer = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def __enter__(self) -> io.BytesIO:
        return self._buffer

    def __exit__(self, *exc: object) -> None:
        return None


class ScriptedProvider:
    """A provider with a fixed reply, for tests where the provider HTTP code is not under test."""

    name = "gemini"  # production metadata: the registry accepts only anthropic or gemini
    model = "gemini-3.5-flash-lite"

    def __init__(self, reply: str) -> None:
        self._reply = reply

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self._reply)

    def complete(self, system: str, user: str) -> str:
        return self._reply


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


def _plan(client: TestClient, message: str = "Tắt đèn phòng khách.") -> dict[str, Any]:
    resp = client.post(PLAN, json={"message": message}, headers=MEMBER)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _registry(client: TestClient, query: str = "") -> dict[str, Any]:
    resp = client.get(f"{REGISTRY}{query}", headers=OWNER)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _only_record(client: TestClient) -> dict[str, Any]:
    items = _registry(client)["items"]
    assert len(items) == 1, items
    return items[0]


# ---- recording, one per request, including failures ----------------------------------------


def test_successful_gemini_plan_records_usage_and_links_to_the_plan(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)
    monkeypatch.setattr(
        "smarthome.agent.llm.urllib.request.urlopen",
        lambda *a, **k: _Reply(_gemini_payload(LIGHT_ON_JSON, prompt=120, candidates=40)),
    )
    plan = _plan(client, "Bật đèn phòng khách.")

    record = _only_record(client)
    assert record["status"] == "ready"
    assert record["provider"] == "gemini"
    assert record["model"] == "gemini-3.5-flash-lite"
    assert record["input_tokens"] == 120 and record["output_tokens"] == 40
    assert record["latency_ms"] >= 0
    assert record["error_code"] is None
    assert record["policy_version"] == POLICY_VERSION  # the rules that governed this request
    assert record["validation"] == {
        "proposed_steps": 1,
        "allowed": 1,
        "require_confirmation": 0,
        "denied": 0,
        "reason_codes": [],
    }
    assert record["plan_id"] == plan["plan_id"]


def test_successful_anthropic_plan_records_its_reported_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = AnthropicProvider(
        "sk-ant-sentinel", "claude-haiku-5-5", 8.0
    )
    reply = {
        "content": [{"type": "text", "text": LIGHT_OFF_JSON}],
        "usage": {"input_tokens": 77, "output_tokens": 21},
    }
    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", lambda *a, **k: _Reply(reply))
    _plan(client)

    record = _only_record(client)
    assert record["provider"] == "anthropic"
    assert (record["input_tokens"], record["output_tokens"]) == (77, 21)


def test_provider_failure_is_recorded_with_its_safe_code_and_no_invented_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)

    def rate_limited(*args: object, **kwargs: object) -> None:
        raise urllib.error.HTTPError("https://example.invalid", 429, "Too Many", {}, None)

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", rate_limited)
    body = _plan(client)

    assert body["status"] == "llm_unavailable"
    record = _only_record(client)
    assert record["status"] == "llm_unavailable"
    assert record["error_code"] == "rate_limited"
    assert record["input_tokens"] is None and record["output_tokens"] is None
    assert record["plan_id"] is None  # nothing was stored, so nothing is linked
    assert record["validation"]["proposed_steps"] == 0
    assert record["policy_version"] == POLICY_VERSION


def test_unparseable_reply_is_recorded_as_invalid_output_with_its_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)
    monkeypatch.setattr(
        "smarthome.agent.llm.urllib.request.urlopen",
        lambda *a, **k: _Reply(_gemini_payload("không phải JSON", prompt=50, candidates=9)),
    )
    body = _plan(client)

    assert body["status"] == "invalid_output"
    record = _only_record(client)
    assert record["status"] == "invalid_output"
    assert record["error_code"] == "invalid_output"
    assert (record["input_tokens"], record["output_tokens"]) == (50, 9)
    assert record["plan_id"] is None


def test_planning_without_a_provider_is_recorded_as_disabled(client: TestClient) -> None:
    _plan(client)
    record = _only_record(client)
    assert record["status"] == "llm_unavailable"
    assert record["error_code"] == "provider_disabled"
    assert record["provider"] is None and record["model"] is None


@pytest.mark.parametrize("status", ["clarify", "unsupported"])
def test_clarify_and_unsupported_replies_are_recorded_without_steps(
    client: TestClient, status: str
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        json.dumps({"status": status, "summary": "x", "steps": []})
    )
    _plan(client)
    record = _only_record(client)
    assert record["status"] == status
    assert record["error_code"] is None
    assert record["validation"]["proposed_steps"] == 0


def test_each_planning_request_gets_its_own_interaction_id(client: TestClient) -> None:
    _plan(client)
    _plan(client)
    ids = [item["id"] for item in _registry(client)["items"]]
    assert len(ids) == 2 and len(set(ids)) == 2


# ---- authorization -------------------------------------------------------------------------


def test_only_owners_can_read_the_registry(client: TestClient) -> None:
    _plan(client)
    listed = client.get(REGISTRY, headers=MEMBER)
    assert listed.status_code == 403
    assert listed.json()["detail"]["code"] == "FORBIDDEN_ROLE"

    item_id = _registry(client)["items"][0]["id"]
    detail = client.get(f"{REGISTRY}/{item_id}", headers=MEMBER)
    assert detail.status_code == 403


def test_unknown_interaction_is_not_found(client: TestClient) -> None:
    resp = client.get(f"{REGISTRY}/does-not-exist", headers=OWNER)
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"


# ---- pagination and filters ----------------------------------------------------------------


def test_pages_are_server_side_keyset_pages_newest_first(client: TestClient) -> None:
    for _ in range(3):
        _plan(client)

    first = _registry(client, "?limit=2")
    assert len(first["items"]) == 2 and first["next_cursor"] is not None
    second = _registry(client, f"?limit=2&cursor={first['next_cursor']}")
    assert len(second["items"]) == 1 and second["next_cursor"] is None

    seen = [item["id"] for item in first["items"] + second["items"]]
    assert len(set(seen)) == 3
    created = [item["created_at"] for item in first["items"] + second["items"]]
    assert created == sorted(created, reverse=True)


def test_filters_select_by_status_and_provider(client: TestClient) -> None:
    _plan(client)  # llm_unavailable, provider None
    assert len(_registry(client, "?status=llm_unavailable")["items"]) == 1
    assert _registry(client, "?status=ready")["items"] == []
    assert _registry(client, "?provider=gemini")["items"] == []


def test_invalid_cursor_status_and_limit_are_rejected(client: TestClient) -> None:
    bad_cursor = client.get(f"{REGISTRY}?cursor=%%%", headers=OWNER)
    assert bad_cursor.status_code == 422
    assert bad_cursor.json()["detail"]["code"] == "INVALID_CURSOR"
    assert client.get(f"{REGISTRY}?status=made_up", headers=OWNER).status_code == 422
    assert client.get(f"{REGISTRY}?limit=0", headers=OWNER).status_code == 422
    assert client.get(f"{REGISTRY}?limit=101", headers=OWNER).status_code == 422


def test_cursor_round_trips_and_garbage_is_refused() -> None:
    stamp = datetime(2026, 12, 9, 4, 0, tzinfo=UTC)
    assert decode_cursor(encode_cursor(stamp, "abc")) == (stamp, "abc")
    for garbage in ["", "!!!", "bm90LWEtZGF0ZXxhYmM"]:  # the last is "not-a-date|abc"
        with pytest.raises(ValueError):
            decode_cursor(garbage)


# ---- sensitive data is never stored ---------------------------------------------------------


def test_the_record_holds_no_request_text_reply_key_or_device_identity(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)
    monkeypatch.setattr(
        "smarthome.agent.llm.urllib.request.urlopen",
        lambda *a, **k: _Reply(_gemini_payload(LIGHT_OFF_JSON)),
    )
    _plan(client, f"Tắt đèn phòng khách. {REQUEST_MARKER}")

    record = _only_record(client)
    detail = client.get(f"{REGISTRY}/{record['id']}", headers=OWNER).text
    stored_everywhere = json.dumps(record, ensure_ascii=False) + detail
    for forbidden in (
        REQUEST_MARKER,
        REPLY_MARKER,
        KEY,
        "dev-living-light",
        "Đèn trần phòng khách",
        "Tắt đèn phòng khách",
    ):
        assert forbidden not in stored_everywhere, forbidden


# ---- household isolation and the store contract -------------------------------------------


def _interaction(
    home_id: str, interaction_id: str, at: datetime, **overrides: Any
) -> AiInteraction:
    fields: dict[str, Any] = {
        "id": interaction_id,
        "home_id": home_id,
        "actor_user_id": "user-owner",
        "created_at": at,
        "provider": None,
        "model": None,
        "status": "llm_unavailable",
        "error_code": "provider_disabled",
        "latency_ms": 3,
        "validation": ValidationSummary(),
    }
    fields.update(overrides)
    return AiInteraction(**fields)


def test_a_record_without_a_known_policy_version_keeps_the_unknown_marker() -> None:
    # Historical rows (written before G2) have no version. The default must stay "unknown";
    # it must never be replaced by the current POLICY_VERSION.
    record = _interaction(HOME_ID, "legacy-1", datetime(2026, 12, 1, tzinfo=UTC))
    assert record.policy_version == UNKNOWN_POLICY_VERSION
    assert POLICY_VERSION != UNKNOWN_POLICY_VERSION


def test_memory_store_never_returns_another_households_records() -> None:
    async def scenario() -> None:
        store = MemoryInteractionStore()
        at = datetime(2026, 12, 9, tzinfo=UTC)
        await store.record(_interaction("home-a", "ia-1", at))
        await store.record(_interaction("home-b", "ib-1", at))

        items, after = await store.list_interactions(
            "home-a", limit=10, status=None, provider=None, before=None
        )
        assert [item.id for item in items] == ["ia-1"] and after is None
        assert await store.get("home-a", "ib-1") is None
        assert await store.attach_plan("home-a", "ib-1", "plan-x") is False

    asyncio.run(scenario())


def test_memory_store_links_a_plan_to_its_interaction() -> None:
    async def scenario() -> None:
        store = MemoryInteractionStore()
        at = datetime(2026, 12, 9, tzinfo=UTC)
        await store.record(_interaction("home-a", "ia-1", at))
        assert await store.attach_plan("home-a", "ia-1", "plan-1") is True
        found = await store.get("home-a", "ia-1")
        assert found is not None and found.plan_id == "plan-1"

    asyncio.run(scenario())


def test_purge_removes_only_records_older_than_the_cutoff() -> None:
    async def scenario() -> None:
        store = MemoryInteractionStore()
        now = datetime(2026, 12, 9, tzinfo=UTC)
        await store.record(_interaction("home-a", "old", now - timedelta(days=200)))
        await store.record(_interaction("home-a", "new", now - timedelta(days=5)))
        assert await store.purge(now - timedelta(days=180)) == 1
        items, _ = await store.list_interactions(
            "home-a", limit=10, status=None, provider=None, before=None
        )
        assert [item.id for item in items] == ["new"]

    asyncio.run(scenario())


def test_the_registry_refuses_provider_and_model_values_the_database_would_refuse() -> None:
    # Same rules as migration 0006, so a test or a bug cannot pass in memory and fail in PostgreSQL.
    base = {
        "id": "ai-x",
        "home_id": HOME_ID,
        "actor_user_id": "user-owner",
        "created_at": datetime(2026, 12, 9, tzinfo=UTC),
        "status": "ready",
        "latency_ms": 1,
    }
    with pytest.raises(ValidationError):
        AiInteraction(**base, provider="scripted", model=None)
    with pytest.raises(ValidationError):
        AiInteraction(**base, provider="gemini", model="bad model!")
    with pytest.raises(ValidationError):
        AiInteraction(**base, provider="gemini", model=None, error_code="Rate Limited")


def test_retention_must_be_a_positive_number_of_days() -> None:
    assert Settings(_env_file=None).ai_interaction_retention_days == 180
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_interaction_retention_days=0)


# ---- fail closed: no plan without a record -------------------------------------------------


def test_a_plan_is_not_stored_when_its_interaction_cannot_be_recorded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.app.state.planner_provider = ScriptedProvider(LIGHT_OFF_JSON)

    async def broken_record(*args: object, **kwargs: object) -> None:
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(client.app.state.ai_interactions, "record", broken_record)
    with pytest.raises(RuntimeError):
        client.post(PLAN, json={"message": "Tắt đèn phòng khách."}, headers=MEMBER)
    assert client.app.state.plans._store._plans == {}
