"""``seed-living-home`` on PostgreSQL: idempotent provisioning, drift refusal, legacy isolation.

Skipped unless SMARTHOME_TEST_DATABASE_URL is set (see tests/conftest.py). Each test gets a fresh,
migrated database. These tests have not been run in the V6.1 Phase 4 environment because no
PostgreSQL password was configured there; see the V6.1 report.
"""

import asyncio

import pytest
from pydantic import SecretStr

from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID as LEGACY_HOME_ID
from smarthome.domain.models import HomeConfig
from smarthome.living_home import DEVICE_SPECS, LIVING_HOME_ID, build_living_config
from smarthome.persistence.config_store import PostgresHomeConfigStore
from smarthome.persistence.postgres import connect
from smarthome.persistence.seed import SeedRefusedError, seed_demo
from smarthome.persistence.seed_living import seed_living_home


def _settings(dsn: str) -> Settings:
    return Settings(_env_file=None, environment="test", database_url=SecretStr(dsn))


def _stored_version(dsn: str, home_id: str) -> int:
    with connect(dsn) as conn:
        row = conn.execute("SELECT config_version FROM homes WHERE id = %s", (home_id,)).fetchone()
    assert row is not None
    return int(row["config_version"])


async def _stored(dsn: str) -> dict[str, HomeConfig]:
    store = await PostgresHomeConfigStore.open(dsn)
    try:
        return {config.home.id: config for config in await store.load_all()}
    finally:
        await store.close()


def test_provisioning_creates_the_living_home_once(pg_dsn: str) -> None:

    async def run() -> None:
        assert await seed_living_home(_settings(pg_dsn)) == "created"
        assert await seed_living_home(_settings(pg_dsn)) == "exists"
        stored = await _stored(pg_dsn)
        assert len(stored[LIVING_HOME_ID].devices) == len(DEVICE_SPECS) == 20

    asyncio.run(run())


def test_provisioning_leaves_the_legacy_demo_home_unchanged(pg_dsn: str) -> None:

    async def run() -> None:
        await seed_demo(_settings(pg_dsn))
        before = await _stored(pg_dsn)
        await seed_living_home(_settings(pg_dsn))
        after = await _stored(pg_dsn)
        assert before[LEGACY_HOME_ID] == after[LEGACY_HOME_ID]
        assert len(after[LEGACY_HOME_ID].devices) == 10

    asyncio.run(run())


def test_a_drifted_stored_living_home_is_refused_not_rewritten(pg_dsn: str) -> None:

    async def run() -> None:
        await seed_living_home(_settings(pg_dsn))
        config, _members = build_living_config()
        drifted_devices = list(config.devices)
        drifted_devices[0] = drifted_devices[0].model_copy(update={"name": "Đèn đã sửa tay"})
        stored_version = _stored_version(pg_dsn, LIVING_HOME_ID)
        store = await PostgresHomeConfigStore.open(pg_dsn)
        try:
            await store.replace_home(
                config.model_copy(update={"devices": tuple(drifted_devices)}), stored_version
            )
        finally:
            await store.close()
        with pytest.raises(SeedRefusedError):
            await seed_living_home(_settings(pg_dsn))
        stored = await _stored(pg_dsn)
        renamed = {d.id: d.name for d in stored[LIVING_HOME_ID].devices}
        assert renamed[drifted_devices[0].id] == "Đèn đã sửa tay"

    asyncio.run(run())
