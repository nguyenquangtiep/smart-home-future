"""S2-02 lifecycle wiring: hub before ControlService, hydration after recovery, clean shutdown.

No WebSocket route exists yet (S2-04); these tests read the hub status directly.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.policy import Origin
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind
from smarthome.persistence.postgres import PostgresCommandStore
from smarthome.persistence.seed import seed_demo
from smarthome.realtime.hub import HomeState


def settings_for(dsn: str | None = None) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "dev_identity_enabled": True,
        "sim_latency_s": 0.02,
        "verify_timeout_s": 0.3,
    }
    if dsn is not None:
        values["database_url"] = dsn
    return Settings(_env_file=None, **values)


def _record(command_id: str, status: CommandStatus, device: str) -> CommandRecord:
    now = datetime.now(UTC)
    return CommandRecord(
        id=command_id,
        home_id=HOME_ID,
        device_id=device,
        capability=CapabilityKind.ON_OFF,
        value=True,
        actor_id="user-member",
        origin=Origin.UI,
        status=status,
        created_at=now,
        updated_at=now,
        confirmation_expires_at=now + timedelta(minutes=10)
        if status is CommandStatus.AWAITING_CONFIRMATION
        else None,
    )


def test_memory_startup_hydrates_projection_and_shutdown_stops_scheduler() -> None:
    app = create_app(settings_for())
    with TestClient(app, headers={"X-Dev-User": "user-owner"}) as client:
        realtime = app.state.realtime
        status = realtime.hub.status(HOME_ID)
        assert status.state is HomeState.READY and status.seq is not None
        assert realtime.running
        assert client.app.state.control.events is realtime.hub
        # Existing REST behaviour is unchanged.
        assert client.get(f"/api/v1/homes/{HOME_ID}/devices").status_code == 200
    assert not realtime.running
    assert realtime.hub.connection_count == 0


def test_postgres_startup_adopts_awaiting_and_never_revives_unfinished(pg_dsn: str) -> None:
    asyncio.run(seed_demo(settings_for(pg_dsn)))

    async def leave_rows() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        for record in (
            _record("await-1", CommandStatus.AWAITING_CONFIRMATION, "dev-water-heater"),
            _record("run-1", CommandStatus.DISPATCHED, "dev-living-light"),
        ):
            await store.create(record, None, None, record.created_at)
        await store.close()

    asyncio.run(leave_rows())
    app = create_app(settings_for(pg_dsn))
    with TestClient(app):
        control = app.state.control
        hub = app.state.realtime.hub
        assert hub.status(HOME_ID).state is HomeState.READY
        active = control.active_command_summaries(HOME_ID)
        assert [c.id for c in active] == ["await-1"]  # run-1 was interrupted, not revived
        assert active[0].status is CommandStatus.AWAITING_CONFIRMATION


def test_postgres_preload_overflow_keeps_rest_and_marks_realtime_unavailable(pg_dsn: str) -> None:
    asyncio.run(seed_demo(settings_for(pg_dsn)))

    async def backlog() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        for i in range(501):
            record = _record(
                f"await-{i:03}", CommandStatus.AWAITING_CONFIRMATION, "dev-water-heater"
            )
            await store.create(record, None, None, record.created_at)
        await store.close()

    asyncio.run(backlog())
    app = create_app(settings_for(pg_dsn))
    with TestClient(app, headers={"X-Dev-User": "user-owner"}) as client:
        status = app.state.realtime.hub.status(HOME_ID)
        assert (status.state, status.reason) == (HomeState.UNAVAILABLE, "PRELOAD_OVERFLOW")
        assert app.state.control.active_command_summaries(HOME_ID) == []  # nothing truncated
        assert client.get(f"/api/v1/homes/{HOME_ID}/devices").status_code == 200
