"""S2-05: managed gateway lifecycle, supervisor, simulator lifecycle and ControlService gates.

Fake managed gateways and fake clocks only; no network, no Home Assistant, no device.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import pytest

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.execution import ControlService, ServiceStoppingError
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.demo_home import GATEWAY_ID, HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.domain.models import Device, GatewayConnection
from smarthome.domain.state import Connectivity, DisplayStatus, Source
from smarthome.gateway.base import GatewayError, ReportListener, StateReport
from smarthome.gateway.factory import default_factories, simulator_factory
from smarthome.gateway.lifecycle import (
    GatewayContext,
    GatewayFailure,
    GatewayFatalError,
    GatewayLifecycle,
    GatewayState,
    GatewayStatus,
    GatewaySupervisor,
    IllegalTransitionError,
)
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.memory import MemoryCommandStore

S = GatewayState
MEMBER = Actor(user_id="user-member", home_id=HOME_ID, role=Role.MEMBER)
LIGHT_ON = CommandRequest(
    device_id="dev-living-light", capability=CapabilityKind.ON_OFF, value=True
)


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


# ---- fakes -------------------------------------------------------------------------------


class FakeClock:
    """Monotonic fake shared by the supervisor and the fake gateways."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeGateway:
    """A managed gateway whose behaviour each test scripts. Never touches a network."""

    name = "fake"

    def __init__(
        self,
        gateway_id: str,
        *,
        mode: str = "ready",
        start_cost_s: float = 0.0,
        clock: FakeClock | None = None,
        gate: asyncio.Event | None = None,
        stop_hangs: bool = False,
    ) -> None:
        self.gateway_id = gateway_id
        self.lifecycle = GatewayLifecycle(gateway_id)
        self.mode = mode
        self.start_cost_s = start_cost_s
        self.clock = clock
        self.gate = gate
        self.stop_hangs = stop_hangs
        self.listeners: list[ReportListener] = []
        self.sent: list[tuple[str, object]] = []
        self.calls: list[str] = []
        self.wait_timeouts: list[float] = []
        self._task: asyncio.Task[None] | None = None

    def subscribe(self, listener: ReportListener) -> None:
        self.listeners.append(listener)

    async def send(self, device, kind, value, correlation_id):  # noqa: ANN001, ANN201
        self.sent.append((device.id, value))
        return None

    async def start(self) -> None:
        self.calls.append("start")
        if self.clock is not None:
            self.clock.now += self.start_cost_s
        if self.gate is not None:
            await self.gate.wait()
        self.lifecycle.transition(S.STARTING)
        if self.mode == "fatal-config":
            self.lifecycle.transition(S.STOPPED, GatewayFailure.CONFIG_INVALID)
            raise GatewayFatalError(self.gateway_id, GatewayFailure.CONFIG_INVALID, "bad")
        self.lifecycle.transition(S.CONNECTING)
        self._task = asyncio.ensure_future(self._connect())

    async def _connect(self) -> None:
        await asyncio.sleep(0)
        if self.mode == "ready":
            self.lifecycle.transition(S.AUTHENTICATING)
            self.lifecycle.transition(S.SUBSCRIBING)
            self.lifecycle.transition(S.SNAPSHOTTING)
            self.lifecycle.transition(S.READY)
        elif self.mode == "auth-invalid":
            self.lifecycle.transition(S.AUTHENTICATING)
            self.lifecycle.transition(S.AUTH_FAILED, GatewayFailure.AUTH_INVALID)
        elif self.mode == "network-down":
            self.lifecycle.transition(S.BACKOFF, GatewayFailure.NETWORK_UNAVAILABLE)
        elif self.mode == "hang":
            await asyncio.Event().wait()  # stays CONNECTING until stopped

    async def become_ready(self, reports: list[StateReport] = ()) -> None:  # type: ignore[assignment]
        """Late synchronization after the startup budget (BACKOFF/CONNECTING -> READY)."""
        if self.lifecycle.state is S.BACKOFF:
            self.lifecycle.transition(S.CONNECTING)
        self.lifecycle.transition(S.AUTHENTICATING)
        self.lifecycle.transition(S.SUBSCRIBING)
        self.lifecycle.transition(S.SNAPSHOTTING)
        for report in reports:
            for listener in self.listeners:
                await listener(report)
        self.lifecycle.transition(S.READY)

    async def wait_ready(self, timeout: float) -> GatewayState:
        self.wait_timeouts.append(timeout)
        return await self.lifecycle.wait_settled(timeout)

    async def stop(self) -> None:
        self.calls.append("stop")
        if self.lifecycle.state in {S.STOPPED, S.STOPPING}:
            return
        if self.lifecycle.state is S.INACTIVE:
            self.lifecycle.transition(S.STOPPED)
            return
        self.lifecycle.transition(S.STOPPING)
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        if self.stop_hangs:
            await asyncio.sleep(3600)
        self.lifecycle.transition(S.STOPPED)


def conn(
    gid: str, home: str = "home-a", kind: str = "home_assistant", **kw: object
) -> GatewayConnection:
    # Fakes stand in for a managed (network) gateway kind; an unknown kind bypasses validation.
    if kind not in ("simulator", "home_assistant"):
        return GatewayConnection.model_construct(id=gid, home_id=home, kind=kind, name=gid, **kw)
    return GatewayConnection(id=gid, home_id=home, kind=kind, name=gid, **kw)  # type: ignore[arg-type]


class SpySecrets:
    def __init__(self) -> None:
        self.bound: list[str] = []
        self.resolved: list[str] = []

    def bind(self, gateways) -> None:  # noqa: ANN001
        self.bound = [g.id for g in gateways]

    def resolve(self, gateway):  # noqa: ANN001, ANN201
        self.resolved.append(gateway.id)
        raise AssertionError("no secret may be resolved in these tests")


def supervisor_for(
    gateways: dict[str, FakeGateway],
    connections: list[GatewayConnection] | None = None,
    devices: list[Device] = (),  # type: ignore[assignment]
    **kw: object,
) -> tuple[GatewaySupervisor, SpySecrets, list[str]]:
    built: list[str] = []

    def factory(c, devs, ctx):  # noqa: ANN001, ANN202
        built.append(c.id)
        return gateways[c.id]

    secrets = SpySecrets()
    sup = GatewaySupervisor(
        connections or [conn(g) for g in gateways],
        devices,
        {"home_assistant": factory},
        GatewayContext(settings=object(), secrets=secrets, endpoints=object()),
        **kw,  # type: ignore[arg-type]
    )
    return sup, secrets, built


# ---- lifecycle state machine ------------------------------------------------------------


def test_ready_cannot_be_reported_without_synchronization() -> None:
    lifecycle = GatewayLifecycle("g")
    with pytest.raises(IllegalTransitionError):
        lifecycle.transition(S.READY)
    lifecycle.transition(S.STARTING)
    lifecycle.transition(S.CONNECTING)
    with pytest.raises(IllegalTransitionError):
        lifecycle.transition(S.READY)  # skipping auth/subscribe/snapshot
    for state in (S.AUTHENTICATING, S.SUBSCRIBING, S.SNAPSHOTTING, S.READY):
        lifecycle.transition(state)
    assert lifecycle.state is S.READY


@pytest.mark.parametrize(
    "path",
    [
        [S.STARTING],
        [S.STARTING, S.CONNECTING],
        [S.STARTING, S.CONNECTING, S.BACKOFF],
        [S.STARTING, S.CONNECTING, S.AUTHENTICATING, S.AUTH_FAILED],
        [S.STARTING, S.SNAPSHOTTING, S.READY, S.DEGRADED],
    ],
)
def test_every_active_state_can_stop(path: list[GatewayState]) -> None:
    lifecycle = GatewayLifecycle("g")
    for state in path:
        lifecycle.transition(state)
    lifecycle.transition(S.STOPPING)
    lifecycle.transition(S.STOPPED)
    with pytest.raises(IllegalTransitionError):
        lifecycle.transition(S.STARTING)  # STOPPED is final


def test_auth_failed_never_retries_automatically() -> None:
    lifecycle = GatewayLifecycle("g")
    for state in (S.STARTING, S.CONNECTING, S.AUTHENTICATING):
        lifecycle.transition(state)
    lifecycle.transition(S.AUTH_FAILED, GatewayFailure.AUTH_INVALID)
    for state in (S.CONNECTING, S.BACKOFF, S.READY):
        with pytest.raises(IllegalTransitionError):
            lifecycle.transition(state)
    assert lifecycle.failure is GatewayFailure.AUTH_INVALID


def test_wait_settled_returns_ready_times_out_or_raises_on_auth_failure() -> None:
    async def body() -> None:
        ready = FakeGateway("a")
        await ready.start()
        assert await ready.wait_ready(1.0) is S.READY
        hang = FakeGateway("b", mode="hang")
        await hang.start()
        assert await hang.wait_ready(0.01) is S.CONNECTING  # not ready, not fatal
        down = FakeGateway("c", mode="network-down")
        await down.start()
        await asyncio.sleep(0)
        assert await down.wait_ready(0.01) is S.BACKOFF
        bad = FakeGateway("d", mode="auth-invalid")
        await bad.start()
        with pytest.raises(GatewayFatalError) as caught:
            await bad.wait_ready(1.0)
        assert caught.value.failure is GatewayFailure.AUTH_INVALID
        for gw in (hang, down, bad):
            await gw.stop()

    run(body)


# ---- supervisor --------------------------------------------------------------------------


def test_factory_follows_database_kind_and_disabled_gateways_are_never_built() -> None:
    async def body() -> None:
        gws = {"a": FakeGateway("a"), "b": FakeGateway("b")}
        sup, secrets, built = supervisor_for(gws, [conn("a"), conn("b", enabled=False)])
        assert set(sup.build()) == {"a"} and built == ["a"]
        assert sup.status("b").state is S.DISABLED  # type: ignore[union-attr]
        assert secrets.bound == ["a"] and secrets.resolved == []
        assert await sup.start_all() == frozenset({"a"})
        assert gws["b"].calls == []  # no start, no network activity
        assert sup.available("a") and not sup.available("b")
        await sup.stop_all()

    run(body)


def test_unknown_kind_and_cross_home_bindings_fail_closed() -> None:
    gw = {"a": FakeGateway("a")}
    sup, _, _ = supervisor_for(gw, [conn("a", kind="zigbee")])
    with pytest.raises(GatewayFatalError, match="ADAPTER_NOT_IMPLEMENTED"):
        sup.build()
    sup, _, _ = supervisor_for(gw, [conn("a", "home-a"), conn("a", "home-b")])
    with pytest.raises(GatewayFatalError, match="GATEWAY_ID_REUSED"):
        sup.build()
    _, _, devices = build_demo_home()
    foreign = devices[0].model_copy(update={"gateway": "a", "home_id": "home-b"})
    sup, _, _ = supervisor_for(gw, [conn("a", "home-a")], [foreign])
    with pytest.raises(GatewayFatalError, match="CONFIG_INVALID"):
        sup.build()


def test_at_most_four_gateways_start_at_once() -> None:
    async def body() -> None:
        gate = asyncio.Event()
        gws = {f"g{i}": FakeGateway(f"g{i}", gate=gate) for i in range(10)}
        sup, _, _ = supervisor_for(gws)
        sup.build()
        task = asyncio.ensure_future(sup.start_all())
        for _ in range(20):
            await asyncio.sleep(0)
        assert sum(1 for g in gws.values() if g.calls) == 4  # the rest wait for a slot
        gate.set()
        assert await task == frozenset(gws)
        assert sup.max_concurrent_starts == 4
        await sup.stop_all()

    run(body)


def test_startup_budget_is_shared_not_per_gateway() -> None:
    """Five gateways, one start slot, each start costing 10 s of the fake monotonic clock:
    the waits get what is left of one 30 s budget (20, 10, 0, 0, 0), never 30 s each."""

    async def body() -> None:
        clock = FakeClock()
        gws = {
            f"g{i}": FakeGateway(f"g{i}", mode="hang", start_cost_s=10, clock=clock)
            for i in range(5)
        }
        sup, _, _ = supervisor_for(gws, start_concurrency=1, monotonic=clock, sync_budget_s=30)
        sup.build()
        # wait_settled itself uses the event loop clock; shrink real waiting to keep the test
        # fast while asserting the budgets handed out by the supervisor.
        for gw in gws.values():
            original = gw.wait_ready

            async def short(timeout: float, _orig=original) -> GatewayState:  # noqa: ANN001
                await _orig(timeout)  # records the timeout
                return S.CONNECTING

            gw.wait_ready = short  # type: ignore[method-assign]
            gw.lifecycle.wait_settled = _instant  # type: ignore[method-assign]
        assert await sup.start_all() == frozenset()
        budgets = [gws[f"g{i}"].wait_timeouts[0] for i in range(5)]
        assert budgets == [20, 10, 0, 0, 0]
        await sup.stop_all()

    run(body)


async def _instant(timeout: float) -> GatewayState:
    return S.CONNECTING


def test_network_failure_is_degraded_not_fatal() -> None:
    async def body() -> None:
        gws = {"up": FakeGateway("up"), "down": FakeGateway("down", mode="network-down")}
        sup, _, _ = supervisor_for(gws, sync_budget_s=0.2)
        sup.build()
        assert await sup.start_all() == frozenset({"up"})
        assert sup.status("down").state is S.BACKOFF  # type: ignore[union-attr]
        assert sup.status("down").failure is GatewayFailure.NETWORK_UNAVAILABLE  # type: ignore[union-attr]
        assert sup.available("up") and not sup.available("down")
        await sup.stop_all()

    run(body)


@pytest.mark.parametrize("mode", ["auth-invalid", "fatal-config"])
def test_fatal_gateway_failure_stops_startup_and_every_started_gateway_is_stopped(
    mode: str,
) -> None:
    async def body() -> None:
        gws = {"ok": FakeGateway("ok"), "bad": FakeGateway("bad", mode=mode)}
        gws["slow"] = FakeGateway("slow", mode="hang")
        sup, _, _ = supervisor_for(gws, sync_budget_s=5)
        sup.build()
        with pytest.raises(GatewayFatalError) as caught:
            await sup.start_all()
        assert caught.value.gateway_id == "bad"
        await sup.stop_all()
        assert all(g.lifecycle.state is S.STOPPED for g in gws.values())
        assert all(g.calls.count("stop") == 1 for g in gws.values())

    run(body)


def test_startup_cancellation_leaves_gateways_for_stop_all() -> None:
    async def body() -> None:
        gws = {"a": FakeGateway("a", mode="hang"), "b": FakeGateway("b", mode="hang")}
        sup, _, _ = supervisor_for(gws, sync_budget_s=30)
        sup.build()
        task = asyncio.ensure_future(sup.start_all())
        for _ in range(5):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await sup.stop_all()
        assert {g.lifecycle.state for g in gws.values()} == {S.STOPPED}

    run(body)


def test_stop_all_is_idempotent_bounded_and_closes_admission() -> None:
    async def body() -> None:
        gws = {"a": FakeGateway("a"), "stuck": FakeGateway("stuck", stop_hangs=True)}
        sup, _, _ = supervisor_for(gws, stop_timeout_s=0.05)
        sup.build()
        await sup.start_all()
        sup.close_admission()
        assert not sup.available("a")
        loop = asyncio.get_running_loop()
        started = loop.time()
        await asyncio.gather(sup.stop_all(), sup.stop_all())
        await sup.stop_all()
        assert loop.time() - started < 1.0  # the stuck stop is not awaited forever
        assert gws["a"].calls.count("stop") == 1 and gws["stuck"].calls.count("stop") == 1
        with pytest.raises(RuntimeError):
            await sup.start_all()

    run(body)


def test_status_listener_sees_every_transition_without_secrets() -> None:
    async def body() -> None:
        seen: list[GatewayStatus] = []
        gws = {"a": FakeGateway("a", mode="network-down")}
        sup, _, _ = supervisor_for(gws, on_change=seen.append, sync_budget_s=0.1)
        sup.build()
        await sup.start_all()
        await sup.stop_all()
        states = [s.state for s in seen]
        assert states == [S.INACTIVE, S.STARTING, S.CONNECTING, S.BACKOFF, S.STOPPING, S.STOPPED]
        assert {s.home_id for s in seen} == {"home-a"}

    run(body)


# ---- simulator lifecycle -----------------------------------------------------------------


def _demo_control(sim: SimulatorGateway, **kw: object) -> ControlService:
    home, members, devices = build_demo_home()
    return ControlService(
        [home],
        members,
        devices,
        {GATEWAY_ID: sim},
        verify_timeout_s=5.0,
        dispatch_timeout_s=0.5,
        **kw,  # type: ignore[arg-type]
    )


def test_simulator_start_synchronizes_initial_state_through_scoped_listeners() -> None:
    async def body() -> None:
        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim)  # listeners registered before start
        assert sim.lifecycle.state is S.INACTIVE
        await sim.start()
        assert sim.lifecycle.state is S.READY
        await sim.start()  # idempotent
        view = control.view(control.devices["dev-living-light"])
        cap = next(c for c in view.capabilities if c.kind is CapabilityKind.BRIGHTNESS)
        assert cap.value == 80 and cap.status is DisplayStatus.SIMULATED
        assert cap.source is Source.SIMULATED  # never physical confirmation
        assert sim.sent == []  # starting sends no device command

    run(body)


def test_simulator_stop_cancels_delayed_report_and_refuses_new_commands() -> None:
    async def body() -> None:
        sim = SimulatorGateway(latency_s=0.2, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim)
        await sim.start()
        record = await control.submit(MEMBER, LIGHT_ON)
        assert record.status is CommandStatus.DISPATCHED and len(sim._tasks) == 1
        received: list[StateReport] = []

        async def spy(report: StateReport) -> None:
            received.append(report)

        sim.subscribe(spy)
        await asyncio.gather(sim.stop(), sim.stop())  # idempotent, concurrent
        assert sim.lifecycle.state is S.STOPPED and not sim._tasks
        await asyncio.sleep(0.3)
        assert received == []  # no late report after stop
        with pytest.raises(GatewayError):
            await sim.send(control.devices["dev-living-light"], CapabilityKind.ON_OFF, True, "x")
        assert len(sim.sent) == 1  # nothing resent during shutdown
        await control.shutdown()

    run(body)


def test_simulator_factory_binds_gateway_id_and_its_own_devices_only() -> None:
    _, _, devices = build_demo_home()
    mine = [d for d in devices if d.id == "dev-living-light"]
    ctx = GatewayContext(settings=object(), secrets=object(), endpoints=object(),
                         initial_state=INITIAL_STATE)  # fmt: skip
    sim = simulator_factory(conn("sim-x", kind="simulator"), mine, ctx)
    assert isinstance(sim, SimulatorGateway) and sim.gateway_id == "sim-x"
    assert set(sim.initial_state) == {"dev-living-light"}
    assert set(default_factories()) == {"simulator", "home_assistant"}


# ---- ControlService gates ----------------------------------------------------------------


def test_unavailable_gateway_rejects_before_anything_is_written_or_sent() -> None:
    async def body() -> None:
        store = MemoryCommandStore()
        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        available = {"value": False}
        control = _demo_control(sim, store=store, gateway_available=lambda g: available["value"])
        await sim.start()
        record = await control.submit(MEMBER, LIGHT_ON)
        assert record.status is CommandStatus.REJECTED
        assert [r.code for r in record.reasons] == ["GATEWAY_UNAVAILABLE"]
        assert sim.sent == []
        actions = [e.action for e in await store.list_audit(HOME_ID)]
        assert "command.dispatched" not in actions
        available["value"] = True
        ok = await control.submit(MEMBER, LIGHT_ON)
        assert ok.status is CommandStatus.DISPATCHED and len(sim.sent) == 1
        await control.shutdown()

    run(body)


def test_closed_admission_refuses_commands_and_approvals() -> None:
    async def body() -> None:
        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim)
        await sim.start()
        control.close_admission()
        with pytest.raises(ServiceStoppingError) as caught:
            await control.submit(MEMBER, LIGHT_ON)
        assert caught.value.code == "SERVICE_STOPPING"
        owner = MEMBER.model_copy(update={"role": Role.OWNER, "user_id": "user-owner"})
        with pytest.raises(ServiceStoppingError):
            await control.confirm(owner, "any", True)
        assert sim.sent == []

    run(body)


def test_shutdown_cancels_verification_keeps_the_in_flight_row_and_ignores_late_reports() -> None:
    async def body() -> None:
        store = MemoryCommandStore()
        sim = SimulatorGateway(latency_s=10, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim, store=store)
        await sim.start()
        record = await control.submit(MEMBER, LIGHT_ON)
        assert record.status is CommandStatus.DISPATCHED
        assert await control.shutdown(timeout_s=1.0) == 0
        assert await control.shutdown() == 0  # idempotent
        assert not control._tasks
        stored = await store.get(record.id)
        assert stored is not None and stored.status is CommandStatus.DISPATCHED  # for recovery
        await sim.report("dev-living-light", {CapabilityKind.ON_OFF: True}, record.id)
        assert record.status is CommandStatus.DISPATCHED  # late report ignored
        await sim.stop()
        assert len(sim.sent) == 1

    run(body)


def test_gateway_offline_marks_devices_offline_with_one_alert_and_recovery_resolves_it() -> None:
    async def body() -> None:
        captured = []

        class Sink:
            def capture(self, event) -> None:  # noqa: ANN001
                captured.append(event)

        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim, event_sink=Sink())
        await sim.start()
        captured.clear()
        control.gateway_status_changed(GATEWAY_ID, HOME_ID, False)
        control.gateway_status_changed(GATEWAY_ID, HOME_ID, False)  # deduplicated
        alerts = [e.data.alert for e in captured if e.type == "safety.alert"]
        assert [(a.code, a.state) for a in alerts] == [("GATEWAY_OFFLINE", "active")]
        assert alerts[0].id == f"gateway-offline-{GATEWAY_ID}"
        light = control.view(control.devices["dev-living-light"])
        assert light.connectivity is Connectivity.OFFLINE
        assert {c.status for c in light.capabilities} == {DisplayStatus.OFFLINE}
        assert [a.code for a in control.gateway_alerts(HOME_ID)] == ["GATEWAY_OFFLINE"]
        captured.clear()
        control.gateway_status_changed(GATEWAY_ID, HOME_ID, True)
        alerts = [e.data.alert for e in captured if e.type == "safety.alert"]
        assert [(a.code, a.state) for a in alerts] == [("GATEWAY_OFFLINE", "resolved")]
        assert control.gateway_alerts(HOME_ID) == []
        # Not assumed online: only a synchronization report brings the device back.
        light = control.view(control.devices["dev-living-light"])
        assert light.connectivity is Connectivity.OFFLINE

    run(body)


# ---- interrupted command reconciliation -------------------------------------------------


def _left_behind(command_id: str, device_id: str, kind: CapabilityKind, value) -> CommandRecord:  # noqa: ANN001
    now = datetime(2026, 12, 1, tzinfo=UTC)
    return CommandRecord(
        id=command_id,
        home_id=HOME_ID,
        device_id=device_id,
        capability=kind,
        value=value,
        actor_id="user-member",
        origin=Origin.UI,
        status=CommandStatus.DISPATCHED,
        created_at=now,
        updated_at=now,
        dispatched_at=now,
    )


def test_reconcile_uses_only_synchronized_trusted_state_once_and_never_resends() -> None:
    async def body() -> None:
        store = MemoryCommandStore()
        rows = [
            _left_behind("c-match", "dev-living-light", CapabilityKind.BRIGHTNESS, 80),
            _left_behind("c-differ", "dev-living-light", CapabilityKind.ON_OFF, True),
            _left_behind("c-unsynced", "dev-living-light", CapabilityKind.BRIGHTNESS, 80),
        ]
        for row in rows:
            await store.create(row, None, None, row.created_at)
        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim, store=store)
        recovered = await control.recover()
        assert {r.status for r in recovered} == {CommandStatus.INTERRUPTED}
        await sim.start()
        # Pretend only the last record's gateway did not synchronize in time.
        control._interrupted = [r for r in control._interrupted if r.id != "c-unsynced"]
        await control.reconcile_interrupted({GATEWAY_ID})
        unsynced = next(r for r in recovered if r.id == "c-unsynced")
        control._interrupted = [unsynced]
        await control.reconcile_interrupted(set())
        await control.reconcile_interrupted({GATEWAY_ID})  # nothing left: no duplicate effects
        codes = {r.id: (await store.get(r.id)).reasons[-1].code for r in rows}  # type: ignore[union-attr]
        assert codes == {
            "c-match": "STATE_MATCHES_AFTER_RESTART",
            "c-differ": "STATE_DIFFERS_AFTER_RESTART",
            "c-unsynced": "STATE_UNKNOWN_AFTER_RESTART",
        }
        for row in rows:
            stored = await store.get(row.id)
            assert stored is not None and stored.status is CommandStatus.INTERRUPTED
        audits = [e for e in await store.list_audit(HOME_ID) if e.action == "command.reconciled"]
        assert len(audits) == 3
        assert sim.sent == []
        # A later report never re-reconciles or revives the command.
        await sim.report("dev-living-light", {CapabilityKind.ON_OFF: True})
        assert (await store.get("c-differ")).status is CommandStatus.INTERRUPTED  # type: ignore[union-attr]

    run(body)


def test_reconcile_treats_untrusted_or_offline_state_as_unknown() -> None:
    async def body() -> None:
        store = MemoryCommandStore()
        row = _left_behind("c1", "dev-living-light", CapabilityKind.BRIGHTNESS, 80)
        await store.create(row, None, None, row.created_at)
        sim = SimulatorGateway(latency_s=0.01, gateway_id=GATEWAY_ID, initial_state=INITIAL_STATE)
        control = _demo_control(sim, store=store)
        await control.recover()
        await sim.start()
        control.gateway_status_changed(GATEWAY_ID, HOME_ID, False)  # went offline after sync
        await control.reconcile_interrupted({GATEWAY_ID})
        stored = await store.get("c1")
        assert stored is not None and stored.reasons[-1].code == "STATE_UNKNOWN_AFTER_RESTART"

    run(body)
