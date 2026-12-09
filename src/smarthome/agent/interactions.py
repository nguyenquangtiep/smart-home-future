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
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from smarthome.agent.plan import PlanStatus

# Stored for records whose policy version cannot be established (all rows written before G2).
# New records carry ``control.policy.POLICY_VERSION``. Never fill this value in retroactively.
UNKNOWN_POLICY_VERSION = "unknown"
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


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
