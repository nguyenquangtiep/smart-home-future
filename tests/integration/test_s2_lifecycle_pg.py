"""S2-05 F13 on real PostgreSQL: closing a store while a worker thread still runs a statement,
late calls after close, and the instance lock released by the close.

A cancelled coroutine does not stop its ``asyncio.to_thread`` worker. These tests prove the store
never closes the connection under a running statement, never reopens a connection after close,
and that a stuck worker closes the connection itself when its statement finally ends.
"""

import asyncio
import time

import pytest

from smarthome.persistence.base import InstanceLockError, StoreClosedError
from smarthome.persistence.pgconn import PgConnection
from smarthome.persistence.postgres import PostgresCommandStore


def run(coro):  # noqa: ANN001, ANN201
    return asyncio.run(coro)


def _sleep(seconds: float):  # noqa: ANN202
    def tx(conn):  # noqa: ANN001, ANN202
        conn.execute("SELECT pg_sleep(%s)", (seconds,))
        return "finished"

    return tx


def test_late_call_after_close_is_refused_and_never_reconnects(pg_dsn: str) -> None:
    async def body() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        conn = store._conn
        await store.close()
        await store.close()  # idempotent
        with pytest.raises(StoreClosedError):
            await store.get("any")
        with pytest.raises(StoreClosedError):
            await store.acquire_instance_lock()
        assert store._conn is conn and conn.closed  # no silent new connection

    run(body())


def test_close_waits_for_the_running_statement_of_a_cancelled_caller(pg_dsn: str) -> None:
    async def body() -> None:
        store = await PostgresCommandStore.open(pg_dsn)
        caller = asyncio.ensure_future(store._run(_sleep(0.6)))
        await asyncio.sleep(0.15)  # the worker thread is inside pg_sleep now
        caller.cancel()  # cancels only the awaiting coroutine
        with pytest.raises(asyncio.CancelledError):
            await caller
        started = time.monotonic()
        await store.close()
        waited = time.monotonic() - started
        assert waited >= 0.2  # it waited for the statement instead of closing under it
        assert store._conn.closed

    run(body())


def test_stuck_worker_closes_the_connection_itself_after_close_gave_up(pg_dsn: str) -> None:
    async def body() -> None:
        pg = await PgConnection.open(pg_dsn, min_version=3)
        work = asyncio.ensure_future(pg.run(_sleep(0.8)))
        await asyncio.sleep(0.15)
        started = time.monotonic()
        await pg.close(wait_s=0.05)  # bounded: does not wait for the statement
        assert time.monotonic() - started < 0.5
        assert not pg._conn.closed  # still running its statement
        assert await work == "finished"  # the worker's result is not lost
        assert pg._conn.closed  # and it closed the connection when it ended
        with pytest.raises(StoreClosedError):
            await pg.run(_sleep(0))

    run(body())


def test_instance_lock_is_released_by_close_and_not_before(pg_dsn: str) -> None:
    async def body() -> None:
        first = await PostgresCommandStore.open(pg_dsn)
        await first.acquire_instance_lock()
        second = await PostgresCommandStore.open(pg_dsn)
        with pytest.raises(InstanceLockError):
            await second.acquire_instance_lock()
        await first.close()
        await second.acquire_instance_lock()
        await second.close()

    run(body())
