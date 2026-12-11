"""LLM provider interface (P0-15A) and the concrete providers: Anthropic (P0-15A) and Google Gemini
(P0-15D). Both use only the standard library.

A provider only turns a prompt into text. It never sees devices, never executes anything, and its
output is untrusted until ``smarthome.agent.planner`` validates it. Errors are reduced to
``LlmError`` without the key, the prompt or the raw response, so logs and responses stay clean.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from smarthome.agent.response_schema import proposal_response_schema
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

    def __init__(
        self, message: str, reason: str = "unavailable", detail: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.reason = reason
        # Safe diagnostics for operators and the local evaluation report. Never the key, headers,
        # the request body or household data. Only HTTP status, the provider status name and a
        # short, scrubbed message excerpt.
        self.detail: dict[str, Any] = detail or {}


@dataclass(frozen=True)
class Completion:
    """The text of one reply and the token counts the provider reported (None when not reported).

    Token counts are metadata for traceability. They are never estimated from the text.
    """

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    # The model version the provider reports for this reply (None when not reported).
    model_version: str | None = None


class LlmProvider(Protocol):
    name: str
    model: str
    # True for a live provider: its plans must carry intent act or agree. Test doubles and the
    # scripted evaluation omit it (read with getattr, default False), so historical fixtures keep
    # their meaning and no intent is ever inferred for a live provider.
    requires_intent: bool

    def complete(self, system: str, user: str) -> str: ...

    def complete_detailed(self, system: str, user: str) -> Completion: ...


class AnthropicProvider:
    """Calls the Anthropic Messages API with the standard library (no extra dependency)."""

    name = "anthropic"
    # A live provider's plan must state its intent (see ``smarthome.agent.plan.Intent``).
    requires_intent = True

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout_s = timeout_s

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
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
        usage = payload.get("usage") if isinstance(payload, dict) else None
        return Completion(
            text=text,
            input_tokens=_count(usage, "input_tokens"),
            output_tokens=_count(usage, "output_tokens"),
        )


class GeminiProvider:
    """Calls the Gemini API ``generateContent``. The key goes in a header, never in the URL."""

    name = "gemini"
    requires_intent = True

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_s: float,
        response_schema: Mapping[str, Any] | None = None,
        structured_output: bool = True,
    ) -> None:
        """``structured_output=False`` sends JSON mode only (no responseSchema). A custom
        ``response_schema`` replaces the proposal schema; only the diagnostic probes use that."""
        self._api_key = api_key
        self.model = model
        self._timeout_s = timeout_s
        self._structured = structured_output
        self._schema: Mapping[str, Any] | None = (
            (response_schema or proposal_response_schema()) if structured_output else None
        )

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                # Structured output: the provider must return one JSON object of the proposal shape.
                # The backend still validates every reply with Pydantic.
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "maxOutputTokens": MAX_OUTPUT_TOKENS,
                    **({"responseSchema": self._schema} if self._schema is not None else {}),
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
            # HTTPError is a URLError: check the status first.
            raise _gemini_http_error(
                failure.code, failure, self._api_key, self._structured
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as failure:
            kind = type(failure).__name__
            raise LlmError(
                "provider request failed",
                "unreachable",
                {"error_kind": kind, "structured_output": self._structured},
            ) from None
        except ValueError:
            raise LlmError("provider returned invalid data", "invalid_response") from None
        text = _gemini_text(payload)
        if not text:
            raise LlmError("provider returned no text", "empty_response")
        usage = payload.get("usageMetadata") if isinstance(payload, dict) else None
        version = payload.get("modelVersion") if isinstance(payload, dict) else None
        return Completion(
            text=text,
            input_tokens=_count(usage, "promptTokenCount"),
            output_tokens=_count(usage, "candidatesTokenCount"),
            model_version=version if isinstance(version, str) and len(version) <= 64 else None,
        )


def _count(usage: Any, key: str) -> int | None:
    """A non-negative token count from a provider usage object, or None when absent or odd."""
    value = usage.get(key) if isinstance(usage, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


_ERROR_BODY_LIMIT = 4096
_EXCERPT_LIMIT = 160


def _safe_excerpt(text: str, key: str) -> str:
    """A short, single-line excerpt of a provider message with the API key removed."""
    cleaned = text.replace(key, "[redacted]") if key else text
    return " ".join(cleaned.split())[:_EXCERPT_LIMIT]


def _provider_error_fields(failure: urllib.error.HTTPError, key: str) -> tuple[str, str]:
    """(provider status name, message excerpt) from a Gemini error body, or empty strings.

    Reads at most a few kilobytes and keeps only ``error.status`` and ``error.message``."""
    try:
        raw = failure.read(_ERROR_BODY_LIMIT)
        error = json.loads(raw.decode("utf-8", "replace")).get("error")
    except (OSError, ValueError, AttributeError):
        return "", ""
    if not isinstance(error, dict):
        return "", ""
    status = error.get("status")
    message = error.get("message")
    name = status[:40] if isinstance(status, str) else ""
    excerpt = _safe_excerpt(message, key) if isinstance(message, str) else ""
    return name, excerpt


def _gemini_http_error(
    status: int, failure: urllib.error.HTTPError, key: str, structured_output: bool
) -> LlmError:
    provider_status, excerpt = _provider_error_fields(failure, key)
    detail: dict[str, Any] = {
        "http_status": status,
        "provider_status": provider_status,
        "message_excerpt": excerpt,
        "structured_output": structured_output,
    }
    if status in (401, 403):
        return LlmError("provider rejected the API key", "auth_failed", detail)
    if status == 429:
        return LlmError("provider rate limit reached", "rate_limited", detail)
    if status == 404:
        return LlmError("model not found or not available to this key", "model_unavailable", detail)
    if status == 400:
        return LlmError("provider rejected the request", "rejected", detail)
    return LlmError("provider unavailable", "unavailable", detail)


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
