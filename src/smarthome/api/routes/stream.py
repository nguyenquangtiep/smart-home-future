"""Production realtime stream ``/api/v1/homes/{home_id}/stream`` (S2-04, LLD P0-08 §2-§6).

Read-only, server -> client. REST stays the only command path: any inbound application frame
closes the connection (1008, or 1009 above 4 KiB). Authentication and authorization ran in the
S2-03 gate *before* accept; this route only takes the stored ``WsAuthorization``.

Lifecycle of one connection (all tasks are joined before the socket is closed)::

    accept(subprotocol) -> authorize -> attach_authorized (snapshot + subscription in one
    synchronous step) -> start four tasks:
      sender      snapshot first, then FIFO: wait -> authorize -> begin_delivery -> send with
                  timeout -> complete_delivery
      receiver    detects disconnect and prohibited inbound frames
      auth watch  WsAuthorization.wait_closed(): deadlines and invalidation, even with no event
      sub watch   Subscription.wait_closed(): overflow, stream reset, revocation, shutdown
    -> the first task to finish decides the close code; the others are cancelled and joined
    (an in-flight send is cancelled: F7) -> one close frame with a timeout -> ``finally``
    releases the subscription and the authorization (both idempotent).

Frames are JSON UTF-8 *text* frames, as the LLD wire contract requires; the hub's shared
immutable ``bytes`` are decoded per send, never re-serialized or mutated. A frame already
handed to the transport cannot be recalled: invalidation guarantees only that no *new* frame
starts afterwards.
"""

import asyncio
import contextlib
from dataclasses import dataclass

import anyio
from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketState

from smarthome.api.ws_security import (
    STREAM_ROUTE,
    SUBPROTOCOL,
    AuthorizationClosedError,
    CloseDecision,
    WsAuthorization,
    attach_authorized,
    get_ws_authorization,
    next_authorized_frame,
)
from smarthome.core.logging import get_logger
from smarthome.realtime.hub import EventHub
from smarthome.realtime.limits import (
    CLOSE_CODES,
    AdmissionError,
    CloseReason,
    SubscriptionClosedError,
)
from smarthome.realtime.queue import Subscription

logger = get_logger("api.stream")

router = APIRouter(tags=["realtime"])

INBOUND_MAX_BYTES = 4096  # prohibited inbound message above this -> 1009 (LLD §2)

SHUTDOWN, POLICY, TOO_BIG, INTERNAL, OVERLOAD = 1001, 1008, 1009, 1011, 1013

# Admission refusals after accept. Unknown home and missing projection share one answer: the
# gate already proved membership, and nothing about other homes is revealed.
_ADMISSION: dict[str, tuple[int, str]] = {
    "GLOBAL_LIMIT": (OVERLOAD, "CAPACITY"),
    "HOME_LIMIT": (OVERLOAD, "CAPACITY"),
    "SESSION_LIMIT": (OVERLOAD, "CAPACITY"),
    "SNAPSHOT_LIMIT": (OVERLOAD, "SNAPSHOT_LIMIT"),
    "UNKNOWN_HOME": (INTERNAL, "STREAM_UNAVAILABLE"),
    "PROJECTION_UNAVAILABLE": (INTERNAL, "STREAM_UNAVAILABLE"),
    "SHUTDOWN": (SHUTDOWN, "SHUTDOWN"),
}


@dataclass(frozen=True)
class Outcome:
    """How a connection ends. ``code`` None: the peer is gone, no close frame to send."""

    code: int | None
    reason: str


class _SendTimeoutError(Exception):
    pass


class _PeerGoneError(Exception):
    pass


class StreamRegistry:
    """The connection tasks, so shutdown can join them within its grace period."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[object]] = set()

    @property
    def active(self) -> int:
        return len(self._tasks)

    def add(self, task: "asyncio.Task[object]") -> None:
        self._tasks.add(task)

    def discard(self, task: "asyncio.Task[object]") -> None:
        self._tasks.discard(task)

    async def drain(self, timeout_s: float) -> None:
        """Wait for connections to close themselves (their authorizations were invalidated);
        cancel and join whatever is left after ``timeout_s``."""
        pending = set(self._tasks)
        if not pending:
            return
        _, left = await asyncio.wait(pending, timeout=timeout_s)
        for task in left:
            task.cancel()
        if left:
            await asyncio.wait(left, timeout=1.0)


class StreamConnection:
    def __init__(
        self,
        websocket: WebSocket,
        authorization: WsAuthorization,
        hub: EventHub,
        send_timeout_s: float,
    ) -> None:
        self.websocket = websocket
        self.authorization = authorization
        self.hub = hub
        self.send_timeout_s = send_timeout_s
        self.subscription: Subscription | None = None
        self.frames_sent = 0  # snapshot included; for tests and future M-08 instrumentation

    async def run(self) -> None:
        try:
            outcome = await self._serve()
            await self._close(outcome)
        finally:
            if self.subscription is not None:
                self.subscription.release()
            self.authorization.release()

    async def _serve(self) -> Outcome:
        try:
            await self.websocket.accept(subprotocol=SUBPROTOCOL)
        except (OSError, RuntimeError):
            return Outcome(None, "PEER_GONE")  # the peer left during the handshake
        try:
            self.authorization.authorize()  # re-checked after the accept await
            attachment = attach_authorized(self.hub, self.authorization)
        except AuthorizationClosedError as exc:
            return _decision(exc.decision)
        except AdmissionError as exc:
            code, reason = _ADMISSION.get(exc.reason, (INTERNAL, "STREAM_UNAVAILABLE"))
            return Outcome(code, reason)
        self.subscription = attachment.subscription
        tasks = {
            asyncio.ensure_future(self._sender(attachment.frame)): "sender",
            asyncio.ensure_future(self._receiver()): "receiver",
            asyncio.ensure_future(self.authorization.wait_closed()): "auth",
            asyncio.ensure_future(self.subscription.wait_closed()): "subscription",
        }
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()  # an in-flight send is cancelled here (F7)
            # Cleanup must finish even when this handler is cancelled meanwhile (the shutdown or
            # the test teardown cancels the scope right after a close): a cancelled gather here
            # left the handler half-torn-down and the cancellation escaped the handler.
            with anyio.CancelScope(shield=True):
                await asyncio.gather(*tasks, return_exceptions=True)
        # Deterministic priority when several finished in the same loop iteration.
        order = ("receiver", "auth", "sender", "subscription")
        finished = sorted(done, key=lambda t: order.index(tasks[t]))
        return self._outcome(finished[0], tasks[finished[0]])

    # ---- tasks ---------------------------------------------------------------------------

    async def _sender(self, snapshot: bytes) -> None:
        sub = self.subscription
        assert sub is not None
        # Immediately before the snapshot: authorization and stream generation (LLD §3/§5).
        self.authorization.authorize()
        sub.ensure_open()
        await self._send(snapshot)
        while True:
            frame = next_authorized_frame(self.authorization, sub)
            if frame is None:
                await sub.wait()
                continue
            await self._send(frame)
            sub.complete_delivery()  # only now are its count and bytes released

    async def _receiver(self) -> Outcome:
        while True:
            message = await self.websocket.receive()
            kind = message["type"]
            if kind == "websocket.disconnect":
                return Outcome(None, "CLIENT_DISCONNECTED")
            if kind == "websocket.receive":
                data = message.get("bytes")
                if data is None:
                    data = (message.get("text") or "").encode("utf-8")
                if len(data) > INBOUND_MAX_BYTES:
                    return Outcome(TOO_BIG, "MESSAGE_TOO_BIG")
                return Outcome(POLICY, "INBOUND_NOT_ALLOWED")  # no commands over WebSocket

    async def _send(self, frame: bytes) -> None:
        try:
            await asyncio.wait_for(
                self.websocket.send_text(frame.decode("utf-8")), self.send_timeout_s
            )
        except TimeoutError:
            raise _SendTimeoutError from None
        except (OSError, RuntimeError) as exc:
            raise _PeerGoneError from exc
        self.frames_sent += 1

    # ---- outcome and close ---------------------------------------------------------------

    def _outcome(self, task: "asyncio.Task[object]", name: str) -> Outcome:
        if task.cancelled():
            return Outcome(INTERNAL, "INTERNAL_ERROR")
        exc = task.exception()
        if name == "receiver":
            if exc is not None:
                return Outcome(None, "PEER_GONE")
            result = task.result()
            assert isinstance(result, Outcome)
            return result
        if name == "auth":
            result = task.result()
            assert isinstance(result, CloseDecision)
            return _decision(result)
        if name == "subscription":
            reason = task.result()
            assert isinstance(reason, CloseReason)
            return self._subscription_outcome(reason)
        # sender: it only ends by raising
        if isinstance(exc, AuthorizationClosedError):
            return _decision(exc.decision)
        if isinstance(exc, SubscriptionClosedError):
            return self._subscription_outcome(exc.reason)
        if isinstance(exc, _SendTimeoutError):
            return Outcome(OVERLOAD, "SEND_TIMEOUT")
        if isinstance(exc, _PeerGoneError):
            return Outcome(None, "PEER_GONE")
        logger.error("STREAM_SENDER_FAILED type=%s", type(exc).__name__)
        return Outcome(INTERNAL, "INTERNAL_ERROR")

    def _subscription_outcome(self, reason: CloseReason) -> Outcome:
        if reason in (CloseReason.AUTH_REVOKED, CloseReason.AUTH_UNAVAILABLE):
            decision = self.authorization.closed
            if decision is not None:
                return _decision(decision)
        return Outcome(CLOSE_CODES[reason], reason.value)

    async def _close(self, outcome: Outcome) -> None:
        logger.info("STREAM_CLOSED code=%s reason=%s", outcome.code, outcome.reason)
        if outcome.code is None or self.websocket.client_state is not WebSocketState.CONNECTED:
            return
        # Sends are finished (tasks joined), so close never races a send. A peer that stopped
        # reading cannot block shutdown: the close frame gets the same send timeout.
        with contextlib.suppress(Exception):
            await asyncio.wait_for(
                self.websocket.close(code=outcome.code, reason=outcome.reason),
                self.send_timeout_s,
            )


def _decision(decision: CloseDecision) -> Outcome:
    return Outcome(decision.code, decision.reason)


@router.websocket(STREAM_ROUTE)
async def stream(websocket: WebSocket, home_id: str) -> None:
    """One authorized connection. ``home_id`` was already checked by the gate."""
    authorization = get_ws_authorization(websocket)
    state = websocket.app.state
    registry: StreamRegistry = state.streams
    hub: EventHub | None = getattr(state, "hub", None)
    task = asyncio.current_task()
    if task is not None:
        registry.add(task)
    try:
        if hub is None:  # startup did not finish: nothing to stream
            authorization.release()
            await websocket.close(code=INTERNAL, reason="STREAM_UNAVAILABLE")
            return
        connection = StreamConnection(
            websocket, authorization, hub, state.settings.realtime_send_timeout_s
        )
        await connection.run()
    finally:
        if task is not None:
            registry.discard(task)
