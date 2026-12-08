"""One subscriber's bounded frame queue with count, byte and in-flight accounting.

Only the hub enqueues (synchronously, never waiting). Only the transport's single sender task
dequeues, using a two-step delivery so a frame being written stays accounted for::

    frame = sub.begin_delivery()     # head frame becomes in flight, still counted
    await websocket.send_text(frame.decode("utf-8"))   # JSON text frame (LLD wire contract)
    sub.complete_delivery()          # only now are its count and bytes released

Overflow never drops one event and continues: the subscription is closed with
``RESYNC_REQUIRED`` and its queue discarded, so the client must take a fresh snapshot.
"""

import asyncio
import itertools
from collections import deque
from typing import Protocol
from uuid import UUID

from smarthome.realtime.limits import CloseReason, RealtimeLimits, SubscriptionClosedError

_ids = itertools.count(1)


class _Owner(Protocol):
    def _before_delivery(self, sub: "Subscription") -> None: ...

    def _release(self, sub: "Subscription") -> None: ...


class Subscription:
    """Registered with the hub by ``EventHub.attach``; never constructed by the transport."""

    def __init__(
        self,
        owner: _Owner,
        home_id: str,
        session_key: str,
        stream_id: UUID,
        snapshot_seq: int,
        limits: RealtimeLimits,
        restricted: bool = False,
    ) -> None:
        self.id = next(_ids)  # internal only, never on the wire
        self.home_id = home_id
        self.session_key = session_key
        self.stream_id = stream_id
        self.snapshot_seq = snapshot_seq
        # A restricted (guest) subscription receives a filtered stream. It numbers its own events
        # from the snapshot, so hidden events leave no gap that the client would read as a desync.
        self.restricted = restricted
        self._restricted_seq = snapshot_seq
        self._owner = owner
        self._limits = limits
        self._frames: deque[tuple[int, bytes]] = deque()
        self._bytes = 0
        self._in_flight: tuple[int, bytes] | None = None
        self._closed: CloseReason | None = None
        self._released = False
        self._last_delivered = snapshot_seq
        self._signal: asyncio.Event | None = None
        self._closed_signal: asyncio.Event | None = None

    # ---- state ---------------------------------------------------------------------------

    def next_restricted_seq(self) -> int:
        """Sequence number of the next event this restricted subscription receives."""
        self._restricted_seq += 1
        return self._restricted_seq

    @property
    def closed(self) -> CloseReason | None:
        return self._closed

    @property
    def released(self) -> bool:
        return self._released

    @property
    def queued_events(self) -> int:
        return len(self._frames) + (1 if self._in_flight is not None else 0)

    @property
    def queued_bytes(self) -> int:
        return self._bytes

    @property
    def last_seq(self) -> int:
        """Highest sequence number accepted into this subscription so far."""
        if self._frames:
            return self._frames[-1][0]
        if self._in_flight is not None:
            return self._in_flight[0]
        return self._last_delivered

    # ---- hub side (synchronous, never waits) ---------------------------------------------

    def offer(self, seq: int, frame: bytes) -> bool:
        """Enqueue or report overflow. Count and bytes include the in-flight frame."""
        if self._closed is not None:
            return False
        if (
            self.queued_events + 1 > self._limits.queue_events
            or self._bytes + len(frame) > self._limits.queue_bytes
        ):
            return False
        self._frames.append((seq, frame))
        self._bytes += len(frame)
        self._wake()
        return True

    def close(self, reason: CloseReason) -> None:
        """Stop routing and discard queued frames. Idempotent; the first reason wins."""
        if self._closed is not None:
            return
        self._closed = reason
        self._frames.clear()
        self._in_flight = None
        self._bytes = 0
        self._wake()
        if self._closed_signal is not None:
            self._closed_signal.set()

    # ---- transport side ------------------------------------------------------------------

    def ensure_open(self) -> None:
        """Pre-send check for frames outside the queue (the snapshot): stream generation first,
        then closure. Raises SubscriptionClosedError when the stream is no longer valid."""
        self._owner._before_delivery(self)
        if self._closed is not None:
            raise SubscriptionClosedError(self._closed)

    def begin_delivery(self) -> bytes | None:
        """Next frame to send, or None when the queue is empty. Raises when closed."""
        self._owner._before_delivery(self)  # stream generation is checked first
        if self._closed is not None:
            raise SubscriptionClosedError(self._closed)
        if self._in_flight is not None:
            raise RuntimeError("previous delivery not completed")
        if not self._frames:
            return None
        self._in_flight = self._frames.popleft()
        return self._in_flight[1]

    def complete_delivery(self) -> None:
        """The in-flight frame was written; release its accounting."""
        if self._in_flight is None:
            return
        seq, frame = self._in_flight
        self._in_flight = None
        self._bytes -= len(frame)
        self._last_delivered = seq

    async def wait(self) -> None:
        """Return when a frame is queued or the subscription is closed."""
        while not self._frames and self._closed is None:
            if self._signal is None:
                self._signal = asyncio.Event()
            self._signal.clear()
            await self._signal.wait()

    async def wait_closed(self) -> CloseReason:
        """Return when the subscription is closed (overflow, reset, revocation, shutdown)."""
        if self._closed is None:
            if self._closed_signal is None:
                self._closed_signal = asyncio.Event()
            await self._closed_signal.wait()
        assert self._closed is not None
        return self._closed

    def release(self) -> None:
        """Unregister and return quota. Idempotent; call from the transport's ``finally``."""
        if self._released:
            return
        self.close(CloseReason.DETACHED)
        self._released = True
        self._owner._release(self)

    def _wake(self) -> None:
        if self._signal is not None:
            self._signal.set()
