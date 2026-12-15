"""In-process Event Hub: per-home projection, ordered sequence and bounded fan-out.

Ownership and concurrency rules (LLD P0-08 §3/§6):

* One event loop (one thread) owns the hub. ``capture``, ``attach``, ``refresh`` and
  ``rebuild`` are synchronous: projection mutation, sequence allocation, serialization and
  enqueue happen without ``await``, without I/O and without creating a task per event.
* ``attach`` copies the projection and registers the subscriber in the same synchronous step,
  so every event before attach is in the snapshot and every later event is queued with a
  greater ``seq``.
* Each event is serialized once; every subscriber of the home queues the same immutable
  ``bytes`` object.
* ControlService increments ``event_capture_generation[home_id]`` when a capture is lost. The
  hub compares that generation before capture, attach, refresh and delivery. A mismatch closes
  every subscriber of the home (``STREAM_RESET``), discards their queues and rebuilds the
  projection from authoritative runtime state under a new ``stream_id``.

Transport, authentication and close frames are outside the hub (S2-03/S2-04).
"""

import asyncio
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

from smarthome.control.commands import TERMINAL
from smarthome.control.events import CapturedEvent
from smarthome.core.logging import get_logger
from smarthome.realtime.alerts import AlertBook
from smarthome.realtime.contracts import (
    AlertData,
    AlertSummary,
    CommandData,
    CommandEvent,
    CommandSummary,
    DeviceData,
    DeviceEvent,
    DeviceView,
    SafetyEvent,
    Snapshot,
    SnapshotData,
    guest_device_view,
    has_private_reading,
)
from smarthome.realtime.limits import (
    MAX_SEQ,
    PROJECTION_MAX_ACTIVE_COMMANDS,
    PROJECTION_MAX_DEVICES,
    AdmissionError,
    CloseReason,
    ProjectionCapacityError,
    ProjectionIntegrityError,
    RealtimeLimits,
)
from smarthome.realtime.projection import HomeProjection, PublicEvent
from smarthome.realtime.queue import Subscription

logger = get_logger("realtime.hub")

_EVENT_MODELS = {
    "device.view": DeviceEvent,
    "command.updated": CommandEvent,
    "safety.alert": SafetyEvent,
}


def private_device_ids(devices: Iterable[DeviceView]) -> frozenset[str]:
    """Devices whose lock or occupancy reading guests may not see."""
    return frozenset(device.id for device in devices if has_private_reading(device))


def guest_visible_alert(alert: AlertSummary, private: frozenset[str]) -> bool:
    """Command alerts are household activity, and an alert about a private device reveals its
    state (for example an unverifiable lock reading). Both stay with members and owners."""
    return alert.command_id is None and alert.device_id not in private


def restricted_snapshot_data(data: SnapshotData) -> SnapshotData:
    """Guest snapshot: no command activity, private readings removed, public device views kept."""
    private = private_device_ids(data.devices)
    return data.model_copy(
        update={
            "devices": tuple(guest_device_view(device) for device in data.devices),
            "active_commands": (),
            "alerts": tuple(alert for alert in data.alerts if guest_visible_alert(alert, private)),
        }
    )


PublicEventData = DeviceData | CommandData | AlertData


def _encode(
    event_type: str, home_id: str, stream_id: UUID, seq: int, at: datetime, data: object
) -> bytes:
    model = _EVENT_MODELS[event_type](
        schema_version=1,
        type=event_type,
        home_id=home_id,
        stream_id=stream_id,
        seq=seq,
        emitted_at=at,
        data=data,
    )
    return model.model_dump_json().encode("utf-8")


class ProjectionSource(Protocol):
    """Synchronous read access to authoritative runtime state. No I/O, no await."""

    def now(self) -> datetime: ...

    def home_ids(self) -> Iterable[str]: ...

    def config_version(self, home_id: str) -> int: ...

    def device_ids(self, home_id: str) -> frozenset[str]: ...

    def device_views(self, home_id: str) -> Sequence[DeviceView]: ...

    def active_commands(self, home_id: str) -> Sequence[CommandSummary]: ...

    def active_command_count(self, home_id: str) -> int:
        """Cheap count checked before an expensive rebuild (projection capacity, F5)."""
        ...

    def capture_generation(self, home_id: str) -> int: ...

    def active_alerts(self, home_id: str) -> Sequence[AlertSummary]:
        """Alerts held as runtime state (e.g. STORAGE_DEGRADED), re-derived on rebuild."""
        ...


class HomeState(StrEnum):
    UNAVAILABLE = "unavailable"  # not hydrated, or hydration/rebuild failed: fail closed
    INVALID = "invalid"  # a capture was lost; rebuild from runtime state before use
    READY = "ready"


class EventTooLargeError(Exception):
    """A serialized event exceeded ``event_max_bytes``; the stream cannot stay consistent."""


@dataclass(frozen=True)
class Attachment:
    subscription: Subscription
    snapshot: Snapshot  # immutable; the transport sends ``frame``
    frame: bytes


@dataclass
class _Home:
    home_id: str
    state: HomeState = HomeState.UNAVAILABLE
    reason: str = "NOT_HYDRATED"
    hydrated: bool = False  # runtime state is authoritative for this home's active commands
    generation: int = 0  # capture generation the projection is consistent with
    projection: HomeProjection | None = None
    alerts: AlertBook | None = None  # kept across resets for alerts that cannot be re-derived
    # Guest view of each device as last published. A change that guests cannot see (a lock or
    # occupancy report) then produces no guest event, so its timing does not leak.
    guest_devices: dict[str, DeviceView] = field(default_factory=dict)
    routing: dict[int, Subscription] = field(default_factory=dict)
    registered: int = 0


@dataclass(frozen=True)
class HomeStatus:
    state: HomeState
    reason: str
    stream_id: UUID | None
    seq: int | None
    subscribers: int


class EventHub:
    def __init__(
        self,
        limits: RealtimeLimits | None = None,
        stream_ids: Callable[[], UUID] = uuid4,
    ) -> None:
        self.limits = limits or RealtimeLimits()
        self._new_stream_id = stream_ids
        self._thread = threading.get_ident()
        self._source: ProjectionSource | None = None
        self._homes: dict[str, _Home] = {}
        self._sessions: dict[str, int] = {}
        self._total = 0
        self._busy = False  # guards against re-entry from a source or a sink callback
        self._closed = False
        self._rebuild_scheduled = False

    # ---- lifecycle -----------------------------------------------------------------------

    def bind(self, source: ProjectionSource) -> None:
        self._owner()
        self._source = source
        for home_id in source.home_ids():
            self._homes.setdefault(home_id, _Home(home_id))

    def close(self) -> None:
        """Shutdown: refuse new attachments and close every subscriber. Quota is returned by
        each transport's ``Subscription.release()``."""
        self._owner()
        self._closed = True
        for home in self._homes.values():
            for sub in list(home.routing.values()):
                sub.close(CloseReason.SHUTDOWN)
            home.routing.clear()

    @property
    def connection_count(self) -> int:
        return self._total

    def status(self, home_id: str) -> HomeStatus:
        home = self._homes[home_id]
        proj = home.projection
        return HomeStatus(
            home.state,
            home.reason,
            proj.stream_id if proj else None,
            proj.seq if proj else None,
            len(home.routing),
        )

    def is_hydrated(self, home_id: str) -> bool:
        return self._homes[home_id].hydrated

    # ---- capture (EventSink) -------------------------------------------------------------

    def capture(self, event: CapturedEvent) -> None:
        """Called synchronously by ControlService at each mutation. Raising makes
        ControlService record a lost capture for the home."""
        self._enter()
        try:
            self._capture(event)
        finally:
            self._busy = False

    def _capture(self, event: CapturedEvent) -> None:
        home = self._homes.get(event.home_id)
        if home is None:
            if self._source is None:
                return  # not wired yet: hydration reads runtime state later
            raise ProjectionIntegrityError("event for a home the hub does not serve")
        if not self._ready(home):
            return  # rebuild will read runtime state, which includes this mutation
        assert home.projection is not None
        proj = home.projection
        try:
            if event.type == "device.view":
                events = proj.apply_device(event.data.device, event.emitted_at)
            elif event.type == "command.updated":
                self._check_command_home(home, event.data.command)
                events = proj.apply_command(event.data.command, event.emitted_at)
            else:
                events = proj.apply_alert(event.data.alert)
            self._publish(home, events, event.emitted_at)
        except ProjectionCapacityError:
            self._invalidate(home, "PROJECTION_CAPACITY")
            raise
        except Exception:
            self._invalidate(home)
            raise

    def publish_alert(self, home_id: str, alert: AlertSummary) -> None:
        """Entry point for alert sources outside ControlService (e.g. gateway lifecycle)."""
        self.capture(
            CapturedEvent(
                home_id=home_id,
                type="safety.alert",
                emitted_at=alert.occurred_at,
                data=AlertData(alert=alert),
            )
        )

    # ---- snapshot and attachment ---------------------------------------------------------

    def attach(self, home_id: str, session_key: str, *, restricted: bool = False) -> Attachment:
        """Admit, refresh, snapshot and register in one synchronous step.

        ``restricted`` (guest): no household command activity in the snapshot or the events.
        """
        self._enter()
        try:
            return self._attach(home_id, session_key, restricted)
        finally:
            self._busy = False

    def _attach(self, home_id: str, session_key: str, restricted: bool) -> Attachment:
        if type(session_key) is not str or not session_key:
            raise ValueError("session_key must be a non-empty string")
        if self._closed:
            raise AdmissionError("SHUTDOWN")
        home = self._homes.get(home_id)
        if home is None or self._source is None:
            raise AdmissionError("UNKNOWN_HOME")
        if self._total >= self.limits.max_connections:
            raise AdmissionError("GLOBAL_LIMIT")
        if home.registered >= self.limits.max_connections_per_home:
            raise AdmissionError("HOME_LIMIT")
        if self._sessions.get(session_key, 0) >= self.limits.max_connections_per_session:
            raise AdmissionError("SESSION_LIMIT")
        if not self._ready(home):
            self._rebuild(home)
        # Stale transitions reach existing subscribers through the normal path first.
        self._refresh(home)
        if not self._ready(home):
            raise AdmissionError("PROJECTION_UNAVAILABLE")
        assert home.projection is not None
        proj = home.projection
        now = self._source.now()
        try:
            snapshot = Snapshot(
                schema_version=1,
                type="snapshot",
                home_id=home_id,
                stream_id=proj.stream_id,
                seq=proj.seq,
                emitted_at=now,
                data=proj.snapshot_data(now),
            )
        except ValueError:
            raise AdmissionError("SNAPSHOT_LIMIT") from None
        if restricted:
            snapshot = snapshot.model_copy(update={"data": restricted_snapshot_data(snapshot.data)})
        frame = snapshot.model_dump_json().encode("utf-8")
        if len(frame) > self.limits.snapshot_max_bytes:
            raise AdmissionError("SNAPSHOT_LIMIT")
        sub = Subscription(
            self, home_id, session_key, proj.stream_id, proj.seq, self.limits, restricted=restricted
        )
        home.routing[sub.id] = sub
        home.registered += 1
        self._sessions[session_key] = self._sessions.get(session_key, 0) + 1
        self._total += 1
        return Attachment(sub, snapshot, frame)

    # ---- refresh, invalidation and rebuild -----------------------------------------------

    def refresh(self, home_id: str) -> int:
        """Re-read device views (e.g. freshness turned stale) and publish only real changes.
        Returns the number of events published."""
        self._enter()
        try:
            return self._refresh(self._homes[home_id])
        finally:
            self._busy = False

    def _refresh(self, home: _Home) -> int:
        if not self._ready(home):
            return 0
        assert home.projection is not None and self._source is not None
        proj = home.projection
        try:
            now = self._source.now()
            events: list[PublicEvent] = []
            for view in self._source.device_views(home.home_id):
                events.extend(proj.apply_device(view, now))
            self._publish(home, events, now)
        except Exception:
            logger.error("REALTIME_REFRESH_FAILED")
            self._invalidate(home)
            return 0
        return len(events)

    def check(self, home_id: str) -> bool:
        """Compare the capture generation and rebuild if needed. True when READY."""
        self._enter()
        try:
            home = self._homes[home_id]
            if not self._ready(home) and home.hydrated:
                self._rebuild(home)  # INVALID, or a failed rebuild that may now succeed
            return home.state is HomeState.READY
        finally:
            self._busy = False

    def mark_unavailable(self, home_id: str, reason: str) -> None:
        """Fail closed until a safe rebuild: subscribers closed, attach refused."""
        self._enter()
        try:
            home = self._homes[home_id]
            self._close_routing(home, CloseReason.STREAM_RESET)
            if home.projection is not None:
                home.alerts = home.projection.alerts
            home.projection = None
            home.state = HomeState.UNAVAILABLE
            home.reason = reason
        finally:
            self._busy = False

    def rebuild(self, home_id: str, *, hydrated: bool = False) -> bool:
        """Replace the projection from runtime state under a new stream ID.

        ``hydrated=True`` is passed once, by the preload step, when runtime state has become
        authoritative for this home. Without it an unhydrated home stays unavailable.
        """
        self._enter()
        try:
            home = self._homes[home_id]
            if hydrated:
                home.hydrated = True
            return self._rebuild(home)
        finally:
            self._busy = False

    def _rebuild(self, home: _Home) -> bool:
        assert self._source is not None
        home_id = home.home_id
        if not home.hydrated:
            return False
        self._close_routing(home, CloseReason.STREAM_RESET)
        previous = home.projection.alerts if home.projection else home.alerts
        source = self._source
        try:
            # Cheap capacity check first: while the state is too large, retrying every tick
            # costs a count, not a full rebuild (F5).
            if (
                len(source.device_ids(home_id)) > PROJECTION_MAX_DEVICES
                or source.active_command_count(home_id) > PROJECTION_MAX_ACTIVE_COMMANDS
            ):
                raise ProjectionCapacityError("authoritative state exceeds projection capacity")
            generation = source.capture_generation(home_id)
            proj = HomeProjection(
                home_id,
                source.config_version(home_id),
                self._new_stream_id(),
                frozenset(source.device_ids(home_id)),
                previous.carry_over() if previous else AlertBook(),
            )
            now = source.now()
            for view in source.device_views(home_id):
                proj.apply_device(view, now)  # events discarded: a new snapshot is required
            for command in source.active_commands(home_id):
                if command.status in TERMINAL:
                    continue
                self._check_command_home(home, command)
                proj.apply_command(command, now)
            for alert in source.active_alerts(home_id):
                proj.apply_alert(alert)
        except Exception as exc:
            reason = (
                "PROJECTION_CAPACITY"
                if isinstance(exc, ProjectionCapacityError)
                else "REBUILD_FAILED"
            )
            if home.reason != reason or home.state is not HomeState.UNAVAILABLE:
                logger.error("REALTIME_REBUILD_FAILED reason=%s", reason)  # once per transition
            home.projection = None
            home.alerts = previous
            home.state = HomeState.UNAVAILABLE
            home.reason = reason
            return False
        home.projection = proj
        home.alerts = None
        home.generation = generation
        home.guest_devices = {view.id: guest_device_view(view) for view in proj.devices.values()}
        home.state = HomeState.READY
        home.reason = "READY"
        return True

    # ---- subscription callbacks ----------------------------------------------------------

    def _before_delivery(self, sub: Subscription) -> None:
        self._owner()
        home = self._homes[sub.home_id]
        self._ready(home)  # a generation change closes ``sub`` before any stale frame leaves

    def _release(self, sub: Subscription) -> None:
        self._owner()
        home = self._homes[sub.home_id]
        home.routing.pop(sub.id, None)
        home.registered -= 1
        remaining = self._sessions[sub.session_key] - 1
        if remaining:
            self._sessions[sub.session_key] = remaining
        else:
            del self._sessions[sub.session_key]
        self._total -= 1

    # ---- internals -----------------------------------------------------------------------

    def _owner(self) -> None:
        if threading.get_ident() != self._thread:
            raise RuntimeError("EventHub used outside its owning event-loop thread")

    def _enter(self) -> None:
        self._owner()
        if self._busy:
            raise RuntimeError("re-entrant EventHub call")
        self._busy = True

    def _ready(self, home: _Home) -> bool:
        if (
            home.state is HomeState.READY
            and self._source is not None
            and self._source.capture_generation(home.home_id) != home.generation
        ):
            logger.error("REALTIME_STREAM_INVALIDATED")
            self._invalidate(home)
        return home.state is HomeState.READY

    def _invalidate(self, home: _Home, reason: str = "CAPTURE_LOST") -> None:
        self._close_routing(home, CloseReason.STREAM_RESET)
        if home.state is HomeState.READY:
            home.state = HomeState.INVALID
            home.reason = reason
        self._schedule_rebuild()

    def _close_routing(self, home: _Home, reason: CloseReason) -> None:
        for sub in list(home.routing.values()):
            sub.close(reason)
        home.routing.clear()

    def _schedule_rebuild(self) -> None:
        """One coalesced callback per invalidation burst, never one per event."""
        if self._rebuild_scheduled:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # no loop: attach/check rebuild lazily
        self._rebuild_scheduled = True
        loop.call_soon(self._rebuild_invalid)

    def _rebuild_invalid(self) -> None:
        self._rebuild_scheduled = False
        if self._busy:  # cannot happen from call_soon, kept as a safety net
            return
        for home in self._homes.values():
            if home.state is HomeState.INVALID:
                self.rebuild(home.home_id)

    def _check_command_home(self, home: _Home, command: CommandSummary) -> None:
        for other in self._homes.values():
            if other is not home and other.projection and command.id in other.projection.commands:
                raise ProjectionIntegrityError("command already belongs to another home")

    def _publish(self, home: _Home, events: list[PublicEvent], at: datetime) -> None:
        assert home.projection is not None
        proj = home.projection
        for event_type, data in events:
            if proj.seq >= MAX_SEQ:
                raise OverflowError("sequence exhausted; stream reset required")
            seq = proj.seq + 1
            model = _EVENT_MODELS[event_type](
                schema_version=1,
                type=event_type,
                home_id=home.home_id,
                stream_id=proj.stream_id,
                seq=seq,
                emitted_at=at,
                data=data,
            )
            frame = model.model_dump_json().encode("utf-8")  # shared, immutable bytes
            if len(frame) > self.limits.event_max_bytes:
                raise EventTooLargeError("event exceeds the per-event byte limit")
            proj.seq = seq
            guest_data = self._guest_event_data(home, data)
            for sub in list(home.routing.values()):
                if sub.restricted:
                    if guest_data is None:
                        continue
                    guest_seq = sub.next_restricted_seq()
                    guest_frame = _encode(
                        event_type, home.home_id, proj.stream_id, guest_seq, at, guest_data
                    )
                    if not sub.offer(guest_seq, guest_frame):
                        sub.close(CloseReason.RESYNC_REQUIRED)
                        del home.routing[sub.id]
                    continue
                if not sub.offer(seq, frame):
                    # Never drop one event and continue: remove from routing at once.
                    sub.close(CloseReason.RESYNC_REQUIRED)
                    del home.routing[sub.id]

    def _guest_event_data(self, home: _Home, data: PublicEventData) -> PublicEventData | None:
        """The payload a guest may receive for this event, or None when guests get nothing.

        Called for every published event, guest subscribers or not, so ``home.guest_devices``
        stays the guest view of the projection. A device event is sent to guests only when that
        guest view changed; a full-view change that only touches a private reading is silent.
        Command updates are never sent to guests."""
        if isinstance(data, AlertData):
            assert home.projection is not None
            private = private_device_ids(home.projection.devices.values())
            return data if guest_visible_alert(data.alert, private) else None
        if isinstance(data, DeviceData):
            guest_device = guest_device_view(data.device)
            changed = home.guest_devices.get(guest_device.id) != guest_device
            home.guest_devices[guest_device.id] = guest_device
            return DeviceData(device=guest_device) if changed else None
        return None
