"""Idempotency-key binding used by duplicate approval reuse (M-02), on both command stores.

``bind_key`` attaches a key to an existing command. An unexpired binding is returned unchanged,
an expired one is rebound, and a key is scoped to its home and actor. The Postgres variant needs
SMARTHOME_TEST_DATABASE_URL (see tests/conftest.py) and is skipped otherwise.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.policy import Origin, Reason
from smarthome.domain.capabilities import CapabilityKind
from smarthome.persistence.memory import MemoryCommandStore
from smarthome.persistence.postgres import PostgresCommandStore

HOME = "home-a"
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)


def _record(command_id: str, key: str | None) -> CommandRecord:
    return CommandRecord(
        id=command_id,
        home_id=HOME,
        device_id="dev-front-lock",
        capability=CapabilityKind.LOCK,
        value="unlocked",
        actor_id="user-member",
        origin=Origin.UI,
        status=CommandStatus.AWAITING_CONFIRMATION,
        idempotency_key=key,
        created_at=NOW,
        updated_at=NOW,
    )


async def _exercise(store) -> None:
    await store.create(_record("cmd-1", None), None, None, NOW)
    await store.create(_record("cmd-2", "key-a"), "fp-a", LATER, NOW)

    # A free key is bound to the given command and reports nothing.
    assert await store.bind_key(HOME, "user-member", "key-b", "fp-b", "cmd-1", LATER, NOW) is None
    # The bound key now replays cmd-1 with its own fingerprint, not the new caller's.
    hit = await store.bind_key(HOME, "user-member", "key-b", "fp-c", "cmd-2", LATER, NOW)
    assert hit is not None
    assert hit.record.id == "cmd-1" and hit.fingerprint == "fp-b"
    # An unexpired key created by create is never rebound by bind_key.
    kept = await store.bind_key(HOME, "user-member", "key-a", "fp-z", "cmd-1", LATER, NOW)
    assert kept is not None and kept.record.id == "cmd-2" and kept.fingerprint == "fp-a"

    # Scope: another actor or another home does not see the key.
    assert await store.bind_key(HOME, "user-other", "key-b", "fp-b", "cmd-2", LATER, NOW) is None
    assert (
        await store.bind_key("home-b", "user-member", "key-b", "fp-b", "cmd-2", LATER, NOW) is None
    )

    # Expired: the binding is rebound to the new command.
    after = LATER + timedelta(seconds=1)
    assert await store.bind_key(HOME, "user-member", "key-b", "fp-d", "cmd-2", LATER, after) is None
    rebound = await store.bind_key(HOME, "user-member", "key-b", "fp-e", "cmd-1", LATER, NOW)
    assert rebound is not None
    assert rebound.record.id == "cmd-2" and rebound.fingerprint == "fp-d"


async def _awaiting_row_round_trip(store) -> None:
    """An awaiting request is written in its final state, with its reason and expiry (M-02)."""
    record = _record("cmd-awaiting", None)
    record.reasons = [Reason(code="CONFIRMATION_REQUIRED", message="Cần chủ nhà xác nhận.")]
    record.confirmation_expires_at = LATER
    await store.create(record, None, None, NOW)
    stored = await store.get("cmd-awaiting")
    assert stored is not None
    assert stored.status is CommandStatus.AWAITING_CONFIRMATION
    assert [r.code for r in stored.reasons] == ["CONFIRMATION_REQUIRED"]
    assert stored.confirmation_expires_at == LATER


def test_awaiting_row_round_trip_on_the_memory_store() -> None:
    asyncio.run(_awaiting_row_round_trip(MemoryCommandStore()))


def test_awaiting_row_round_trip_on_the_postgres_store(pg_dsn: str) -> None:
    async def body() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        try:
            await _awaiting_row_round_trip(store)
        finally:
            await store.close()

    asyncio.run(body())


def test_bind_key_on_the_memory_store() -> None:
    asyncio.run(_exercise(MemoryCommandStore()))


def test_bind_key_on_the_postgres_store(pg_dsn: str) -> None:
    async def body() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        try:
            await _exercise(store)
        finally:
            await store.close()

    asyncio.run(body())
