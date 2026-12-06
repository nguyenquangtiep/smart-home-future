"""Binds the Event Hub to ControlService: hydration from the bounded preload and the scheduler.

Hydration (once per home, and retried while it has not succeeded)::

    rev = control.command_revision(home)          # synchronous
    rows = await store.preload_active(home)        # the only await
    if control.command_revision(home) != rev:     # runtime changed meanwhile: rows may be stale
        retry (bounded), else fail closed
    control.adopt_awaiting(home, rows)             # synchronous, same step as the rebuild
    hub.rebuild(home, hydrated=True)               # runtime state is now authoritative

After hydration every rebuild reads runtime state only, never the database, so a durable row
left stale by a failed best-effort save can never overwrite a newer runtime outcome. Events
captured while a home is not ready are dropped on purpose: the rebuild that follows reads the
runtime state that already contains them.

The scheduler is one task. Each tick checks capture generations (rebuilding if needed),
refreshes freshness labels, expires due approvals through ControlService and retries failed
hydration with a back-off. It never creates a task per event.
"""

import asyncio
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from smarthome.core.logging import get_logger
from smarthome.persistence.base import CommandStore, PreloadOverflowError
from smarthome.realtime.contracts import AlertSummary, CommandSummary, DeviceView
from smarthome.realtime.hub import EventHub

if TYPE_CHECKING:
    from smarthome.control.execution import ControlService

logger = get_logger("realtime.service")


class ControlProjectionSource:
    """``ProjectionSource`` over ControlService runtime state. Synchronous, no I/O."""

    def __init__(self, control: "ControlService", config_versions: Mapping[str, int]) -> None:
        self._control = control
        self._versions = dict(config_versions)

    def now(self) -> datetime:
        return self._control.now()

    def home_ids(self) -> Sequence[str]:
        return list(self._control.homes)

    def config_version(self, home_id: str) -> int:
        return self._versions.get(home_id, 1)

    def device_ids(self, home_id: str) -> frozenset[str]:
        return frozenset(d.id for d in self._control.home_devices(home_id))

    def device_views(self, home_id: str) -> Sequence[DeviceView]:
        return [self._control.public_device_view(d) for d in self._control.home_devices(home_id)]

    def active_commands(self, home_id: str) -> Sequence[CommandSummary]:
        return self._control.active_command_summaries(home_id)

    def active_command_count(self, home_id: str) -> int:
        return self._control.active_command_count(home_id)

    def capture_generation(self, home_id: str) -> int:
        return self._control.event_capture_generation.get(home_id, 0)

    def active_alerts(self, home_id: str) -> Sequence[AlertSummary]:
        alert = self._control.storage_alert(home_id)
        storage = [alert] if alert is not None else []
        return [*storage, *self._control.gateway_alerts(home_id)]


class RealtimeService:
    def __init__(
        self,
        hub: EventHub,
        control: "ControlService",
        store: CommandStore,
        config_versions: Mapping[str, int] | None = None,
        *,
        tick_s: float = 0.25,
        preload_limit: int = 500,
        preload_attempts: int = 3,
        expiry_batch: int = 64,
        retry_s: float = 5.0,
        reconcile_s: float = 5.0,
        reconcile_batch: int = 16,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.hub = hub
        self.control = control
        self.store = store
        self.tick_s = tick_s
        self.preload_limit = preload_limit
        self.preload_attempts = preload_attempts
        self.expiry_batch = expiry_batch
        self.retry_s = retry_s
        self.reconcile_s = reconcile_s
        self.reconcile_batch = reconcile_batch
        self._reconcile_at: float | None = None
        self._mono = monotonic
        self._retry_at: dict[str, float] = {}
        self._task: asyncio.Task[None] | None = None
        self.source = ControlProjectionSource(control, config_versions or {})
        hub.bind(self.source)
        if control.events is not hub:
            raise ValueError("ControlService must capture into this hub")

    # ---- hydration -----------------------------------------------------------------------

    async def hydrate_all(self) -> dict[str, bool]:
        return {home_id: await self.hydrate(home_id) for home_id in self.control.homes}

    async def hydrate(self, home_id: str) -> bool:
        if self.control.durable_state_uncertain(home_id):
            return self._fail(home_id, "DURABLE_STATE_UNCERTAIN")
        for _ in range(self.preload_attempts):
            revision = self.control.command_revision(home_id)
            try:
                rows = await self.store.preload_active(home_id, self.preload_limit)
            except PreloadOverflowError:
                # Never truncate: the snapshot would silently miss active commands.
                return self._fail(home_id, "PRELOAD_OVERFLOW")
            except Exception:
                return self._fail(home_id, "PRELOAD_FAILED")
            if self.control.command_revision(home_id) != revision:
                continue  # a command changed during the read; the rows may be stale
            # No await from here: adoption and rebuild form one synchronous step.
            self.control.adopt_awaiting(home_id, rows)
            if not self.hub.rebuild(home_id, hydrated=True):
                return self._fail(home_id, "REBUILD_FAILED", mark=False)
            self._retry_at.pop(home_id, None)
            return True
        return self._fail(home_id, "PRELOAD_RACE")

    def _fail(self, home_id: str, reason: str, *, mark: bool = True) -> bool:
        logger.error("REALTIME_HYDRATION_FAILED reason=%s", reason)
        if mark:
            self.hub.mark_unavailable(home_id, reason)
        self._retry_at[home_id] = self._mono() + self.retry_s
        return False

    # ---- scheduler -----------------------------------------------------------------------

    async def tick(self) -> None:
        """One bounded scheduler pass. Tests call it directly with a fake clock."""
        for home_id in list(self.control.homes):
            if not self.hub.is_hydrated(home_id):
                if self._mono() >= self._retry_at.get(home_id, 0.0):
                    await self.hydrate(home_id)
                continue
            if self.hub.check(home_id):
                self.hub.refresh(home_id)
        await self.control.expire_due_confirmations(self.expiry_batch)
        await self._reconcile()

    async def _reconcile(self) -> None:
        """Retry unsaved outcomes after a back-off (F6). Rewrites outcomes only, never resends
        device commands; STORAGE_DEGRADED resolves when every outcome of a home is saved."""
        if not self.control.unsaved_count():
            self._reconcile_at = None
            return
        now = self._mono()
        if self._reconcile_at is None:
            self._reconcile_at = now + self.reconcile_s  # first back-off after the failure
            return
        if now < self._reconcile_at:
            return
        await self.control.reconcile_unsaved(self.reconcile_batch)
        self._reconcile_at = now + self.reconcile_s if self.control.unsaved_count() else None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="realtime-scheduler")

    async def stop(self, timeout_s: float = 5.0) -> None:
        """Cancel and join the scheduler within ``timeout_s``, then close the hub."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.wait({task}, timeout=timeout_s)
            if not task.done():
                logger.error("REALTIME_SCHEDULER_STOP_TIMEOUT")
        self.hub.close()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Fixed code and class only: never log arbitrary exception text here.
                logger.error("REALTIME_TICK_FAILED type=%s", type(exc).__name__)
            await asyncio.sleep(self.tick_s)
