"""Gemini provider (P0-15D) with mocked HTTP. No network and no real key: every reply is scripted at
the ``urlopen`` boundary. The key sentinel below is fake and must never appear in any output."""

import io
import json
import urllib.error
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import (
    DEFAULT_MODELS,
    AnthropicProvider,
    GeminiProvider,
    LlmError,
    build_provider,
)
from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID


@pytest.fixture(autouse=True)
def _refuse_llm_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Scripted or mocked providers only: any real HTTP call from these tests is a failure."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unit test attempted a real LLM network call")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)


KEY = "AIza-test-sentinel-not-a-real-key"

# These tests exercise the model path: the V5.0.3 deterministic router is off, so every
# request reaches the scripted provider, and the per-minute request limit is lifted.
MODEL_PATH = {
    "ai_intent_router_enabled": False,
    "ai_plan_requests_per_minute": 1_000,
    "ai_plan_requests_per_minute_network": 10_000,
}

ORIGIN = "https://home.example"
PLANS = f"/api/v1/homes/{HOME_ID}/plans"
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
PLAN_JSON = json.dumps(
    {
        "status": "plan",
        "intent": "act",
        "summary": "Tắt đèn phòng khách.",
        "steps": [{"device_id": "dev-living-light", "capability": "on_off", "value": False}],
    }
)
# The simulated living light starts off, so a reply that turns it off is already satisfied and
# is answered, not planned. Plan tests therefore ask for a change that is actually needed.
PLAN_ON_JSON = json.dumps(
    {
        "status": "plan",
        "intent": "act",
        "summary": "Bật đèn phòng khách.",
        "steps": [{"device_id": "dev-living-light", "capability": "on_off", "value": True}],
    }
)


class FakeResponse:
    def __init__(self, payload: Any) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def _answer(text: str) -> dict[str, Any]:
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}]}


def _http_error(code: int) -> urllib.error.HTTPError:
    # The body echoes the key on purpose: the provider must never pass it on.
    return urllib.error.HTTPError(
        "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent",
        code,
        "error",
        {},
        io.BytesIO(f'{{"error": "echo {KEY}"}}'.encode()),
    )


def _script(monkeypatch: pytest.MonkeyPatch, behaviour: Any) -> dict[str, Any]:
    """Replaces urlopen. ``behaviour`` is a payload to return or an exception to raise."""
    sent: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> FakeResponse:
        sent["url"] = request.full_url
        sent["headers"] = {k.lower(): v for k, v in request.header_items()}
        sent["body"] = request.data
        sent["timeout"] = timeout
        if isinstance(behaviour, BaseException):
            raise behaviour
        return FakeResponse(behaviour)

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", fake_urlopen)
    return sent


# ---- request shape ----------------------------------------------------------------------------


def test_request_sends_the_key_in_a_header_and_asks_for_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _script(monkeypatch, _answer(PLAN_JSON))
    provider = GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0)

    assert provider.complete("system rules", "household and request") == PLAN_JSON

    assert sent["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    assert sent["headers"]["x-goog-api-key"] == KEY
    assert sent["timeout"] == 8.0
    body = json.loads(sent["body"])
    assert body["systemInstruction"] == {"parts": [{"text": "system rules"}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "household and request"}]}]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    # The key travels only in the header.
    assert KEY not in sent["url"]
    assert KEY.encode() not in sent["body"]


def test_answer_text_skips_thought_summaries(monkeypatch: pytest.MonkeyPatch) -> None:
    reply = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"thought": True, "text": "internal reasoning"},
                        {"text": PLAN_JSON},
                    ]
                }
            }
        ]
    }
    _script(monkeypatch, reply)
    assert GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u") == PLAN_JSON


# ---- failures are reduced to safe reasons ------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (401, "auth_failed"),
        (403, "auth_failed"),
        (429, "rate_limited"),
        (404, "model_unavailable"),
        (400, "rejected"),
        (500, "unavailable"),
        (503, "unavailable"),
    ],
)
def test_http_errors_map_to_a_safe_reason_without_the_body_or_key(
    monkeypatch: pytest.MonkeyPatch, status: int, reason: str
) -> None:
    _script(monkeypatch, _http_error(status))
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u")
    assert failure.value.reason == reason
    assert KEY not in str(failure.value)
    assert "echo" not in str(failure.value)


def test_timeout_and_network_errors_are_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    _script(monkeypatch, urllib.error.URLError(f"timed out {KEY}"))
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u")
    assert failure.value.reason == "unreachable"
    assert KEY not in str(failure.value)


def test_a_socket_timeout_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    _script(monkeypatch, TimeoutError("read timed out"))
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u")
    assert failure.value.reason == "unreachable"


def test_a_body_that_is_not_json_is_an_invalid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenResponse(FakeResponse):
        def read(self) -> bytes:
            return b"<html>not json</html>"

    monkeypatch.setattr(
        "smarthome.agent.llm.urllib.request.urlopen",
        lambda request, timeout: BrokenResponse({}),
    )
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u")
    assert failure.value.reason == "invalid_response"


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"content": {"parts": []}}]},
        ["not", "an", "object"],
    ],
)
def test_replies_without_answer_text_are_empty_responses(
    monkeypatch: pytest.MonkeyPatch, reply: Any
) -> None:
    _script(monkeypatch, reply)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "gemini-3.5-flash-lite", 8.0).complete("s", "u")
    assert failure.value.reason == "empty_response"


# ---- configuration -----------------------------------------------------------------------------


def test_build_provider_selects_gemini_with_its_default_model() -> None:
    settings = Settings(_env_file=None, environment="test", llm_provider="gemini", llm_api_key=KEY)
    provider = build_provider(settings)
    assert isinstance(provider, GeminiProvider)
    assert provider.model == DEFAULT_MODELS["gemini"]


def test_an_explicit_model_overrides_the_default() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        llm_provider="gemini",
        llm_api_key=KEY,
        llm_model="gemini-2.5-pro",
    )
    provider = build_provider(settings)
    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-2.5-pro"


def test_anthropic_keeps_its_model_and_is_unchanged() -> None:
    settings = Settings(
        _env_file=None, environment="test", llm_provider="anthropic", llm_api_key="sk-x"
    )
    provider = build_provider(settings)
    assert isinstance(provider, AnthropicProvider)
    assert provider.model == "claude-haiku-5-5"


def test_no_key_or_no_provider_disables_live_planning() -> None:
    assert (
        build_provider(Settings(_env_file=None, environment="test", llm_provider="gemini")) is None
    )
    assert build_provider(Settings(_env_file=None, environment="test", llm_api_key=KEY)) is None


@pytest.mark.parametrize("model", ["../models/x", "gemini 2.5", "a" * 65, "gemini?x=1"])
def test_a_model_id_that_is_not_a_plain_identifier_is_refused(model: str) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="test", llm_provider="gemini", llm_model=model)


# ---- the planning endpoint with Gemini over mocked HTTP ---------------------------------------


@pytest.fixture
def gemini_client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        **MODEL_PATH,
        allowed_origins=(ORIGIN,),
        llm_provider="gemini",
        llm_api_key=KEY,
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as client:
        yield client


def test_planning_endpoint_returns_a_checked_plan_from_a_gemini_reply(
    gemini_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _script(monkeypatch, _answer(PLAN_ON_JSON))
    resp = gemini_client.post(PLANS, json={"message": "Bật đèn phòng khách."}, headers=MEMBER)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ready"
    assert body["provider"] == "gemini"
    assert body["can_run"] is True
    assert body["steps"][0]["device_id"] == "dev-living-light"
    assert KEY not in resp.text


def test_rate_limit_is_reported_as_unavailable_without_leaking_details(
    gemini_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _script(monkeypatch, _http_error(429))
    resp = gemini_client.post(PLANS, json={"message": "Tắt đèn phòng khách."}, headers=MEMBER)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "llm_unavailable"
    assert body["can_run"] is False
    assert body["digest"] is None
    assert KEY not in resp.text
    assert "echo" not in resp.text
