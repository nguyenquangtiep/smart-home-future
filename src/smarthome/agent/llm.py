"""LLM provider interface (P0-15A) and the concrete providers: Anthropic (P0-15A) and Google Gemini
(P0-15D). Both use only the standard library.

A provider only turns a prompt into text. It never sees devices, never executes anything, and its
output is untrusted until ``smarthome.agent.planner`` validates it. Errors are reduced to
``LlmError`` without the key, the prompt or the raw response, so logs and responses stay clean.
"""

import json
import urllib.error
import urllib.request
from typing import Any, Protocol

from smarthome.core.config import Settings

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_OUTPUT_TOKENS = 1024
# Used when LLM_MODEL is not set. Model availability and free-tier eligibility change over time:
# confirm them in Google AI Studio before relying on them (see docs/06_ai_engineering).
DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-haiku-5-5",
    "gemini": "gemini-3.5-flash-lite",
}


class LlmError(Exception):
    """The provider could not return text. The message and reason are safe to show and to log.

    ``reason`` is a short code for operators (for example ``rate_limited``). It never contains the
    key, the prompt or the provider's response body.
    """

    def __init__(self, message: str, reason: str = "unavailable") -> None:
        super().__init__(message)
        self.reason = reason


class LlmProvider(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str) -> str: ...


class AnthropicProvider:
    """Calls the Anthropic Messages API with the standard library (no extra dependency)."""

    name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout_s = timeout_s

    def complete(self, system: str, user: str) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            ANTHROPIC_URL,
            data=body,
            method="POST",
            headers={
                "content-type": "application/json",
                "x-api-key": self._api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                payload = json.load(response)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            # from None: the original exception may carry request details.
            raise LlmError("provider request failed") from None
        text = "".join(
            block.get("text", "")
            for block in payload.get("content", [])
            if isinstance(block, dict) and block.get("type") == "text"
        )
        if not text:
            raise LlmError("provider returned no text")
        return text


class GeminiProvider:
    """Calls the Gemini API ``generateContent``. The key goes in a header, never in the URL."""

    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout_s = timeout_s

    def complete(self, system: str, user: str) -> str:
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                # JSON mode: the reply must be one JSON object, which the planner then validates.
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "maxOutputTokens": MAX_OUTPUT_TOKENS,
                },
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{GEMINI_BASE_URL}/{self.model}:generateContent",
            data=body,
            method="POST",
            headers={"content-type": "application/json", "x-goog-api-key": self._api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as failure:
            # HTTPError is a URLError: check the status first. The body is not read or logged.
            raise _gemini_http_error(failure.code) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise LlmError("provider request failed", "unreachable") from None
        except ValueError:
            raise LlmError("provider returned invalid data", "invalid_response") from None
        text = _gemini_text(payload)
        if not text:
            raise LlmError("provider returned no text", "empty_response")
        return text


def _gemini_http_error(status: int) -> LlmError:
    if status in (401, 403):
        return LlmError("provider rejected the API key", "auth_failed")
    if status == 429:
        return LlmError("provider rate limit reached", "rate_limited")
    if status == 404:
        return LlmError("model not found or not available to this key", "model_unavailable")
    if status == 400:
        return LlmError("provider rejected the request", "rejected")
    return LlmError("provider unavailable", "unavailable")


def _gemini_text(payload: Any) -> str:
    """Joins the answer text of the first candidate. Thought summaries are not answer text."""
    if not isinstance(payload, dict):
        return ""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        return ""
    content = candidates[0].get("content")
    parts = content.get("parts", []) if isinstance(content, dict) else []
    return "".join(
        part.get("text", "") for part in parts if isinstance(part, dict) and not part.get("thought")
    )


def build_provider(settings: Settings) -> LlmProvider | None:
    """The configured provider, or None when live planning is disabled or has no key."""
    if settings.llm_api_key is None or settings.llm_provider == "none":
        return None
    key = settings.llm_api_key.get_secret_value()
    model = settings.llm_model or DEFAULT_MODELS[settings.llm_provider]
    if settings.llm_provider == "anthropic":
        return AnthropicProvider(key, model, settings.llm_timeout_s)
    return GeminiProvider(key, model, settings.llm_timeout_s)
