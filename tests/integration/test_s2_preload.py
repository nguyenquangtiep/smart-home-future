"""Same bounded preload contract against durable and in-memory stores."""

import asyncio
from datetime import UTC, datetime

import pytest

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.policy import Origin
from smarthome.domain.capabilities import CapabilityKind
from smarthome.persistence.base import PreloadOverflowError
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.persistence.postgres import PostgresCommandStore


def test_postgres_preload_isolated_bounded_and_includes_confirmation(pg_dsn):
    async def body():
        pg = await PostgresCommandStore.open(pg_dsn)
        try:
            for store in (MemoryCommandStore(), pg):
                for i, (home, status) in enumerate(
                    [
                        ("a", CommandStatus.REQUESTED),
                        ("a", CommandStatus.AWAITING_CONFIRMATION),
                        ("b", CommandStatus.REQUESTED),
                        ("a", CommandStatus.SUCCEEDED),
                    ]
                ):
                    record = CommandRecord(
                        id=str(i),
                        home_id=home,
                        device_id=f"d{i}",
                        capability=CapabilityKind.ON_OFF,
                        value=True,
                        actor_id="owner",
                        origin=Origin.UI,
                        status=status,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                    )
                    await store.create(record, None, None, datetime.now(UTC))
                assert {r.id for r in await store.preload_active("a", 2)} == {"0", "1"}
                assert {r.id for r in await store.preload_active("b", 1)} == {"2"}
                assert await store.preload_active("missing", 1) == []
                with pytest.raises(PreloadOverflowError):
                    await store.preload_active("a", 1)
                for limit in (0, 501):
                    with pytest.raises(ValueError):
                        await store.preload_active("a", limit)
        finally:
            await pg.close()

    asyncio.run(body())
