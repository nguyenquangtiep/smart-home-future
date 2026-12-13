"""Structured conversation context (V5.0.3): what the last turn was about, without raw text.

The server returns a small ``ConversationContext`` with every planning reply: the active intent,
its target device and room, the action and parameters, what is still missing, a reference to the
plan or recommendation it produced and the temporal intent. The client sends it back with the next
request, so short follow-ups ("Phòng khách nha.", "đổi thành 25 độ") resolve without a model call.

The context is client-held and therefore untrusted:

- it is signed (HMAC) together with the household and the session (or user) it was issued to, so a
  context replayed from another visitor, another account or another household is discarded;
- even a correctly signed context is re-grounded against the current household: unknown device or
  room IDs are dropped, and it never carries device state, so fresh state is always read again;
- it grants nothing. Every step derived from it goes through ``check_proposal`` and the policy.

It holds no message text. Values are bounded and typed so it cannot smuggle prose to the model.
"""

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import DeviceType

MAX_CONTEXT_DEVICES = 8

Intent = Literal["none", "control", "query", "goal"]
Goal = Literal["cool", "sleep", "arrival", "save_energy"]
Action = Literal["on", "off", "set", "adjust", "on_set", "lock", "unlock", "open", "close"]
Missing = Literal["room", "device", "value", "time"]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,64}$")]
Number = Annotated[float, Field(ge=-1000, le=1000)]


class Temporal(BaseModel):
    """When the person wants something to happen. ``future`` is never executed now."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["now", "future"] = "now"
    # 24-hour local time ("19:00") when a clock time was given.
    at: Annotated[str | None, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] = None
    day: Literal["today", "tomorrow"] | None = None
    # A relative delay ("sau 30 phút"), in minutes.
    in_minutes: Annotated[int | None, Field(ge=1, le=7 * 24 * 60)] = None


class Refinements(BaseModel):
    """Follow-up adjustments of a recommendation (arrival time, temperature, device selection)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    temperature: Number | None = None
    excluded_types: Annotated[list[DeviceType], Field(max_length=6)] = Field(default_factory=list)
    excluded_device_ids: Annotated[list[Identifier], Field(max_length=MAX_CONTEXT_DEVICES)] = Field(
        default_factory=list
    )
    included_device_ids: Annotated[list[Identifier], Field(max_length=MAX_CONTEXT_DEVICES)] = Field(
        default_factory=list
    )


class OfferStep(BaseModel):
    """One checked action the assistant offered last turn. Accepting it runs exactly these."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    device_id: Identifier
    capability: CapabilityKind
    value: bool | Number | Annotated[str, Field(max_length=16)] | None = None


class ContextStatus(StrEnum):
    VALID = "valid"
    REJECTED = "rejected"  # bad signature, other household or session, or no issue time
    EXPIRED = "expired"  # signed correctly but older than the working-memory lifetime
    STALE = "stale"  # genuine, but a newer turn of the same conversation has been accepted since


@dataclass
class _Record:
    revision: int
    turn_id: int
    last_seen: float


class ContextRevisionStore:
    """The minimal server-side metadata that makes a signed context single-use (ADR 0016, 10).

    It holds, per household and session binding and per conversation, only the latest revision,
    the turn number and the last activity time. It holds no message text. Entries expire after the
    working-memory lifetime. It lives in this process; see ADR 0016, 10 for what that implies.
    """

    def __init__(self, ttl_s: int, clock: Callable[[], float] = time.time) -> None:
        self._ttl_s = ttl_s
        self._clock = clock
        self._lock = threading.Lock()
        self._records: dict[tuple[str, str, str], _Record] = {}

    def _prune(self, now: float) -> None:
        expired = [k for k, r in self._records.items() if now - r.last_seen > self._ttl_s]
        for key in expired:
            del self._records[key]

    def open(self, scope: tuple[str, str]) -> tuple[str, int, int]:
        """A new conversation: returns (conversation_id, revision, turn_id) of its first reply."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            conversation_id = secrets.token_hex(16)
            self._records[(*scope, conversation_id)] = _Record(1, 1, now)
            return conversation_id, 1, 1

    def consume(self, scope: tuple[str, str], conversation_id: str, revision: int) -> ContextStatus:
        """Accept a turn that continues ``revision``, moving the conversation on atomically.

        Two requests that present the same revision cannot both succeed: the first one moves the
        conversation to revision+1 under the lock, and the second finds a newer revision."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            record = self._records.get((*scope, conversation_id))
            if record is None:
                return ContextStatus.REJECTED
            if record.revision > revision:
                return ContextStatus.STALE
            if record.revision < revision:
                return ContextStatus.REJECTED
            successor = _Record(revision + 1, record.turn_id + 1, now)
            self._records[(*scope, conversation_id)] = successor
            return ContextStatus.VALID

    def release(self, scope: tuple[str, str], conversation_id: str, claimed_revision: int) -> bool:
        """Undo the claim ``consume`` made for a request that failed before it changed anything.

        The claimed revision is restored only if the conversation is still exactly one step past
        it. A later accepted turn has moved the conversation further, so the release does nothing
        and can never overtake that turn (ADR 0016, 22). Returns whether the claim was restored.
        """
        with self._lock:
            self._prune(self._clock())
            key = (*scope, conversation_id)
            record = self._records.get(key)
            if record is None or record.revision != claimed_revision + 1:
                return False
            self._records[key] = _Record(claimed_revision, record.turn_id - 1, record.last_seen)
            return True

    def current(self, scope: tuple[str, str], conversation_id: str) -> tuple[int, int] | None:
        with self._lock:
            # A record past the lifetime is gone, exactly as for consume: it must not be read.
            self._prune(self._clock())
            record = self._records.get((*scope, conversation_id))
            return None if record is None else (record.revision, record.turn_id)


# A context issued in the future by more than this is refused even when its signature is correct.
MAX_CLOCK_SKEW_S = 60


class ConversationContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # Unix seconds of the last accepted user turn that issued this context (ADR 0016, 3.2). It is
    # part of the signed content, so a client cannot move it forward to extend its own memory.
    issued_at: Annotated[int, Field(ge=0)] | None = None
    # Conversation identity, turn and revision (ADR 0016, section 10). Set by the server only.
    conversation_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")] | None = None
    turn_id: Annotated[int, Field(ge=0, le=100_000)] | None = None
    revision: Annotated[int, Field(ge=0, le=100_000_000)] | None = None
    intent: Intent = "none"
    goal: Goal | None = None
    action: Action | None = None
    capability: CapabilityKind | None = None
    value: bool | Number | Annotated[str, Field(max_length=16)] | None = None
    delta: Number | None = None
    device_type: DeviceType | None = None
    device_ids: Annotated[list[Identifier], Field(max_length=MAX_CONTEXT_DEVICES)] = Field(
        default_factory=list
    )
    room_id: Identifier | None = None
    all_matching: bool = False
    missing: Annotated[list[Missing], Field(max_length=4)] = Field(default_factory=list)
    # References only: never used to run anything. A plan runs only from its own card.
    plan_id: Annotated[str | None, Field(pattern=r"^[0-9a-f]{32}$")] = None
    # Set by the server only: it asked whether to withdraw the plan named in ``plan_id``. The next
    # affirmative reply withdraws that plan; a negative reply keeps it; anything else is handled
    # as an ordinary request and the question lapses.
    withdraw_question: bool = False
    recommendation_id: Annotated[str | None, Field(pattern=r"^[0-9a-f]{32}$")] = None
    temporal: Temporal | None = None
    refinements: Refinements | None = None
    # Set by the server only, from the checked steps of the previous reply that asked the person
    # what to do. A short acceptance ("Ừ, làm đi") can run exactly these steps and nothing else.
    offer: Annotated[list[OfferStep], Field(max_length=MAX_CONTEXT_DEVICES)] = Field(
        default_factory=list
    )


EMPTY_CONTEXT = ConversationContext()


def _canonical(context: ConversationContext) -> bytes:
    return json.dumps(
        context.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()


class ContextSigner:
    """Binds a context to the household and the session (or user) it was issued to, and to the
    working-memory lifetime. The clock is injectable so expiry tests are reproducible."""

    def __init__(
        self,
        key: bytes,
        *,
        ttl_s: int = 1800,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._key = hashlib.sha256(b"smarthome.conversation-context.v1|" + key).digest()
        self._ttl_s = ttl_s
        self._clock = clock

    def sign(self, context: ConversationContext, home_id: str, binding: str) -> str:
        message = home_id.encode() + b"|" + binding.encode() + b"|" + _canonical(context)
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def status(
        self, context: ConversationContext, token: str | None, home_id: str, binding: str
    ) -> ContextStatus:
        """Whether a context may be used: signed for this household and session, and within its
        lifetime. Only a VALID context may supply references to later planning."""
        if not token or context.issued_at is None:
            return ContextStatus.REJECTED
        if not hmac.compare_digest(self.sign(context, home_id, binding), token):
            return ContextStatus.REJECTED
        now = self._clock()
        if context.issued_at > now + MAX_CLOCK_SKEW_S:
            return ContextStatus.REJECTED
        if now - context.issued_at > self._ttl_s:
            return ContextStatus.EXPIRED
        return ContextStatus.VALID

    def verify(
        self, context: ConversationContext, token: str | None, home_id: str, binding: str
    ) -> bool:
        return self.status(context, token, home_id, binding) is ContextStatus.VALID

    def stamp(self, context: ConversationContext) -> ConversationContext:
        """The context as issued now. Called only for a turn the person made and was accepted."""
        return context.model_copy(update={"issued_at": int(self._clock())})


def ground(
    context: ConversationContext, device_ids: set[str], room_ids: set[str]
) -> tuple[ConversationContext, bool]:
    """Drop references to devices and rooms the household does not have (any more).

    Returns the cleaned context and whether anything was dropped."""
    kept = [device for device in context.device_ids if device in device_ids]
    room = context.room_id if context.room_id in room_ids else None
    refinements = context.refinements
    if refinements is not None:
        refinements = refinements.model_copy(
            update={
                "excluded_device_ids": [
                    d for d in refinements.excluded_device_ids if d in device_ids
                ],
                "included_device_ids": [
                    d for d in refinements.included_device_ids if d in device_ids
                ],
            }
        )
    # An offer is all or nothing: a step on a device that no longer exists voids the whole offer.
    offer_kept = all(step.device_id in device_ids for step in context.offer)
    offer = context.offer if offer_kept else []
    dropped = (
        len(kept) != len(context.device_ids)
        or room != context.room_id
        or refinements != context.refinements
        or not offer_kept
    )
    cleaned = context.model_copy(
        update={"device_ids": kept, "room_id": room, "refinements": refinements, "offer": offer}
    )
    return cleaned, dropped
