"""Provider response schema for the model's proposal (V6 structured output).

The schema is derived from the same enums and limits that the backend validates with Pydantic
(``plan.py``, ``domain/capabilities.py``), so the two cannot drift apart silently. It only asks the
provider to shape its reply. It does not replace validation: every reply is still checked by
``Proposal.model_validate_json`` before anything is planned.

The dialect is the Gemini ``responseSchema`` subset (OpenAPI 3.0 style, upper-case type names).
It has no ``additionalProperties`` and no string length limits, so those stay in Pydantic.
"""

from __future__ import annotations

from typing import Any

from smarthome.agent.plan import MAX_QUESTIONS, MAX_STEPS, Intent, ProposalStatus
from smarthome.domain.capabilities import CapabilityKind

_STRING: dict[str, Any] = {"type": "STRING"}


def _value_schema() -> dict[str, Any]:
    # CommandValue is bool | float | str. The provider must pick one of the three JSON types.
    return {"anyOf": [{"type": "BOOLEAN"}, {"type": "NUMBER"}, {"type": "STRING"}]}


def _step_schema() -> dict[str, Any]:
    return {
        "type": "OBJECT",
        "properties": {
            "device_id": _STRING,
            "capability": {
                "type": "STRING",
                "enum": [kind.value for kind in CapabilityKind],
            },
            "value": _value_schema(),
            "relative": {
                "type": "OBJECT",
                "properties": {
                    "operation": {"type": "STRING", "enum": ["increase", "decrease"]},
                    "delta": {"type": "NUMBER"},
                    "unit": _STRING,
                },
                "required": ["operation", "delta"],
            },
            "why": _STRING,
        },
        "required": ["device_id", "capability"],
    }


def proposal_response_schema() -> dict[str, Any]:
    """The schema sent as ``generationConfig.responseSchema``. ``status`` is always one string.

    All four fields are required, so the provider always writes ``steps`` and ``questions``
    (possibly as empty lists). A missing list is then never read as an empty plan."""
    return {
        "type": "OBJECT",
        "properties": {
            "status": {
                "type": "STRING",
                "enum": [status.value for status in ProposalStatus],
                "description": "One string: the kind of reply. Never an object.",
            },
            "intent": {
                "type": "STRING",
                "enum": [intent.value for intent in Intent],
                "description": "What the latest request asks for. One string.",
            },
            "summary": {
                "type": "STRING",
                "description": "Natural, concise Vietnamese for the person.",
            },
            "steps": {
                "type": "ARRAY",
                "items": _step_schema(),
                "maxItems": str(MAX_STEPS),
            },
            "corrects": {
                "type": "ARRAY",
                "description": "Steps of the offered plan that the latest request corrects. "
                "Empty unless it corrects one.",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "device_id": _STRING,
                        "capability": {
                            "type": "STRING",
                            "enum": [kind.value for kind in CapabilityKind],
                        },
                    },
                    "required": ["device_id", "capability"],
                },
                "maxItems": str(MAX_STEPS),
            },
            "replaces_pending": {
                "type": "BOOLEAN",
                "description": "True only when the latest request corrects the offered plan.",
            },
            "questions": {
                "type": "ARRAY",
                "items": _STRING,
                "maxItems": str(MAX_QUESTIONS),
            },
        },
        "required": ["status", "intent", "summary", "steps", "questions"],
    }


def minimal_probe_schema() -> dict[str, Any]:
    """Probe B only: the smallest schema that keeps the enum-string status and one string field.

    It has no arrays, no unions and no maxItems, so a failure with this schema would point at the
    basic schema mechanism rather than at the proposal's extra constructs."""
    return {
        "type": "OBJECT",
        "properties": {
            "status": {"type": "STRING", "enum": [status.value for status in ProposalStatus]},
            "summary": _STRING,
        },
        "required": ["status", "summary"],
    }
