"""Zero-downtime handover: a new instance starts in standby while the old one holds the database.

Render starts the new instance before it stops the old one. The new instance must not run
commands, recovery or the demo seed until it holds the exclusive instance lock, and must still
answer the platform health check so the handover can proceed.
"""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from smarthome.api import main as app_main
from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.persistence.postgres import PostgresCommandStore
from smarthome.persistence.seed import seed_demo

OWNER = {"X-Dev-User": "user-owner"}


def settings_for(dsn: str) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        database_url=dsn,
        sim_latency_s=0.02,
        verify_timeout_s=0.3,
        standby_on_lock=True,
    )


def test_new_instance_waits_in_standby_until_the_old_one_releases_the_lock(
    pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_main, "STANDBY_POLL_S", 0.05)
    asyncio.run(seed_demo(settings_for(pg_dsn)))  # the taking-over instance needs a home
    holder = asyncio.run(_hold_instance_lock(pg_dsn))  # stands in for the previous instance
    try:
        with TestClient(create_app(settings_for(pg_dsn))) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json() == {"status": "standby"}

            refused = client.get("/api/v1/auth/session", headers=OWNER)
            assert refused.status_code == 503
            assert refused.json()["detail"]["code"] == "STARTING"

            assert client.get("/api/v1/homes", headers=OWNER).status_code == 503

            asyncio.run(_release(holder))
            holder = None
            assert _wait_until_ready(client), "the instance never took over the lock"
            assert client.get("/health").json() == {"status": "ok"}
            assert client.get("/api/v1/auth/session", headers=OWNER).status_code != 503
    finally:
        if holder is not None:
            asyncio.run(_release(holder))


async def _hold_instance_lock(dsn: str) -> PostgresCommandStore:
    store = await PostgresCommandStore.open(dsn)
    await store.acquire_instance_lock()
    return store


async def _release(store: PostgresCommandStore) -> None:
    await store.close()


def _wait_until_ready(client: TestClient, timeout_s: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if client.get("/health").json() == {"status": "ok"}:
            return True
        time.sleep(0.05)
    return False
