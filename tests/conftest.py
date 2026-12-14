"""Shared fixtures.

Postgres tests need ``SMARTHOME_TEST_DATABASE_URL`` pointing at a server where the user may create
databases (e.g. ``postgresql://postgres@127.0.0.1:5432/postgres``). Each test gets a fresh,
migrated database that is dropped afterwards. Without the variable those tests are skipped,
unless ``SMARTHOME_REQUIRE_POSTGRES=1`` (set in CI), in which case they fail instead.
"""

import os
import time
import uuid
from collections.abc import Iterator

import psycopg
import pytest

from smarthome.persistence import migrate
from smarthome.persistence.postgres import connect

REQUIRE_POSTGRES = os.environ.get("SMARTHOME_REQUIRE_POSTGRES") == "1"
DROP_RETRY_SECONDS = 30.0


class RedactedDsn(str):
    """A connection string that never shows its password.

    pytest prints fixture values in failure tracebacks, and logs are shared. The value still works
    everywhere a ``str`` is expected; only ``repr`` (what pytest prints) is redacted.
    """

    def __repr__(self) -> str:
        return "'<postgres dsn redacted>'"


def _dsn_for(database: str) -> RedactedDsn:
    assert ADMIN_DSN is not None
    info = psycopg.conninfo.conninfo_to_dict(ADMIN_DSN)
    info["dbname"] = database
    return RedactedDsn(psycopg.conninfo.make_conninfo(**info))


_ADMIN_DSN_RAW = os.environ.get("SMARTHOME_TEST_DATABASE_URL")
ADMIN_DSN = None if _ADMIN_DSN_RAW is None else RedactedDsn(_ADMIN_DSN_RAW)


@pytest.fixture(autouse=True)
def _isolate_llm_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must not depend on a developer's live LLM settings (provider, model or key)."""
    for name in list(os.environ):
        if name.startswith("SMARTHOME_LLM_"):
            monkeypatch.delenv(name)


@pytest.fixture
def empty_pg_dsn(request: pytest.FixtureRequest) -> Iterator[str]:
    """DSN of a brand-new, empty database (no migrations applied)."""
    if ADMIN_DSN is None:
        if REQUIRE_POSTGRES:
            pytest.fail("SMARTHOME_REQUIRE_POSTGRES=1 but SMARTHOME_TEST_DATABASE_URL is not set")
        pytest.skip("SMARTHOME_TEST_DATABASE_URL not set")
    name = f"smarthome_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield _dsn_for(name)
    finally:
        try:
            _assert_no_open_sessions(name, request.node.nodeid)
        finally:
            _drop_test_database(name)


def _assert_no_open_sessions(name: str, nodeid: str) -> None:
    """Fail the test whose connections are still open, instead of silently terminating them."""
    assert ADMIN_DSN is not None
    with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
        leaked = admin.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = %s"
            " AND usename = current_user AND pid <> pg_backend_pid()",
            (name,),
        ).fetchone()[0]
    if leaked:
        raise AssertionError(
            f"{leaked} connection(s) of the test role are still open after {nodeid}; "
            "the test must close every connection it opens"
        )


def _drop_test_database(name: str) -> None:
    """Drop a disposable test database without terminating any other session.

    ``WITH (FORCE)`` would terminate every backend attached to the database, including ones this
    suite does not own. A plain DROP is retried for a bounded time instead: background processes
    that briefly attach to a new database (for example an autovacuum worker) detach on their own,
    while a connection this suite leaked keeps the DROP failing and surfaces as an error.
    """
    assert ADMIN_DSN is not None
    deadline = time.monotonic() + DROP_RETRY_SECONDS
    while True:
        try:
            with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
                admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
            return
        except psycopg.errors.ObjectInUse:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


@pytest.fixture
def pg_dsn(empty_pg_dsn: str) -> str:
    """DSN of a fresh database migrated to the latest schema."""
    with connect(empty_pg_dsn) as conn:
        migrate.upgrade(conn)
    return empty_pg_dsn


from auth_helpers import stack  # noqa: E402, F401  (shared fixture for the auth tests)
