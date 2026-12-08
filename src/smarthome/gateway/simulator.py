"""Built-in device simulator for development and tests. Never used with real devices.

Every report it produces carries ``Source.SIMULATED`` so the UI can label it as such.
Per-device behaviours reproduce the failure cases the system must handle.

Managed lifecycle (S2-05): ``start()`` goes STARTING -> SNAPSHOTTING, emits the configured
initial simulated state (still ``Source.SIMULATED``, never physical confirmation) and becomes
READY. ``stop()`` refuses new commands, cancels and joins the delayed-report tasks it owns and
emits nothing afterwards. Neither start nor stop sends a device command. An instance that was
never started (direct use in unit tests) keeps the historical behaviour; under the supervisor
ControlService only dispatches to READY/DEGRADED gateways.
"""

import asyncio
from collections.abc import Mapping
from datetime import datetime, timedelta
from enum import StrEnum

from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.models import Device
from smarthome.domain.state import Clock, Connectivity, Source, utc_now
from smarthome.gateway.base import GatewayError, ReportListener, StateReport
from smarthome.gateway.dispatch import mark_dispatched
from smarthome.gateway.lifecycle import GatewayLifecycle, GatewayState

_SILENCED = frozenset({GatewayState.STOPPING, GatewayState.STOPPED})


_STAMP_STEP = timedelta(microseconds=1)


class SimBehavior(StrEnum):
    NORMAL = "normal"  # accepts and reports the new value after ``latency_s``
    SILENT = "silent"  # accepts but never reports (lost confirmation)
    ERROR = "error"  # gateway rejects the command
    OFFLINE = "offline"  # device unreachable


class SimulatorGateway:
    name = "simulator"
    commands_enabled = True  # simulated devices are controllable once READY

    def __init__(
        self,
        latency_s: float = 0.3,
        clock: Clock = utc_now,
        correlate: bool = True,
        *,
        gateway_id: str = "simulator",
        initial_state: Mapping[str, Mapping[CapabilityKind, CommandValue]] | None = None,
    ) -> None:
        self.gateway_id = gateway_id
        self.lifecycle = GatewayLifecycle(gateway_id)
        self.initial_state = {k: dict(v) for k, v in (initial_state or {}).items()}
        self._stop_task: asyncio.Task[None] | None = None
        self.latency_s = latency_s
        # True: echo the command's correlation id on resulting reports (like an adapter that
        # supports correlation). False: behave like a protocol without correlation.
        self.correlate = correlate
        self._clock = clock
        self._last_observed: dict[str, datetime] = {}
        self._listeners: list[ReportListener] = []
        self._behavior: dict[str, SimBehavior] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self.sent: list[tuple[str, CapabilityKind, CommandValue]] = []

    def subscribe(self, listener: ReportListener) -> None:
        self._listeners.append(listener)

    # ---- managed lifecycle (S2-05) -------------------------------------------------------

    async def start(self) -> None:
        if self.lifecycle.state is not GatewayState.INACTIVE:
            return  # idempotent
        self.lifecycle.transition(GatewayState.STARTING)
        self.lifecycle.transition(GatewayState.SNAPSHOTTING)
        for device_id, values in self.initial_state.items():
            if self.lifecycle.state is not GatewayState.SNAPSHOTTING:
                return  # stopped during the initial synchronization
            await self.report(device_id, values)
        if self.lifecycle.state is GatewayState.SNAPSHOTTING:
            self.lifecycle.transition(GatewayState.READY)

    async def wait_ready(self, timeout: float) -> GatewayState:
        return await self.lifecycle.wait_settled(timeout)

    async def stop(self) -> None:
        if self._stop_task is None:
            self._stop_task = asyncio.ensure_future(self._stop())
        await asyncio.shield(self._stop_task)

    async def _stop(self) -> None:
        state = self.lifecycle.state
        if state in _SILENCED:
            return
        if state is GatewayState.INACTIVE:
            self.lifecycle.transition(GatewayState.STOPPED)
        else:
            self.lifecycle.transition(GatewayState.STOPPING)
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.lifecycle.state is GatewayState.STOPPING:
            self.lifecycle.transition(GatewayState.STOPPED)

    def behavior(self, device_id: str) -> SimBehavior:
        return self._behavior.get(device_id, SimBehavior.NORMAL)

    async def set_behavior(self, device_id: str, behavior: SimBehavior) -> None:
        self._behavior[device_id] = behavior
        connectivity = (
            Connectivity.OFFLINE if behavior is SimBehavior.OFFLINE else Connectivity.ONLINE
        )
        await self._emit(StateReport(**self._base(device_id), connectivity=connectivity))

    async def report(
        self,
        device_id: str,
        values: Mapping[CapabilityKind, CommandValue],
        correlation_id: str | None = None,
    ) -> None:
        """Emit a report, e.g. initial state, a sensor reading or a command result."""
        await self._emit(
            StateReport(**self._base(device_id), values=dict(values), correlation_id=correlation_id)
        )

    async def send(
        self, device: Device, kind: CapabilityKind, value: CommandValue, correlation_id: str
    ) -> str | None:
        if self.lifecycle.state in _SILENCED:
            raise GatewayError("gateway mô phỏng đã dừng")
        behavior = self.behavior(device.id)
        if behavior is SimBehavior.OFFLINE:
            raise GatewayError("thiết bị mô phỏng đang offline")
        if behavior is SimBehavior.ERROR:
            raise GatewayError("gateway mô phỏng từ chối lệnh")
        mark_dispatched()
        self.sent.append((device.id, kind, value))
        corr = correlation_id if self.correlate else None
        if behavior is not SimBehavior.SILENT:
            task = asyncio.create_task(self._delayed_report(device.id, kind, value, corr))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return corr

    async def _delayed_report(
        self, device_id: str, kind: CapabilityKind, value: CommandValue, corr: str | None
    ) -> None:
        await asyncio.sleep(self.latency_s)
        await self.report(device_id, {kind: value}, correlation_id=corr)

    def _base(self, device_id: str) -> dict[str, object]:
        return {
            "device_id": device_id,
            "source": Source.SIMULATED,
            "evidence": EvidenceQuality.SIMULATED,
            "observed_at": self._observed_now(device_id),
        }

    def _observed_now(self, device_id: str) -> datetime:
        """Observation time of the next report of this device, strictly after the previous one.

        The clock can be coarse (Windows: 15.6 ms). Two reports stamped with the same time look
        like one duplicate to the control service, which then drops the newer report and the
        command times out although the device changed. Ordering the device's own reports here
        keeps every report distinct, so the control service never has to guess the order.
        """
        now = self._clock()
        last = self._last_observed.get(device_id)
        if last is not None and now <= last:
            now = last + _STAMP_STEP
        self._last_observed[device_id] = now
        return now

    async def _emit(self, report: StateReport) -> None:
        if self.lifecycle.state in _SILENCED:
            return  # no report after stop
        for listener in self._listeners:
            await listener(report)
