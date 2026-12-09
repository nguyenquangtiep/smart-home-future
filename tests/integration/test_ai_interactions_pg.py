"""AI interaction registry over PostgreSQL (G1): durable records, database-level links,
household isolation and retention. Needs SMARTHOME_TEST_DATABASE_URL; each test gets a fresh
migrated database.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from auth_helpers import add_second_home, make_stack

from smarthome.agent.interactions import AiInteraction, ValidationSummary
from smarthome.demo_home import HOME_ID
from smarthome.persistence.ai_interaction_store import PostgresInteractionStore

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def _record(home_id: str, interaction_id: str, at: datetime) -> AiInteraction:
    return AiInteraction(
        id=interaction_id,
        home_id=home_id,
        actor_user_id="user-owner",
        created_at=at,
        provider="gemini",
        model="gemini-3.5-flash-lite",
        status="ready",
        error_code=None,
        latency_ms=812,
        input_tokens=120,
        output_tokens=40,
        validation=ValidationSummary(proposed_steps=1, allowed=1, reason_codes=[]),
        policy_version="unknown",
        plan_id=None,
    )


def test_records_survive_a_restart_and_keep_their_usage(pg_dsn: str) -> None:
    async def scenario() -> None:
        first = await PostgresInteractionStore.open(pg_dsn)
        await first.record(_record(HOME_ID, "ai-1", NOW))
        await first.close()

        second = await PostgresInteractionStore.open(pg_dsn)
        try:
            found = await second.get(HOME_ID, "ai-1")
            assert found is not None
            assert (found.input_tokens, found.output_tokens) == (120, 40)
            assert found.validation.allowed == 1
        finally:
            await second.close()

    make_stack(pg_dsn)
    asyncio.run(scenario())


def test_a_plan_link_must_point_at_a_stored_plan(pg_dsn: str) -> None:
    async def scenario() -> None:
        store = await PostgresInteractionStore.open(pg_dsn)
        try:
            await store.record(_record(HOME_ID, "ai-2", NOW))
            # The foreign key refuses a link to a plan that does not exist.
            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                await store.attach_plan(HOME_ID, "ai-2", "no-such-plan")
        finally:
            await store.close()

    make_stack(pg_dsn)
    asyncio.run(scenario())


def test_one_household_never_reads_another_households_records(pg_dsn: str) -> None:
    make_stack(pg_dsn)
    add_second_home(pg_dsn)

    async def scenario() -> None:
        store = await PostgresInteractionStore.open(pg_dsn)
        try:
            await store.record(_record(HOME_ID, "ai-own", NOW))
            await store.record(_record("home-b", "ai-other", NOW))
            items, after = await store.list_interactions(
                HOME_ID, limit=10, status=None, provider=None, before=None
            )
            assert [item.id for item in items] == ["ai-own"] and after is None
            assert await store.get(HOME_ID, "ai-other") is None
        finally:
            await store.close()

    asyncio.run(scenario())


def test_purge_deletes_only_records_older_than_the_cutoff(pg_dsn: str) -> None:
    make_stack(pg_dsn)

    async def scenario() -> None:
        store = await PostgresInteractionStore.open(pg_dsn)
        try:
            await store.record(_record(HOME_ID, "ai-old", NOW - timedelta(days=200)))
            await store.record(_record(HOME_ID, "ai-new", NOW - timedelta(days=5)))
            assert await store.purge(NOW - timedelta(days=180)) == 1
            items, _ = await store.list_interactions(
                HOME_ID, limit=10, status=None, provider=None, before=None
            )
            assert [item.id for item in items] == ["ai-new"]
        finally:
            await store.close()

    asyncio.run(scenario())
