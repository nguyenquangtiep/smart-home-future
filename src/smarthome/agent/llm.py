"""LLM provider interface (P0-15A) and the one concrete provider.

A provider only turns a prompt into text. It never sees devices, never executes anything, and its
output is untrusted until ``smarthome.agent.planner`` validates it. Errors are reduced to
``LlmError`` without the key, the prompt or the raw response, so logs and responses stay clean.
"""

import json
import urllib.error
import urllib.request
from typing import Protocol

from smarthome.core.config import Settings

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
MAX_OUTPUT_TOKENS = 1024


class LlmError(Exception):
    """The provider could not return text. The message is safe to show and to log."""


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


def build_provider(settings: Settings) -> LlmProvider | None:
    """The configured provider, or None when live planning is disabled or has no key."""
    if settings.llm_provider == "anthropic" and settings.llm_api_key is not None:
        return AnthropicProvider(
            settings.llm_api_key.get_secret_value(), settings.llm_model, settings.llm_timeout_s
        )
    return None
