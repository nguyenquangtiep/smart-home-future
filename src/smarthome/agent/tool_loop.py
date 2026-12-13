"""Bounded tool-calling loop for one planning request (Phase 6A).

The loop asks the provider for a turn, runs the read tools the model requested (validated first),
returns the results,
and stops with one of three outcomes:

- ``proposal``: the model called ``propose_plan`` with arguments that follow the plan schema. The
caller checks it with
  the existing rules (``check_proposal``) and governance. Nothing has been executed.
- ``text``: the model replied with text and no tool call. The caller parses it exactly as before.
- ``failed``: a limit, a provider error or a malformed turn ended the loop. No plan is produced, so
nothing can run.

Limits: iterations, tool calls, wall-clock time and total tokens. A repeated identical call (same
name and arguments)
is refused on its third occurrence, so a model that does not progress is stopped. Each limit fails
closed.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from smarthome.agent.llm import LlmError
from smarthome.agent.tool_contract import (
    LOOP_EMPTY_RESPONSE,
    LOOP_ITERATION_LIMIT,
    LOOP_MALFORMED_TURN,
    LOOP_REPEATED_CALL,
    LOOP_TIME_LIMIT,
    LOOP_TOKEN_LIMIT,
    LOOP_TOOL_LIMIT,
    AssistantTurn,
    ModelTurn,
    ToolCall,
    ToolCallingProvider,
    ToolResult,
    ToolResults,
    TranscriptItem,
    UserMessage,
)
from smarthome.agent.tool_registry import (
    DECLARE_INTENT,
    PROPOSE_TOOL,
    ToolContext,
    ToolRegistry,
    validate_arguments,
)
from smarthome.core.config import Settings
from smarthome.core.logging import get_logger

logger = get_logger(__name__)

# A call with the same name and arguments may repeat twice; the third identical call stops the loop.
REPEAT_LIMIT = 2
# Errors that mean the provider broke the contract. Quota and size refusals are not listed:
# they must reach the route, which answers them with the existing HTTP errors.
MALFORMED_TURN_ERRORS = (TypeError, ValueError, KeyError, IndexError, AttributeError)


@dataclass(frozen=True)
class ToolLoopLimits:
    max_iterations: int = 4
    max_tool_calls: int = 6
    max_seconds: float = 20.0
    max_total_tokens: int = 20_000

    @classmethod
    def from_settings(cls, settings: Settings) -> "ToolLoopLimits":
        return cls(
            max_iterations=settings.ai_tool_max_iterations,
            max_tool_calls=settings.ai_tool_max_calls,
            max_seconds=settings.ai_tool_timeout_s,
            max_total_tokens=settings.ai_tool_max_total_tokens,
        )


@dataclass(frozen=True)
class LoopOutcome:
    status: Literal["proposal", "text", "failed"]
    proposal_json: str | None = None
    text: str | None = None
    failure: str | None = None
    iterations: int = 0
    tool_names: tuple[str, ...] = ()
    input_tokens: int | None = None
    output_tokens: int | None = None
    model_version: str | None = None
    refused_calls: int = 0
    intent_frame: dict[str, Any] | None = None


@dataclass
class _Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    model_version: str | None = None
    total: int = 0

    def add(self, turn: ModelTurn) -> None:
        for value in (turn.input_tokens, turn.output_tokens):
            if value is not None:
                self.total += value
        if turn.input_tokens is not None:
            self.input_tokens = (self.input_tokens or 0) + turn.input_tokens
        if turn.output_tokens is not None:
            self.output_tokens = (self.output_tokens or 0) + turn.output_tokens
        if turn.model_version is not None:
            self.model_version = turn.model_version


def _fingerprint(call: ToolCall) -> str:
    return json.dumps(
        {"name": call.name, "arguments": dict(call.arguments)}, sort_keys=True, ensure_ascii=False
    )


def run_tool_loop(
    provider: ToolCallingProvider,
    system: str,
    user_message: str,
    registry: ToolRegistry,
    context: ToolContext,
    limits: ToolLoopLimits,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> LoopOutcome:
    """Runs the bounded loop. A model or tool problem is reported in the outcome, never raised."""
    started = clock()
    transcript: list[TranscriptItem] = [UserMessage(user_message)]
    specs = registry.specs()
    usage = _Usage()
    tool_names: list[str] = []
    seen: dict[str, int] = {}
    intent_frame: dict[str, Any] | None = None
    tool_calls = 0
    refused = 0

    def failed(code: str, iterations: int) -> LoopOutcome:
        logger.info(
            "AGENT_LOOP_ENDED outcome=failed failure=%s iterations=%d tool_calls=%d refused=%d "
            "latency_ms=%d",
            code,
            iterations,
            tool_calls,
            refused,
            int((clock() - started) * 1000),
        )
        return LoopOutcome(
            status="failed",
            failure=code,
            iterations=iterations,
            tool_names=tuple(tool_names),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            model_version=usage.model_version,
            refused_calls=refused,
        )

    for iteration in range(1, limits.max_iterations + 1):
        if clock() - started > limits.max_seconds:
            return failed(LOOP_TIME_LIMIT, iteration - 1)
        if usage.total >= limits.max_total_tokens:
            return failed(LOOP_TOKEN_LIMIT, iteration - 1)
        try:
            turn = provider.complete_turn(system, transcript, specs)
        except LlmError as failure:
            return failed(failure.reason, iteration)
        except MALFORMED_TURN_ERRORS:
            return failed(LOOP_MALFORMED_TURN, iteration)
        usage.add(turn)
        if not turn.tool_calls:
            if turn.text and turn.text.strip():
                logger.info(
                    "AGENT_LOOP_ENDED outcome=text iterations=%d tool_calls=%d latency_ms=%d",
                    iteration,
                    tool_calls,
                    int((clock() - started) * 1000),
                )
                return LoopOutcome(
                    status="text",
                    intent_frame=intent_frame,
                    text=turn.text,
                    iterations=iteration,
                    tool_names=tuple(tool_names),
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    model_version=usage.model_version,
                    refused_calls=refused,
                )
            return failed(LOOP_EMPTY_RESPONSE, iteration)

        if tool_calls + len(turn.tool_calls) > limits.max_tool_calls:
            return failed(LOOP_TOOL_LIMIT, iteration)

        results: list[ToolResult] = []
        for call in turn.tool_calls:
            tool_calls += 1
            tool_names.append(call.name)
            if call.name == PROPOSE_TOOL:
                problems = validate_arguments(_propose_schema(registry), call.arguments)
                if not problems:
                    logger.info(
                        "AGENT_LOOP_ENDED outcome=proposal iterations=%d tool_calls=%d "
                        "latency_ms=%d",
                        iteration,
                        tool_calls,
                        int((clock() - started) * 1000),
                    )
                    return LoopOutcome(
                        status="proposal",
                        intent_frame=intent_frame,
                        proposal_json=json.dumps(dict(call.arguments), ensure_ascii=False),
                        iterations=iteration,
                        tool_names=tuple(tool_names),
                        input_tokens=usage.input_tokens,
                        output_tokens=usage.output_tokens,
                        model_version=usage.model_version,
                        refused_calls=refused,
                    )
                results.append(
                    ToolResult(
                        call_id=call.call_id, name=call.name, ok=False, error="invalid_arguments"
                    )
                )
                continue
            key = _fingerprint(call)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > REPEAT_LIMIT:
                return failed(LOOP_REPEATED_CALL, iteration)
            result = registry.invoke(call, context)
            if call.name == DECLARE_INTENT and result.ok:
                intent_frame = dict(call.arguments)
            results.append(result)
        transcript.append(AssistantTurn(turn))
        transcript.append(ToolResults(tuple(results)))
        refused += sum(1 for result in results if not result.ok)

    return failed(LOOP_ITERATION_LIMIT, limits.max_iterations)


def _propose_schema(registry: ToolRegistry) -> dict[str, Any]:
    for spec in registry.specs():
        if spec.name == PROPOSE_TOOL:
            # The registry stores the JSON Schema already (lowercase, integer limits).
            return dict(spec.parameters)
    raise LookupError(PROPOSE_TOOL)
