"""Structured user intent (Phase 6B, ADR 0015).

An ``IntentFrame`` is what the model declares about a request: its kind, its basis (named or
inferred), the scope of devices it concerns, state conditions and exclusions. It is data for the
server to check. It is never a command and never evidence. Confidence the model declares about
itself is kept only as a label and changes no decision.
"""

import json
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import DeviceType

MAX_SCOPE_ITEMS = 8
MAX_GOAL_CHARS = 120
MAX_CLARIFICATION_CHARS = 200
MAX_CLAUSES = 6  # ADR 0015, 13.2: a request may hold several clauses, each with its own scope


class RequestKind(StrEnum):
    COMMAND = "command"  # asks for a device change
    QUERY = "query"  # asks for information; never changes a device
    ADVICE = "advice"  # asks for a suggestion; never changes a device
    UNSUPPORTED = "unsupported"  # asks for something the home cannot do
    UNCLEAR = "unclear"  # the request cannot be grounded; a question is needed


class Basis(StrEnum):
    EXPLICIT = "explicit"  # the person names the devices (the server verifies the names)
    INFERRED = "inferred"  # the goal implies the devices; nobody named them


class StateCondition(StrEnum):
    ANY = "any"
    ON = "on"  # the on/off state is confirmed on
    OFF = "off"  # the on/off state is confirmed off


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_ids: list[str] = Field(default_factory=list, max_length=MAX_SCOPE_ITEMS)
    floor_ids: list[str] = Field(default_factory=list, max_length=4)
    device_types: list[DeviceType] = Field(default_factory=list, max_length=MAX_SCOPE_ITEMS)
    capability: CapabilityKind | None = None
    state: StateCondition = StateCondition.ANY
    exclude_device_ids: list[str] = Field(default_factory=list, max_length=16)
    exclude_room_ids: list[str] = Field(default_factory=list, max_length=MAX_SCOPE_ITEMS)


class Clause(BaseModel):
    """One part of a request with its own goal and scope (ADR 0015, 13.2).

    A clause's scope replaces the request-wide scope for that part. Request-wide exclusions still
    apply to every clause, so an exclusion stated once is never lost.
    """

    model_config = ConfigDict(extra="forbid")

    goal: str = Field(default="", max_length=MAX_GOAL_CHARS)
    scope: Scope = Field(default_factory=Scope)
    # The wanted state of this clause, as a JSON literal ("false", "0", "25", "unlocked"). Empty
    # when the clause names no action. It tells a device already in that state from one the plan
    # silently dropped (ADR 0015, sections 13.2 and 14.6). See ``clause_wanted_value``.
    value: str | None = Field(default=None, max_length=32)


def clause_wanted_value(text: str | None) -> bool | float | str | None:
    """The wanted state a clause's JSON literal names. Plain words stay text ("unlocked")."""
    if text is None or not text.strip():
        return None
    try:
        parsed = json.loads(text)
    except ValueError:
        return text.strip()
    if isinstance(parsed, bool):
        return parsed
    if isinstance(parsed, int | float):
        return float(parsed)
    if isinstance(parsed, str):
        return parsed
    return None


class IntentFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_kind: RequestKind
    basis: Basis = Basis.INFERRED
    goal: str = Field(default="", max_length=MAX_GOAL_CHARS)
    scope: Scope = Field(default_factory=Scope)
    conditional: bool = False
    # Self-declared by the model. Recorded for review; it never decides anything.
    self_reported_uncertainty: Literal["none", "low", "high"] = "none"
    clarification: str | None = Field(default=None, max_length=MAX_CLARIFICATION_CHARS)
    # Empty for a single-scope request. When set, each clause is resolved and covered separately.
    clauses: list[Clause] = Field(default_factory=list, max_length=MAX_CLAUSES)
