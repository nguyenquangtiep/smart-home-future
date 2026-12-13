"""AI interaction registry (G1): one traceable record per planning request, including failed ones.

A record says who asked (the actor's user ID, inside one household), when, which provider and
model answered, how the request ended, how long it took, the token counts the provider reported,
and how the deterministic checks judged the proposed steps. It links to the stored plan by
``plan_id``; approval, execution and commands stay in their own records and audit events.

It never stores the request text, the model's reply, the API key, device IDs or device names.
Fields the system did not observe are ``None`` (or the explicit ``UNKNOWN_POLICY_VERSION``); they
are never estimated or filled with a guess.
"""

import base64
import binascii
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, computed_field

from smarthome.agent.plan import PlanStatus

# Stored for records whose policy version cannot be established (all rows written before G2).
# New records carry ``control.policy.POLICY_VERSION``. Never fill this value in retroactively.
UNKNOWN_POLICY_VERSION = "unknown"
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
# Error codes the planner writes that are not a provider failure reason.
NO_PROVIDER_CODE = "provider_disabled"  # no provider configured, so none was called
INVALID_OUTPUT_CODE = "invalid_output"  # the provider answered, but not in the plan schema


class InteractionOutcome(StrEnum):
    """What a record shows happened, judged only from the fields the planner wrote.

    ``llm_unavailable`` alone does not say whether a provider was called: the planner uses it both
    when no provider is configured and when the call failed. The outcome is decided from the status
    together with ``error_code`` and ``provider``. A record whose fields do not match exactly one of
    the patterns the planner writes is ``unknown``; it is never guessed into another class.
    """

    PLANNED = "planned"  # ready or needs_confirmation: the provider answered with a usable plan
    POLICY_REJECTED = "policy_rejected"  # the provider answered; the policy denied a step
    NO_PLAN = "no_plan"  # the provider answered validly but proposed nothing (clarify, unsupported)
    INVALID_OUTPUT = "invalid_output"  # the provider answered, but not in the plan schema
    PROVIDER_FAILURE = "provider_failure"  # the provider was called and returned no answer
    AI_DISABLED = "ai_disabled"  # no provider configured, so none was called
    # V5.0.3: handled by the deterministic router. No provider was called, so these are never
    # provider attempts or provider failures.
    DETERMINISTIC = "deterministic"
    UNKNOWN = "unknown"  # not enough evidence to classify (for example older or partial records)


# Outcomes that prove a provider was called. Only these form the provider-rate denominator.
PROVIDER_ATTEMPT_OUTCOMES = frozenset(
    {
        InteractionOutcome.PLANNED,
        InteractionOutcome.POLICY_REJECTED,
        InteractionOutcome.NO_PLAN,
        InteractionOutcome.INVALID_OUTPUT,
        InteractionOutcome.PROVIDER_FAILURE,
    }
)
# Provider attempts that returned an answer, so a token report was possible.
ANSWERED_OUTCOMES = PROVIDER_ATTEMPT_OUTCOMES - {InteractionOutcome.PROVIDER_FAILURE}
# Codes the planner writes for outcomes that are not a provider failure reason.
_NON_PROVIDER_CODES = frozenset({NO_PROVIDER_CODE, INVALID_OUTPUT_CODE})
_ANSWERED = {
    PlanStatus.READY: InteractionOutcome.PLANNED,
    PlanStatus.NEEDS_CONFIRMATION: InteractionOutcome.PLANNED,
    PlanStatus.REJECTED: InteractionOutcome.POLICY_REJECTED,
    # C-6B-11: authorization and policy denials are both denials by policy for the audit.
    PlanStatus.AUTHORIZATION_DENIED: InteractionOutcome.POLICY_REJECTED,
    PlanStatus.POLICY_DENIED: InteractionOutcome.POLICY_REJECTED,
    PlanStatus.CLARIFY: InteractionOutcome.NO_PLAN,
    PlanStatus.UNSUPPORTED: InteractionOutcome.NO_PLAN,
    # A model answer turned into an advisory recommendation or a cancellation.
    PlanStatus.ADVISORY: InteractionOutcome.NO_PLAN,
    PlanStatus.CANCELLED: InteractionOutcome.NO_PLAN,
}


def classify_interaction(item: "AiInteraction") -> InteractionOutcome:
    """Classify one record from evidence. A provider label alone never proves a call was made."""
    status, code, provider = item.status, item.error_code, item.provider
    if item.route == "deterministic":
        # The router writes neither a provider nor a model nor token counts.
        if provider is None and item.model is None and item.input_tokens is None:
            return InteractionOutcome.DETERMINISTIC
        return InteractionOutcome.UNKNOWN
    if status is PlanStatus.LLM_UNAVAILABLE:
        if code == NO_PROVIDER_CODE and provider is None and item.model is None:
            return InteractionOutcome.AI_DISABLED
        # The planner writes a provider failure reason only after it called a configured provider.
        if provider is not None and code is not None and code not in _NON_PROVIDER_CODES:
            return InteractionOutcome.PROVIDER_FAILURE
        return InteractionOutcome.UNKNOWN
    if status is PlanStatus.INVALID_OUTPUT:
        if provider is not None and code == INVALID_OUTPUT_CODE:
            return InteractionOutcome.INVALID_OUTPUT
        return InteractionOutcome.UNKNOWN
    # A parsed answer from a configured provider: the planner writes no error code for these.
    if provider is not None and code is None and status in _ANSWERED:
        return _ANSWERED[status]
    return InteractionOutcome.UNKNOWN


class ValidationSummary(BaseModel):
    """Counts and fixed reason codes only. Which device a step touched is not recorded."""

    model_config = ConfigDict(frozen=True)

    proposed_steps: int = Field(default=0, ge=0)
    allowed: int = Field(default=0, ge=0)
    require_confirmation: int = Field(default=0, ge=0)
    denied: int = Field(default=0, ge=0)
    reason_codes: list[str] = Field(default_factory=list)


class AiInteraction(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    home_id: str
    actor_user_id: str
    created_at: datetime
    # The same rules as the database CHECK constraints in migration 0006, so the memory store
    # refuses exactly what the PostgreSQL store refuses.
    provider: Literal["anthropic", "gemini"] | None
    model: Annotated[str | None, Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")] = None
    status: PlanStatus
    # A safe, fixed code when the request failed: a provider failure reason or "invalid_output".
    error_code: Annotated[str | None, Field(pattern=r"^[a-z_]{1,40}$")] = None
    latency_ms: int = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    validation: ValidationSummary = ValidationSummary()
    policy_version: str = UNKNOWN_POLICY_VERSION
    # Set only when the plan was stored for approval; links to the approval and execution records.
    plan_id: str | None = None
    # V5.0.3 (migration 0008). None on records written before it: never filled in afterwards.
    route: Literal["deterministic", "llm"] | None = None
    # Fixed guardrail codes applied to the request, sorted. Never free text.
    # ADR 0018, D1-D2. The fingerprint is set only when the model path ran. The dataset
    # version is set only when a dataset applies. Both stay None for live requests and for
    # records written before migration 0014.
    prompt_fingerprint: Annotated[str | None, Field(pattern=r"^[0-9a-f]{16}$")] = None
    dataset_version: Annotated[str | None, Field(pattern=r"^[A-Za-z0-9._-]{1,32}$")] = None
    guardrail_codes: list[Annotated[str, Field(pattern=r"^[A-Z_]{1,40}$")]] = Field(
        default_factory=list, max_length=16
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def outcome(self) -> InteractionOutcome:
        """The one authoritative classification. Clients show it; they never re-derive it."""
        return classify_interaction(self)


class AiInteractionPage(BaseModel):
    items: list[AiInteraction]
    next_cursor: str | None


class InvalidCursorError(ValueError):
    """The pagination cursor was not one this server issued."""


def encode_cursor(created_at: datetime, interaction_id: str) -> str:
    raw = f"{created_at.isoformat()}|{interaction_id}".encode()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    """Reverse of ``encode_cursor``. Anything else raises ``InvalidCursorError``."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        stamp, _, interaction_id = raw.partition("|")
        created_at = datetime.fromisoformat(stamp)
    except (binascii.Error, UnicodeError, ValueError):
        raise InvalidCursorError("cursor is not valid") from None
    if not interaction_id or created_at.tzinfo is None:
        raise InvalidCursorError("cursor is not valid")
    return created_at, interaction_id


class InteractionStore(Protocol):
    """Persistence port. Memory and PostgreSQL stores implement it; every read is per household."""

    async def record(self, interaction: AiInteraction) -> None: ...

    async def attach_plan(self, home_id: str, interaction_id: str, plan_id: str) -> bool: ...

    async def get(self, home_id: str, interaction_id: str) -> AiInteraction | None: ...

    async def list_interactions(
        self,
        home_id: str,
        *,
        limit: int,
        status: str | None,
        provider: str | None,
        before: tuple[datetime, str] | None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> tuple[list[AiInteraction], tuple[datetime, str] | None]:
        """Newest first. Returns up to ``limit`` records and the position after the last one when
        more exist (None when this is the last page). ``since`` is inclusive, ``until`` is not."""
        ...

    async def list_in_range(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> list[AiInteraction]:
        """Every record of one household in [since, until), for aggregation. Not paged."""
        ...

    async def purge(self, older_than: datetime) -> int: ...

    async def close(self) -> None: ...
