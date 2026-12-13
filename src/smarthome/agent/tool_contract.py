"""Provider-independent tool-calling contract (Phase 6A).

The core agent speaks only these types. A provider adapter (``agent/llm.py``) translates them to and
from its own
wire format, so no provider API shape leaks into the planner, the tool registry or the loop.

A tool here is a function the model may ask the server to run. The server resolves identity and home
scope itself;
the model supplies only arguments, and those are validated before anything runs
(``agent/tool_registry.py``). A tool
result is untrusted data for the model, never an instruction, and it never executes a device
command.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

# Failure codes the loop and the planner may report. Fixed values: they are logged and returned,
# never free text.
TOOL_UNKNOWN = "unknown_tool"
TOOL_INVALID_ARGUMENTS = "invalid_arguments"
TOOL_NOT_FOUND = "not_found"
TOOL_FAILED = "tool_failed"
TOOL_RESULT_TOO_LARGE = "result_too_large"

LOOP_ITERATION_LIMIT = "iteration_limit"
LOOP_TOOL_LIMIT = "tool_limit"
LOOP_TIME_LIMIT = "time_limit"
LOOP_TOKEN_LIMIT = "token_limit"
LOOP_REPEATED_CALL = "loop_detected"
LOOP_EMPTY_RESPONSE = "empty_response"
LOOP_MALFORMED_TURN = "malformed_turn"

OUTCOME_PROPOSAL: Literal["proposal"] = "proposal"
OUTCOME_TEXT: Literal["text"] = "text"
OUTCOME_FAILED: Literal["failed"] = "failed"


@dataclass(frozen=True)
class ToolSpec:
    """What the model is told about one tool: a name, a description and a JSON Schema for its
    arguments.
    """

    name: str
    description: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """One request from the model. ``call_id`` pairs the call with its result (generated when a
    provider gives none).
    """

    call_id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """The server's answer to one call. ``payload`` is JSON-compatible; ``ok`` False means ``error``
    holds a fixed code.
    """

    call_id: str
    name: str
    ok: bool
    payload: Mapping[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class ModelTurn:
    """One model reply: final text, or tool calls, plus the token counts the provider reported (None
    when absent).
    """

    text: str | None
    tool_calls: tuple[ToolCall, ...] = ()
    input_tokens: int | None = None
    output_tokens: int | None = None
    model_version: str | None = None


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class AssistantTurn:
    turn: ModelTurn


@dataclass(frozen=True)
class ToolResults:
    results: tuple[ToolResult, ...]


type TranscriptItem = UserMessage | AssistantTurn | ToolResults


class ToolCallingProvider(Protocol):
    """A provider that can run tool calls. The planner checks ``supports_tools`` first."""

    name: str
    model: str
    supports_tools: bool

    def complete_turn(
        self, system: str, transcript: Sequence[TranscriptItem], tools: Sequence[ToolSpec]
    ) -> ModelTurn: ...


def supports_tool_calling(provider: object | None) -> bool:
    """True only for a provider that declares tool calling and implements ``complete_turn``.

    A provider that does not declare it (for example the scripted test doubles) keeps the text path.
    Nothing is
    inferred from the provider's name."""
    return (
        provider is not None
        and getattr(provider, "supports_tools", False) is True
        and callable(getattr(provider, "complete_turn", None))
    )
