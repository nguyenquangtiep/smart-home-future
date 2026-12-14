"""Migrations 0013 and 0014 on PostgreSQL: the preference store and the AI provenance constraints.

Migration 0014's header lists its constraint names as not verified on a PostgreSQL server in this
repository. This file verifies them by name. Migration 0013 has no other PostgreSQL test. Each test
gets a fresh, migrated database (``pg_dsn``). Synthetic values only. Needs
SMARTHOME_TEST_DATABASE_URL.
"""

import asyncio
from datetime import UTC, datetime

import psycopg
import pytest

from smarthome.control.preferences import COMFORT_KEY
from smarthome.persistence.postgres import connect
from smarthome.persistence.preference_store import PostgresPreferenceStore

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
HOME = "home-x"
USER = "user-x"
GOOD_FINGERPRINT = "0123456789abcdef"


def _seed_home_and_user(conn: psycopg.Connection) -> None:
    conn.execute("INSERT INTO homes (id, name, simulated) VALUES (%s, 'Home X', true)", (HOME,))
    conn.execute(
        "INSERT INTO users (id, email, display_name) VALUES (%s, 'user-x@example.test', 'User X')",
        (USER,),
    )


def _insert_interaction(
    conn: psycopg.Connection, interaction_id: str, fingerprint: str | None, dataset: str | None
) -> None:
    conn.execute(
        "INSERT INTO ai_interactions (home_id, id, actor_user_id, created_at, status, latency_ms,"
        " validation, policy_version, prompt_fingerprint, dataset_version)"
        " VALUES (%s, %s, %s, now(), 'ready', 10, '{}'::jsonb, 'unknown', %s, %s)",
        (HOME, interaction_id, USER, fingerprint, dataset),
    )


# ---- migration 0013: personal preferences -------------------------------------------------------


def test_a_preference_survives_a_restart_and_can_be_paused_and_deleted(pg_dsn: str) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)

    async def scenario() -> None:
        store = await PostgresPreferenceStore.open(pg_dsn)
        try:
            saved = await store.save_explicit(HOME, USER, COMFORT_KEY, 22.5, NOW, 30)
            assert saved.value == 22.5
            assert saved.version == 1
        finally:
            await store.close()

        # A new store (a restart) reads the same value from PostgreSQL.
        reopened = await PostgresPreferenceStore.open(pg_dsn)
        try:
            again = await reopened.get(HOME, USER, COMFORT_KEY)
            assert again is not None and again.value == 22.5
            await reopened.set_saving_paused(HOME, USER, True, NOW)
            assert await reopened.saving_paused(HOME, USER) is True
            deleted = await reopened.delete(HOME, USER, COMFORT_KEY, NOW)
            assert deleted is not None and deleted.value is None
            assert await reopened.list_for(HOME, USER) == []
        finally:
            await reopened.close()

    asyncio.run(scenario())


def test_the_database_rejects_an_unknown_preference_key(pg_dsn: str) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO preferences (id, home_id, subject_user_id, key, value, version,"
                " status, created_at, updated_at, last_renewed_at, expires_at)"
                " VALUES ('p-bad', %s, %s, 'lights.brightness', 1.0, 1, 'active', now(), now(),"
                " now(), now() + interval '30 days')",
                (HOME, USER),
            )


# ---- migration 0014: AI interaction provenance --------------------------------------------------


def test_a_valid_fingerprint_and_dataset_version_are_stored(pg_dsn: str) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)
        _insert_interaction(conn, "ok-1", GOOD_FINGERPRINT, "dataset-2026.12")
        row = conn.execute(
            "SELECT prompt_fingerprint, dataset_version FROM ai_interactions WHERE id = 'ok-1'"
        ).fetchone()
    assert row == {"prompt_fingerprint": GOOD_FINGERPRINT, "dataset_version": "dataset-2026.12"}


def test_a_live_request_keeps_a_null_dataset_version(pg_dsn: str) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)
        _insert_interaction(conn, "live-1", GOOD_FINGERPRINT, None)
        row = conn.execute(
            "SELECT dataset_version FROM ai_interactions WHERE id = 'live-1'"
        ).fetchone()
    assert row == {"dataset_version": None}


@pytest.mark.parametrize(
    "bad_fingerprint",
    ["0123456789ABCDEF", "0123456789abcde", "0123456789abcdeg", "prompt text"],
)
def test_a_fingerprint_must_be_sixteen_lowercase_hex_digits(
    pg_dsn: str, bad_fingerprint: str
) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)
        with pytest.raises(psycopg.errors.CheckViolation) as raised:
            _insert_interaction(conn, "bad-fp", bad_fingerprint, None)
    assert raised.value.diag.constraint_name == "ai_interactions_prompt_fingerprint_check"


@pytest.mark.parametrize("bad_dataset", ["", "x" * 33, "has space"])
def test_a_dataset_version_must_match_the_allowed_pattern(pg_dsn: str, bad_dataset: str) -> None:
    with connect(pg_dsn) as conn:
        _seed_home_and_user(conn)
        with pytest.raises(psycopg.errors.CheckViolation) as raised:
            _insert_interaction(conn, "bad-ds", GOOD_FINGERPRINT, bad_dataset)
    assert raised.value.diag.constraint_name == "ai_interactions_dataset_version_check"
