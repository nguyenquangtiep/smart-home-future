"""LLM provider interface (P0-15A) and the concrete providers: Anthropic (P0-15A) and Google Gemini
(P0-15D). Both use only the standard library.

A provider only turns a prompt into text. It never sees devices, never executes anything, and its
output is untrusted until ``smarthome.agent.planner`` validates it. Errors are reduced to
``LlmError`` without the key, the prompt or the raw response, so logs and responses stay clean.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from smarthome.agent.response_schema import proposal_response_schema
from smarthome.agent.tool_contract import (
    AssistantTurn,
    ModelTurn,
    ToolCall,
    ToolResults,
    ToolSpec,
    TranscriptItem,
    UserMessage,
)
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
    supports_tools = True

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout_s = timeout_s

    def complete_turn(
        self, system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
    ) -> ModelTurn:
        body = anthropic_turn_request(self.model, system, transcript, tools)
        payload = _post_json(
            ANTHROPIC_URL,
            body,
            {
                "content-type": "application/json",
                "x-api-key": self._api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
            self._timeout_s,
            self._api_key,
        )
        return anthropic_parse_turn(payload)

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
    supports_tools = True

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

    def complete_turn(
        self, system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
    ) -> ModelTurn:
        body = gemini_turn_request(system, transcript, tools)
        payload = _post_json(
            f"{GEMINI_BASE_URL}/{self.model}:generateContent",
            body,
            {"content-type": "application/json", "x-goog-api-key": self._api_key},
            self._timeout_s,
            self._api_key,
            gemini_errors=True,
        )
        return gemini_parse_turn(payload)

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


# --- Tool calling (Phase 6A): provider wire formats. Pure request and parse functions, tested
# without a network. ---


def _result_body(result: Any) -> dict[str, Any]:
    """The JSON the model reads for one tool result: the payload, or a fixed error code."""
    if result.ok:
        return {"ok": True, "result": dict(result.payload)}
    return {"ok": False, "error": result.error}


def _arguments(value: Any) -> dict[str, Any]:
    """Arguments as a dict. A non-object is marked, so the registry rejects it unrun."""
    return dict(value) if isinstance(value, dict) else {"__invalid_arguments__": True}


def anthropic_turn_request(
    model: str, system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = []
    for item in transcript:
        if isinstance(item, UserMessage):
            messages.append({"role": "user", "content": item.text})
        elif isinstance(item, AssistantTurn):
            content: list[dict[str, Any]] = []
            if item.turn.text:
                content.append({"type": "text", "text": item.turn.text})
            for call in item.turn.tool_calls:
                content.append(
                    {
                        "type": "tool_use",
                        "id": call.call_id,
                        "name": call.name,
                        "input": dict(call.arguments),
                    }
                )
            messages.append({"role": "assistant", "content": content})
        elif isinstance(item, ToolResults):
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": result.call_id,
                            "content": json.dumps(_result_body(result), ensure_ascii=False),
                            "is_error": not result.ok,
                        }
                        for result in item.results
                    ],
                }
            )
    return {
        "model": model,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "system": system,
        "messages": messages,
        "tools": [
            {
                "name": spec.name,
                "description": spec.description,
                "input_schema": dict(spec.parameters),
            }
            for spec in tools
        ],
    }


def anthropic_parse_turn(payload: Any) -> ModelTurn:
    if not isinstance(payload, dict):
        raise LlmError("provider returned invalid data", "invalid_response")
    blocks = payload.get("content")
    if not isinstance(blocks, list):
        raise LlmError("provider returned invalid data", "invalid_response")
    text_parts: list[str] = []
    calls: list[ToolCall] = []
    for index, block in enumerate(blocks):
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            text_parts.append(block["text"])
        elif block.get("type") == "tool_use" and isinstance(block.get("name"), str):
            call_id = block.get("id") if isinstance(block.get("id"), str) else f"call-{index}"
            calls.append(
                ToolCall(
                    call_id=call_id[:64],
                    name=block["name"][:64],
                    arguments=_arguments(block.get("input")),
                )
            )
    usage = payload.get("usage")
    version = payload.get("model")
    return ModelTurn(
        text="".join(text_parts) or None,
        tool_calls=tuple(calls),
        input_tokens=_count(usage, "input_tokens"),
        output_tokens=_count(usage, "output_tokens"),
        model_version=version if isinstance(version, str) and len(version) <= 64 else None,
    )


def _gemini_schema(node: Any) -> Any:
    """JSON Schema as the Gemini OpenAPI subset: upper-case type names."""
    if isinstance(node, dict):
        return {
            k: (v.upper() if k == "type" and isinstance(v, str) else _gemini_schema(v))
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [_gemini_schema(item) for item in node]
    return node


def gemini_turn_request(
    system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
) -> dict[str, Any]:
    contents: list[dict[str, Any]] = []
    for item in transcript:
        if isinstance(item, UserMessage):
            contents.append({"role": "user", "parts": [{"text": item.text}]})
        elif isinstance(item, AssistantTurn):
            parts: list[dict[str, Any]] = []
            if item.turn.text:
                parts.append({"text": item.turn.text})
            for call in item.turn.tool_calls:
                parts.append({"functionCall": {"name": call.name, "args": dict(call.arguments)}})
            contents.append({"role": "model", "parts": parts})
        elif isinstance(item, ToolResults):
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {
                            "functionResponse": {
                                "name": result.name,
                                "response": _result_body(result),
                            }
                        }
                        for result in item.results
                    ],
                }
            )
    body: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS},
    }
    if tools:
        body["tools"] = [
            {
                "functionDeclarations": [
                    {
                        "name": spec.name,
                        "description": spec.description,
                        "parameters": _gemini_schema(dict(spec.parameters)),
                    }
                    for spec in tools
                ]
            }
        ]
    return body


def gemini_parse_turn(payload: Any) -> ModelTurn:
    if not isinstance(payload, dict):
        raise LlmError("provider returned invalid data", "invalid_response")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise LlmError("provider returned no candidate", "empty_response")
    content = candidates[0].get("content")
    parts = content.get("parts", []) if isinstance(content, dict) else []
    text_parts: list[str] = []
    calls: list[ToolCall] = []
    for index, part in enumerate(parts if isinstance(parts, list) else []):
        if not isinstance(part, dict) or part.get("thought"):
            continue
        if isinstance(part.get("text"), str):
            text_parts.append(part["text"])
        call = part.get("functionCall")
        if isinstance(call, dict) and isinstance(call.get("name"), str):
            # Gemini gives no call ids; the position in the reply pairs the call with its result.
            calls.append(
                ToolCall(
                    call_id=f"gemini-{index}",
                    name=call["name"][:64],
                    arguments=_arguments(call.get("args")),
                )
            )
    usage = payload.get("usageMetadata")
    version = payload.get("modelVersion")
    return ModelTurn(
        text="".join(text_parts) or None,
        tool_calls=tuple(calls),
        input_tokens=_count(usage, "promptTokenCount"),
        output_tokens=_count(usage, "candidatesTokenCount"),
        model_version=version if isinstance(version, str) and len(version) <= 64 else None,
    )


def _post_json(
    url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    timeout_s: float,
    key: str,
    *,
    gemini_errors: bool = False,
) -> Any:
    """POST a JSON body and return the decoded reply. Errors are reduced to LlmError with a fixed
    reason; the key,
    the body and the raw response never reach the message."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return json.load(response)
    except urllib.error.HTTPError as failure:
        if gemini_errors:
            raise _gemini_http_error(failure.code, failure, key, False) from None
        status = failure.code
        if status in (401, 403):
            raise LlmError(
                "provider rejected the API key", "auth_failed", {"http_status": status}
            ) from None
        if status == 429:
            raise LlmError(
                "provider rate limit reached", "rate_limited", {"http_status": status}
            ) from None
        if status == 404:
            raise LlmError(
                "model not found or not available", "model_unavailable", {"http_status": status}
            ) from None
        if status == 400:
            raise LlmError(
                "provider rejected the request", "rejected", {"http_status": status}
            ) from None
        raise LlmError("provider unavailable", "unavailable", {"http_status": status}) from None
    except TimeoutError:
        raise LlmError("provider timed out", "timeout") from None
    except (urllib.error.URLError, OSError) as failure:
        if isinstance(getattr(failure, "reason", None), TimeoutError):
            raise LlmError("provider timed out", "timeout") from None
        raise LlmError("provider request failed", "unreachable") from None
    except ValueError:
        raise LlmError("provider returned invalid data", "invalid_response") from None


def build_provider(settings: Settings) -> LlmProvider | None:
    """The configured provider, or None when live planning is disabled or has no key."""
    if settings.llm_api_key is None or settings.llm_provider == "none":
        return None
    key = settings.llm_api_key.get_secret_value()
    model = settings.llm_model or DEFAULT_MODELS[settings.llm_provider]
    if settings.llm_provider == "anthropic":
        return AnthropicProvider(key, model, settings.llm_timeout_s)
    return GeminiProvider(key, model, settings.llm_timeout_s)
