"""Home Assistant WebSocket wire protocol: parsing, validation and request routing (S2-06).

Pure protocol code, no socket. Based on the official WebSocket API page
(https://developers.home-assistant.io/docs/api/websocket/, now served from
contributors.home-assistant.io, read 2026-12-06): ``auth_required`` → ``auth`` → ``auth_ok`` /
``auth_invalid`` (the server then disconnects); commands carry an increasing integer ``id``;
``result`` (``success`` + ``result`` or ``error.code``/``error.message``), ``event`` messages carry
the subscription's command id, ``ping`` is answered by ``pong``. ``coalesce_messages`` is never
negotiated, so every text frame must hold exactly one JSON object (a JSON list is refused).
These are documented behaviours, not yet observed against a real Home Assistant (Level B).

Safety rules enforced here:

* nothing returned or raised contains raw frame text, the access token or HA error messages;
  errors carry fixed codes only (HA error codes are reduced to an allowlist);
* ``RequestRegistry`` belongs to one connection epoch: ids start at 1, increase, are never
  reused, at most 64 are outstanding, a reply must have the expected type, unknown or late ids
  are ignored (counted) and nothing is accepted after the epoch closed;
* raw HA state is parsed into ``HaEntityState`` with receipt metadata (epoch, receive sequence,
  backend receive time, monotonic receive time). The receipt is stamped by the receive loop at
  ingress, before any queueing, future resolution or downstream await (F19); it says when the
  backend received the frame, never when the device measured anything. It is *not* a trusted
  observation: mapping, capability freshness and trust belong to ``mapping.py``/``profiles.py``;
* ``state_changed`` distinguishes an explicit ``new_state: null`` (tombstone) from a missing or
  malformed ``new_state`` (protocol error, never a silent deletion) (F20).
"""

import asyncio
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import SecretStr

MAX_MESSAGE_BYTES = 4 * 1024 * 1024
MAX_SNAPSHOT_ENTITIES = 5000
MAX_PENDING_REQUESTS = 64
REPORT_QUEUE_EVENTS = 1024
BUFFER_BYTES = 4 * 1024 * 1024

_ENTITY_ID = re.compile(r"^[a-z0-9_]{1,64}\.[a-z0-9_]{1,190}$")
_HA_VERSION = re.compile(r"^[0-9A-Za-z.+_-]{1,32}$")
_MAX_STATE_CHARS = 255
_MAX_CONTEXT_CHARS = 64

# HA error codes from the official page; anything else is reported as ``unknown_error`` so a
# free-form server string never reaches logs or exceptions.
HA_ERROR_CODES: frozenset[str] = frozenset(
    {
        "invalid_format",
        "not_found",
        "not_allowed",
        "not_supported",
        "unauthorized",
        "unknown_command",
        "id_reuse",
        "home_assistant_error",
        "service_validation_error",
        "template_error",
        "timeout",
        "unknown_error",
    }
)


class ProtocolError(Exception):
    """The peer broke the protocol. ``code`` is fixed; no frame content is kept."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class AuthRejected(Exception):
    """``auth_invalid``: the token was refused. The server message is deliberately dropped."""

    def __init__(self) -> None:
        super().__init__("AUTH_INVALID")


class RequestError(Exception):
    """A request failed: ``result`` with ``success=false`` (allowlisted HA code), a full registry,
    a closed epoch or a timeout. Never carries HA's free-form message."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


# ---- frames ---------------------------------------------------------------------------------


def parse_message(raw: str | bytes) -> dict[str, Any]:
    """One text frame → one JSON object with a string ``type``."""
    if not isinstance(raw, str):
        raise ProtocolError("BINARY_FRAME")
    try:
        # Standard JSON has no NaN/Infinity; Python would accept them (and turn 1e999 into
        # inf), so non-finite numbers are refused here, at the protocol boundary (F20).
        data = json.loads(raw, parse_constant=_reject_constant, parse_float=_finite_float)
    except ValueError:
        raise ProtocolError("MALFORMED_JSON") from None
    if isinstance(data, list):
        raise ProtocolError("BATCH_NOT_EXPECTED")  # coalesce_messages is never enabled
    if not isinstance(data, dict):
        raise ProtocolError("NOT_AN_OBJECT")
    if not isinstance(data.get("type"), str):
        raise ProtocolError("MISSING_TYPE")
    return data


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite JSON constant")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value


def auth_message(token: SecretStr) -> str:
    """The only place the token is revealed: straight into the frame, never logged."""
    return json.dumps({"type": "auth", "access_token": token.get_secret_value()})


def ha_version_of(message: Mapping[str, Any]) -> str | None:
    version = message.get("ha_version")
    if isinstance(version, str) and _HA_VERSION.match(version):
        return version
    return None


def expect_auth_required(message: Mapping[str, Any]) -> str | None:
    if message.get("type") != "auth_required":
        raise ProtocolError("UNEXPECTED_HANDSHAKE_MESSAGE")
    return ha_version_of(message)


def expect_auth_result(message: Mapping[str, Any]) -> str | None:
    kind = message.get("type")
    if kind == "auth_ok":
        return ha_version_of(message)
    if kind == "auth_invalid":
        raise AuthRejected()
    raise ProtocolError("UNEXPECTED_HANDSHAKE_MESSAGE")


def request_id_of(message: Mapping[str, Any]) -> int:
    value = message.get("id")
    if type(value) is not int or value < 1:
        raise ProtocolError("MISSING_ID")
    return value


def error_code_of(message: Mapping[str, Any]) -> str:
    error = message.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code in HA_ERROR_CODES else "unknown_error"


def result_payload(message: Mapping[str, Any]) -> Any:
    """``result`` of a successful reply; RequestError(code) for ``success=false``."""
    success = message.get("success")
    if success is True:
        return message.get("result")
    if success is False:
        raise RequestError(error_code_of(message))
    raise ProtocolError("MALFORMED_RESULT")


# ---- receipt metadata -----------------------------------------------------------------------


@dataclass(frozen=True)
class Receipt:
    """When the backend received one frame: per-epoch ingress sequence, wall-clock time and
    monotonic time, all taken by the receive loop right after ``recv()`` (F19)."""

    seq: int
    at: datetime
    mono: float


# ---- entity state ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HaEntityState:
    """One raw HA state revision plus receipt metadata. Untrusted until S2-07/S2-09 map it."""

    entity_id: str
    state: str
    attributes: Mapping[str, Any]
    last_updated: datetime
    last_changed: datetime | None
    context_id: str | None
    epoch: int
    received_seq: int
    received_at: datetime
    received_mono: float | None = None


@dataclass(frozen=True)
class HaStateChange:
    """A ``state_changed`` event. ``new_state=None`` is a tombstone (entity removed)."""

    entity_id: str
    new_state: HaEntityState | None
    time_fired: datetime
    epoch: int
    received_seq: int
    received_at: datetime
    size: int = 0
    received_mono: float | None = None
    # Profile registry generation at receipt (S2-09 E): an older generation is never judged
    # under the current qualification rules.
    registry_generation: int = 0


@dataclass(frozen=True)
class HaSnapshot:
    """``get_states`` of one epoch, validated (≤ 5000 entities, one revision per entity)."""

    epoch: int
    entities: Mapping[str, HaEntityState]
    received_seq: int
    received_at: datetime
    size: int
    ha_version: str | None = None
    buffered: tuple[HaStateChange, ...] = field(default=())
    received_mono: float | None = None
    # Unit system of the HA instance (``get_config``): "°C", "°F" or None when unknown. Climate
    # entities carry no unit attribute, so their temperatures are only mapped when it is known.
    temperature_unit: str | None = None


def _timestamp(value: Any, *, required: bool) -> datetime | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise ProtocolError("INVALID_TIMESTAMP")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ProtocolError("INVALID_TIMESTAMP") from None
    if parsed.tzinfo is None:
        raise ProtocolError("INVALID_TIMESTAMP")
    return parsed


def parse_state(
    obj: Any,
    *,
    epoch: int,
    received_seq: int,
    received_at: datetime,
    received_mono: float | None = None,
) -> HaEntityState:
    if not isinstance(obj, dict):
        raise ProtocolError("INVALID_STATE")
    entity_id = obj.get("entity_id")
    if not isinstance(entity_id, str) or not _ENTITY_ID.match(entity_id):
        raise ProtocolError("INVALID_ENTITY_ID")
    state = obj.get("state")
    if not isinstance(state, str) or len(state) > _MAX_STATE_CHARS:
        raise ProtocolError("INVALID_STATE")
    attributes = obj.get("attributes", {})
    if not isinstance(attributes, dict):
        raise ProtocolError("INVALID_STATE")
    context = obj.get("context")
    context_id = context.get("id") if isinstance(context, dict) else None
    if context_id is not None and (
        not isinstance(context_id, str) or len(context_id) > _MAX_CONTEXT_CHARS
    ):
        raise ProtocolError("INVALID_CONTEXT")
    last_updated = _timestamp(obj.get("last_updated"), required=True)
    assert last_updated is not None
    return HaEntityState(
        entity_id=entity_id,
        state=state,
        attributes=attributes,
        last_updated=last_updated,
        last_changed=_timestamp(obj.get("last_changed"), required=False),
        context_id=context_id,
        epoch=epoch,
        received_seq=received_seq,
        received_at=received_at,
        received_mono=received_mono,
    )


def parse_snapshot(
    result: Any,
    *,
    epoch: int,
    received_seq: int,
    received_at: datetime,
    size: int,
    max_entities: int = MAX_SNAPSHOT_ENTITIES,
    received_mono: float | None = None,
) -> HaSnapshot:
    """Validate the whole ``get_states`` result; one bad entry rejects the snapshot (nothing is
    silently skipped)."""
    if not isinstance(result, list):
        raise ProtocolError("SNAPSHOT_INVALID")
    if len(result) > max_entities:
        raise ProtocolError("SNAPSHOT_TOO_LARGE")
    entities: dict[str, HaEntityState] = {}
    for item in result:
        state = parse_state(
            item,
            epoch=epoch,
            received_seq=received_seq,
            received_at=received_at,
            received_mono=received_mono,
        )
        if state.entity_id in entities:
            raise ProtocolError("SNAPSHOT_DUPLICATE_ENTITY")
        entities[state.entity_id] = state
    return HaSnapshot(epoch, entities, received_seq, received_at, size, received_mono=received_mono)


def parse_state_changed(
    message: Mapping[str, Any],
    *,
    epoch: int,
    received_seq: int,
    received_at: datetime,
    size: int,
    received_mono: float | None = None,
) -> HaStateChange:
    """F20: ``new_state: null`` is a tombstone; a *missing* ``new_state`` or a malformed one is a
    protocol error (``INVALID_EVENT`` / parse error), never a deletion."""
    event = message.get("event")
    if not isinstance(event, dict) or event.get("event_type") != "state_changed":
        raise ProtocolError("UNEXPECTED_EVENT")
    data = event.get("data")
    if not isinstance(data, dict):
        raise ProtocolError("INVALID_EVENT")
    entity_id = data.get("entity_id")
    if not isinstance(entity_id, str) or not _ENTITY_ID.match(entity_id):
        raise ProtocolError("INVALID_ENTITY_ID")
    if "new_state" not in data:
        raise ProtocolError("INVALID_EVENT")  # missing is not the same as an explicit null
    raw_new = data["new_state"]
    new_state = (
        None
        if raw_new is None
        else parse_state(
            raw_new,
            epoch=epoch,
            received_seq=received_seq,
            received_at=received_at,
            received_mono=received_mono,
        )
    )
    if new_state is not None and new_state.entity_id != entity_id:
        raise ProtocolError("INVALID_EVENT")
    time_fired = _timestamp(event.get("time_fired"), required=True)
    assert time_fired is not None
    return HaStateChange(
        entity_id, new_state, time_fired, epoch, received_seq, received_at, size, received_mono
    )


# ---- request registry -----------------------------------------------------------------------


@dataclass(frozen=True)
class Reply:
    """A routed reply and the receipt stamped when its frame arrived (not when it was read)."""

    message: dict[str, Any]
    size: int
    receipt: Receipt | None = None


class RequestRegistry:
    """Pending requests of one connection epoch, resolved only by the single receive loop.

    Policy for replies that match nothing (documented, tested): a ``result``/``pong`` whose id
    is unknown — never issued, already answered, or abandoned after a timeout/cancellation — is
    ignored and counted in ``ignored``; it never resolves another request. A reply of the wrong
    type for a pending id is a protocol error that ends the epoch.
    """

    def __init__(self, epoch: int, limit: int = MAX_PENDING_REQUESTS) -> None:
        if not 1 <= limit <= MAX_PENDING_REQUESTS:
            raise ValueError("limit must be in 1..64")
        self.epoch = epoch
        self.limit = limit
        self._next_id = 1
        self._pending: dict[int, tuple[str, asyncio.Future[Reply]]] = {}
        self.closed = False
        self.ignored = 0

    @property
    def outstanding(self) -> int:
        return len(self._pending)

    @property
    def last_id(self) -> int:
        return self._next_id - 1

    def open(self, expect: str) -> tuple[int, "asyncio.Future[Reply]"]:
        if self.closed:
            raise RequestError("EPOCH_CLOSED")
        if len(self._pending) >= self.limit:
            raise RequestError("REGISTRY_FULL")
        request_id = self._next_id
        self._next_id += 1
        future: asyncio.Future[Reply] = asyncio.get_running_loop().create_future()
        future.add_done_callback(_observe)
        self._pending[request_id] = (expect, future)
        return request_id, future

    def discard(self, request_id: int) -> None:
        entry = self._pending.pop(request_id, None)
        if entry is not None and not entry[1].done():
            entry[1].cancel()

    def route(self, message: dict[str, Any], size: int, receipt: Receipt | None = None) -> bool:
        """Deliver a ``result``/``pong`` with its ingress receipt. False when ignored (unknown,
        late or closed)."""
        request_id = request_id_of(message)
        if self.closed:
            self.ignored += 1
            return False
        entry = self._pending.pop(request_id, None)
        if entry is None:
            self.ignored += 1
            return False
        expect, future = entry
        if message.get("type") != expect:
            error = ProtocolError("REPLY_TYPE_MISMATCH")
            if not future.done():
                future.set_exception(error)
            raise error
        if not future.done():
            future.set_result(Reply(message, size, receipt))
        return True

    def fail_all(self, error: BaseException) -> None:
        """Close the epoch: every pending request fails with ``error``; nothing opens again."""
        self.closed = True
        pending, self._pending = self._pending, {}
        for _, future in pending.values():
            if not future.done():
                future.set_exception(error)


def _observe(future: "asyncio.Future[Any]") -> None:
    if not future.cancelled():
        future.exception()  # failures are handled by the waiter; never "never retrieved"
