"""S2-05 application lifecycle: F12 (partial startup cleanup), F13 (ordered shutdown), startup
ordering, realtime consistency during the initial synchronization and restart reconciliation.

In-memory stores wrapped to count and order calls; fake managed gateways injected through
``create_app(gateway_factories=...)``. No database, no network, no device. PostgreSQL worker
behaviour on close is covered in ``test_s2_lifecycle_pg.py``.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

import smarthome.api.main as main_module
from smarthome.bootstrap import StartupError
from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.membership import StaticMembershipSource
from smarthome.control.policy import Origin
from smarthome.core.config import Settings
from smarthome.demo_home import GATEWAY_ID, HOME_ID, INITIAL_STATE, build_demo_config
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.config import ConfigInvalidError, Violation
from smarthome.domain.models import GatewayConnection
from smarthome.gateway.factory import simulator_factory
from smarthome.gateway.lifecycle import GatewayFailure, GatewayFatalError, GatewayState
from smarthome.gateway.simulator import SimulatorGateway
from smarthome.persistence.base import InstanceLockError
from smarthome.persistence.config_store import MemoryHomeConfigStore
from smarthome.persistence.memory import MemoryCommandStore

OWNER = {"X-Dev-User": "user-owner"}
DEVICES = f"/api/v1/homes/{HOME_ID}/devices"
SECOND_GATEWAY = "sim-garage"  # a second simulated gateway owning one demo device
MOVED_DEVICE = "dev-living-curtain"


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "dev_identity_enabled": True,
        "sim_latency_s": 0.02,
        "verify_timeout_s": 2.0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


class Journal:
    def __init__(self) -> None:
        self.entries: list[str] = []

    def add(self, name: str) -> None:
        self.entries.append(name)

    def count(self, name: str) -> int:
        return self.entries.count(name)


class CountingStore(MemoryCommandStore):
    def __init__(self, journal: Journal, fail_lock: bool = False) -> None:
        super().__init__()
        self.journal = journal
        self.fail_lock = fail_lock

    async def acquire_instance_lock(self) -> None:
        self.journal.add("store.lock")
        if self.fail_lock:
            raise InstanceLockError("another instance is already using this database")

    async def close(self) -> None:
        self.journal.add("store.close")


class CountingConfigStore(MemoryHomeConfigStore):
    def __init__(self, journal: Journal, configs, invalid: bool = False) -> None:  # noqa: ANN001
        super().__init__(configs)
        self.journal = journal
        self.invalid = invalid

    async def load_all(self):  # noqa: ANN201
        if self.invalid:
            raise ConfigInvalidError([Violation("BAD_FOOTPRINT", "bad", "room-x")])
        return await super().load_all()

    async def close(self) -> None:
        self.journal.add("config.close")


class CountingAuthStore:
    def __init__(self, journal: Journal) -> None:
        self.journal = journal

    def membership_source(self) -> StaticMembershipSource:
        return StaticMembershipSource(build_demo_config()[1])

    async def close(self) -> None:
        self.journal.add("auth.close")


def two_gateway_config():  # noqa: ANN201
    """The demo home with one device moved to a second simulated gateway."""
    config, _ = build_demo_config()
    second = GatewayConnection(
        id=SECOND_GATEWAY, home_id=HOME_ID, kind="simulator", name="Garage simulator"
    )
    devices = tuple(
        d.model_copy(update={"gateway": SECOND_GATEWAY}) if d.id == MOVED_DEVICE else d
        for d in config.devices
    )
    return config.model_copy(update={"gateways": (*config.gateways, second), "devices": devices})


@pytest.fixture
def journal(monkeypatch: pytest.MonkeyPatch) -> Iterator[Journal]:
    """Patch resource openers so every acquisition and release is journaled."""
    log = Journal()
    state: dict[str, object] = {"configs": [build_demo_config()[0]]}

    async def open_store(_settings: Settings) -> CountingStore:
        log.add("store.open")
        if state.get("fail") == "store":
            raise OSError("cannot open store")
        store = state.get("store") or CountingStore(log, fail_lock=state.get("fail") == "lock")
        store.journal = log  # type: ignore[attr-defined]
        return store  # type: ignore[return-value]

    async def open_config_store(_settings: Settings) -> CountingConfigStore:
        log.add("config.open")
        if state.get("fail") == "config":
            raise OSError("cannot open config store")
        return CountingConfigStore(log, state["configs"], invalid=state.get("fail") == "invalid")

    class AuthOpener:
        @staticmethod
        async def open(_dsn: str) -> CountingAuthStore:
            log.add("auth.open")
            if state.get("fail") == "auth":
                raise OSError("cannot open auth store")
            return CountingAuthStore(log)

    monkeypatch.setattr(main_module, "open_store", open_store)
    monkeypatch.setattr(main_module, "open_config_store", open_config_store)
    monkeypatch.setattr(main_module, "PostgresAuthStore", AuthOpener)
    log.state = state  # type: ignore[attr-defined]
    yield log


def _set(journal: Journal, **values: object) -> None:
    journal.state.update(values)  # type: ignore[attr-defined]


# ---- F12: partial startup cleanup --------------------------------------------------------

RESOURCES = ["store.close", "config.close", "auth.close"]


@pytest.mark.parametrize(
    ("fail", "error", "acquired"),
    [
        ("store", OSError, []),
        ("config", OSError, ["store.close"]),
        ("auth", OSError, ["store.close", "config.close"]),
        # The instance lock is taken before any other data store is opened (exclusive ownership
        # first), so a refused lock releases only the command store it had opened.
        ("lock", InstanceLockError, ["store.close"]),
        ("invalid", StartupError, RESOURCES),
    ],
)
def test_failed_resource_step_releases_exactly_what_was_acquired(
    journal: Journal, fail: str, error: type[Exception], acquired: list[str]
) -> None:
    _set(journal, fail=fail)
    # A dummy DSN makes the lifespan open the (patched) auth store; nothing connects.
    app = main_module.create_app(settings(database_url="postgresql://u@127.0.0.1:1/x"))
    with pytest.raises(error), TestClient(app):
        pass
    for name in RESOURCES:
        assert journal.count(name) == (1 if name in acquired else 0), (name, journal.entries)
    # Reverse order of acquisition.
    closes = [e for e in journal.entries if e.endswith(".close")]
    assert closes == list(reversed(acquired))


def _boom(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError("injected failure")


async def _aboom(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError("injected failure")


@pytest.mark.parametrize(
    "target",
    [
        "build_control",  # creating ControlService
        "hydrate_realtime",  # hydrating the realtime projection
        "RealtimeService.start",  # starting the scheduler
        "WsAuthService.start",  # starting the WebSocket revalidation scheduler
    ],
)
def test_failure_after_gateways_exist_stops_them_and_closes_every_store(
    journal: Journal, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    sims: list[SimulatorGateway] = []

    def recording_factory(conn, devices, context):  # noqa: ANN001, ANN202
        sim = simulator_factory(conn, devices, context)
        sims.append(sim)  # type: ignore[arg-type]
        return sim

    if target == "build_control":
        monkeypatch.setattr(main_module, "build_control", _boom)
    elif target == "hydrate_realtime":
        monkeypatch.setattr(main_module, "hydrate_realtime", _aboom)
    elif target == "RealtimeService.start":
        from smarthome.realtime.service import RealtimeService

        monkeypatch.setattr(RealtimeService, "start", _boom)
    else:
        from smarthome.api.ws_security import WsAuthService

        monkeypatch.setattr(WsAuthService, "start", _boom)
    app = main_module.create_app(settings(), gateway_factories={"simulator": recording_factory})
    with pytest.raises(RuntimeError, match="injected"), TestClient(app):
        pass
    assert journal.count("store.close") == 1 and journal.count("config.close") == 1
    assert sims and all(s.lifecycle.state is GatewayState.STOPPED for s in sims)
    assert all(s.sent == [] for s in sims)


def test_gateway_start_failure_stops_started_gateways_and_closes_stores(
    journal: Journal,
) -> None:
    _set(journal, configs=[two_gateway_config()])
    sims: list[SimulatorGateway] = []

    def factory(conn, devices, context):  # noqa: ANN001, ANN202
        sim = simulator_factory(conn, devices, context)
        sims.append(sim)  # type: ignore[arg-type]
        if conn.id == SECOND_GATEWAY:

            async def fatal_start() -> None:
                raise GatewayFatalError(conn.id, GatewayFailure.AUTH_INVALID, "refused")

            sim.start = fatal_start  # type: ignore[method-assign]
        return sim

    app = main_module.create_app(settings(), gateway_factories={"simulator": factory})
    with pytest.raises(StartupError, match="AUTH_INVALID"), TestClient(app):
        pass
    assert journal.count("store.close") == 1 and journal.count("config.close") == 1
    assert {s.lifecycle.state for s in sims} == {GatewayState.STOPPED}


# ---- F13: ordered shutdown ---------------------------------------------------------------


def test_shutdown_runs_in_the_documented_order_and_each_step_once(
    journal: Journal, monkeypatch: pytest.MonkeyPatch
) -> None:
    from smarthome.api.routes.stream import StreamRegistry
    from smarthome.api.ws_security import WsAuthService
    from smarthome.control.execution import ControlService
    from smarthome.gateway.lifecycle import GatewaySupervisor
    from smarthome.realtime.service import RealtimeService

    def spy(cls: type, name: str, label: str) -> None:
        original = getattr(cls, name)
        if name in {"close_admission"}:

            def sync_wrapper(self, *a, **k):  # noqa: ANN001, ANN002, ANN003, ANN202
                journal.add(label)
                return original(self, *a, **k)

            monkeypatch.setattr(cls, name, sync_wrapper)
            return

        async def wrapper(self, *a, **k):  # noqa: ANN001, ANN002, ANN003, ANN202
            journal.add(label)
            return await original(self, *a, **k)

        monkeypatch.setattr(cls, name, wrapper)

    spy(ControlService, "close_admission", "control.close_admission")
    spy(GatewaySupervisor, "close_admission", "gateways.close_admission")
    spy(WsAuthService, "stop", "ws_auth.stop")
    spy(StreamRegistry, "drain", "streams.drain")
    spy(RealtimeService, "stop", "realtime.stop")
    spy(ControlService, "shutdown", "control.shutdown")
    spy(GatewaySupervisor, "stop_all", "gateways.stop_all")
    from smarthome.persistence.plan_store import MemoryPlanStore
    from smarthome.persistence.scene_store import MemorySceneStore

    spy(MemoryPlanStore, "close", "plans.close")
    # The scene, plan, interaction and quota stores stay in memory so the fake database address is
    # never dialled; the real stores are covered by the PostgreSQL tests.

    async def memory_scene_store(_settings: object) -> MemorySceneStore:
        return MemorySceneStore()

    async def memory_plan_store(_settings: object) -> MemoryPlanStore:
        return MemoryPlanStore()

    from smarthome.persistence.ai_interaction_store import MemoryInteractionStore

    spy(MemoryInteractionStore, "close", "interactions.close")

    async def memory_interaction_store(_settings: object) -> MemoryInteractionStore:
        return MemoryInteractionStore()

    monkeypatch.setattr(main_module, "open_scene_store", memory_scene_store)
    monkeypatch.setattr(main_module, "open_plan_store", memory_plan_store)
    from smarthome.agent.quota import MemoryQuotaStore

    spy(MemoryQuotaStore, "close", "quota.close")

    async def memory_quota_store(_settings: object) -> MemoryQuotaStore:
        return MemoryQuotaStore()

    from smarthome.persistence.preference_store import MemoryPreferenceStore

    spy(MemoryPreferenceStore, "close", "preferences.close")

    async def memory_preference_store(_settings: object) -> MemoryPreferenceStore:
        return MemoryPreferenceStore()

    monkeypatch.setattr(main_module, "open_interaction_store", memory_interaction_store)
    monkeypatch.setattr(main_module, "open_quota_store", memory_quota_store)
    monkeypatch.setattr(main_module, "open_preference_store", memory_preference_store)
    app = main_module.create_app(settings(database_url="postgresql://u@127.0.0.1:1/x"))
    with TestClient(app):
        journal.entries.clear()
    assert journal.entries == [
        "control.close_admission",
        "gateways.close_admission",
        "ws_auth.stop",
        "streams.drain",
        "realtime.stop",
        "quota.close",
        "interactions.close",
        "preferences.close",
        "plans.close",
        "control.shutdown",
        "gateways.stop_all",
        "auth.close",
        "config.close",
        "store.close",
    ]


def test_command_in_flight_at_shutdown_is_kept_for_recovery_and_never_resent(
    journal: Journal,
) -> None:
    store = CountingStore(journal)
    _set(journal, store=store)
    app = main_module.create_app(settings(sim_latency_s=5.0, verify_timeout_s=30.0))
    with TestClient(app) as client:
        sim = client.app.state.control.gateways[GATEWAY_ID]  # type: ignore[attr-defined]
        body = client.post(
            f"/api/v1/homes/{HOME_ID}/commands",
            headers=OWNER,
            json={"device_id": "dev-living-light", "capability": "on_off", "value": True},
        ).json()
        assert body["status"] == "dispatched"
        command_id = body["id"]
    # After shutdown: the delayed simulator report was cancelled, the verification task was
    # cancelled, the row stays DISPATCHED so the next start marks it INTERRUPTED.
    assert sim.lifecycle.state is GatewayState.STOPPED and not sim._tasks
    assert len(sim.sent) == 1
    record = store._commands[command_id]
    assert record.status is CommandStatus.DISPATCHED
    assert journal.count("store.close") == 1


def test_new_commands_are_refused_once_shutdown_begins(journal: Journal) -> None:
    app = main_module.create_app(settings())
    with TestClient(app) as client:
        control = client.app.state.control  # type: ignore[attr-defined]
        control.close_admission()
        resp = client.post(
            f"/api/v1/homes/{HOME_ID}/commands",
            headers=OWNER,
            json={"device_id": "dev-living-light", "capability": "on_off", "value": True},
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "SERVICE_STOPPING"
        assert client.app.state.control.gateways[GATEWAY_ID].sent == []  # type: ignore[attr-defined]


# ---- startup ordering, realtime consistency, reconciliation ------------------------------


def test_initial_synchronization_reaches_the_hydrated_projection(journal: Journal) -> None:
    app = main_module.create_app(settings())
    with TestClient(app) as client:
        state = client.app.state  # type: ignore[attr-defined]
        assert [s.state for s in state.gateways.statuses()] == [GatewayState.READY]
        attachment = client.portal.call(state.hub.attach, HOME_ID, "test-session")  # type: ignore[union-attr]
        snapshot = attachment.snapshot
        by_id = {d.id: d for d in snapshot.data.devices}
        light = by_id["dev-living-light"]
        brightness = next(c for c in light.capabilities if c.kind == "brightness")
        assert brightness.value == INITIAL_STATE["dev-living-light"][CapabilityKind.BRIGHTNESS]
        for device in state.control.home_devices(HOME_ID):
            assert by_id[device.id] == state.control.public_device_view(device)
        assert snapshot.data.alerts == ()
        client.portal.call(attachment.subscription.release)  # type: ignore[union-attr]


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
        status=CommandStatus.DISPATCHING,
        created_at=now,
        updated_at=now,
    )


class LateGateway(SimulatorGateway):
    """Simulated gateway that does not synchronize within the startup budget."""

    async def start(self) -> None:
        self.lifecycle.transition(GatewayState.STARTING)
        self.lifecycle.transition(GatewayState.CONNECTING)
        self.lifecycle.transition(GatewayState.BACKOFF, GatewayFailure.NETWORK_UNAVAILABLE)

    async def synchronize_late(self) -> None:
        for state in (
            GatewayState.CONNECTING,
            GatewayState.AUTHENTICATING,
            GatewayState.SUBSCRIBING,
            GatewayState.SNAPSHOTTING,
        ):
            self.lifecycle.transition(state)
        for device_id, values in self.initial_state.items():
            await self.report(device_id, values)
        self.lifecycle.transition(GatewayState.READY)


def test_mixed_ready_and_offline_gateways_restart_reconciliation_and_late_sync(
    journal: Journal,
) -> None:
    store = CountingStore(journal)
    for row in (
        _left_behind("c-ready", "dev-living-light", CapabilityKind.BRIGHTNESS, 80),
        _left_behind("c-offline", MOVED_DEVICE, CapabilityKind.POSITION, 100),
    ):
        store._commands[row.id] = row
    _set(journal, store=store, configs=[two_gateway_config()])
    late: list[LateGateway] = []

    def factory(conn, devices, context):  # noqa: ANN001, ANN202
        if conn.id != SECOND_GATEWAY:
            return simulator_factory(conn, devices, context)
        own = {d.id for d in devices}
        gw = LateGateway(
            latency_s=0.01,
            gateway_id=conn.id,
            initial_state={k: v for k, v in INITIAL_STATE.items() if k in own},
        )
        late.append(gw)
        return gw

    app = main_module.create_app(
        settings(),
        gateway_factories={"simulator": factory},
        gateway_options={"sync_budget_s": 0.2},
    )
    with TestClient(app) as client:
        state = client.app.state  # type: ignore[attr-defined]
        statuses = {s.gateway_id: s.state for s in state.gateways.statuses()}
        assert statuses == {GATEWAY_ID: GatewayState.READY, SECOND_GATEWAY: GatewayState.BACKOFF}
        codes = {
            cid: [r["code"] for r in client.get(
                f"/api/v1/homes/{HOME_ID}/commands/{cid}", headers=OWNER).json()["reasons"]]
            for cid in ("c-ready", "c-offline")
        }  # fmt: skip
        assert codes == {
            "c-ready": ["SERVER_RESTARTED", "STATE_MATCHES_AFTER_RESTART"],
            "c-offline": ["SERVER_RESTARTED", "STATE_UNKNOWN_AFTER_RESTART"],
        }
        devices = {d["id"]: d for d in client.get(DEVICES, headers=OWNER).json()}
        assert devices[MOVED_DEVICE]["connectivity"] == "offline"
        assert devices["dev-living-light"]["connectivity"] == "online"
        sub = client.portal.call(state.hub.attach, HOME_ID, "s1")  # type: ignore[union-attr]
        alerts = {(a.code, a.id) for a in sub.snapshot.data.alerts}
        assert ("GATEWAY_OFFLINE", f"gateway-offline-{SECOND_GATEWAY}") in alerts
        assert ("DEVICE_UNAVAILABLE", f"device-unavailable-{MOVED_DEVICE}") in alerts
        assert not any(a.code == "GATEWAY_OFFLINE" and GATEWAY_ID in a.id
                       for a in sub.snapshot.data.alerts)  # fmt: skip
        resp = client.post(
            f"/api/v1/homes/{HOME_ID}/commands",
            headers=OWNER,
            json={"device_id": MOVED_DEVICE, "capability": "position", "value": 10},
        ).json()
        assert resp["status"] == "rejected"  # offline/unavailable: nothing sent
        assert late[0].sent == []

        # Late synchronization: the alert resolves, the device returns through its own
        # reports, the interrupted command keeps its single reconciliation result.
        client.portal.call(late[0].synchronize_late)  # type: ignore[union-attr]
        assert state.gateways.available(SECOND_GATEWAY)
        assert state.control.gateway_alerts(HOME_ID) == []
        devices = {d["id"]: d for d in client.get(DEVICES, headers=OWNER).json()}
        assert devices[MOVED_DEVICE]["connectivity"] == "online"
        body = client.get(f"/api/v1/homes/{HOME_ID}/commands/c-offline", headers=OWNER).json()
        assert body["status"] == "interrupted"
        assert [r["code"] for r in body["reasons"]][-1] == "STATE_UNKNOWN_AFTER_RESTART"
        frames = client.portal.call(_drain, sub.subscription)  # type: ignore[union-attr]
        resolved = [f for f in frames if f["type"] == "safety.alert"]
        changes = {(f["data"]["alert"]["code"], f["data"]["alert"]["state"]) for f in resolved}
        assert ("GATEWAY_OFFLINE", "resolved") in changes
        assert ("DEVICE_UNAVAILABLE", "resolved") in changes
        client.portal.call(sub.subscription.release)  # type: ignore[union-attr]
    gateways = [late[0], *[g for g in app.state.control.gateways.values() if g is not late[0]]]
    assert all(not g.sent for g in gateways)  # restart never resends


def _drain(subscription) -> list[dict]:  # noqa: ANN001
    import json

    frames = []
    while (frame := subscription.begin_delivery()) is not None:
        frames.append(json.loads(frame))
        subscription.complete_delivery()
    return frames


def test_report_listener_is_registered_before_any_gateway_starts(
    journal: Journal, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []
    original_init = main_module.build_control

    def tracking_build_control(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        control = original_init(*args, **kwargs)
        order.append("control-created")
        return control

    def factory(conn, devices, context):  # noqa: ANN001, ANN202
        sim = simulator_factory(conn, devices, context)
        original_start = sim.start

        async def start() -> None:
            order.append(f"start:{len(sim._listeners)}")
            await original_start()

        sim.start = start  # type: ignore[method-assign]
        return sim

    monkeypatch.setattr(main_module, "build_control", tracking_build_control)
    app = main_module.create_app(settings(), gateway_factories={"simulator": factory})
    with TestClient(app):
        pass
    assert order == ["control-created", "start:1"]
