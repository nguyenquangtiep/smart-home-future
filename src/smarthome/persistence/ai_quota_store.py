"""PostgreSQL AI quota ledger (V5.0.2, migration 0007). Implements ``agent.quota.QuotaStore``.

``reserve`` runs in one transaction that first takes a transaction-scoped advisory lock, so two
reservations (from this or another application instance, for example during a zero-downtime
handover) are checked one after the other against the same rows. The limits are decided by the
same ``decide`` function the memory store uses.
"""

from datetime import date, datetime
from typing import Any

from smarthome.agent.quota import (
    MINUTE,
    Attempt,
    AttemptState,
    DenialCount,
    QuotaExceededError,
    QuotaLimits,
    QuotaPool,
    QuotaScope,
    QuotaSubject,
    decide,
    quota_window,
)
from smarthome.persistence.pgconn import Conn, PgConnection

QUOTA_SCHEMA_VERSION = 7
# Any fixed 64-bit number; the same for every instance of the application.
_LOCK_KEY = 0x5348_4651_0007  # "SHFQ" 0007


def _attempt(row: dict[str, Any]) -> Attempt:
    return Attempt(
        id=row["id"],
        created_at=row["created_at"],
        quota_day=row["quota_day"],
        pool=QuotaPool(row["pool"]),
        subject_key=row["subject_key"],
        network_key=row["network_key"],
        state=AttemptState(row["state"]),
        estimated_tokens=row["estimated_tokens"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        finished_at=row["finished_at"],
    )


class PostgresQuotaStore:
    durable = True

    def __init__(self, pg: PgConnection) -> None:
        self._pg = pg

    @classmethod
    async def open(cls, dsn: str) -> "PostgresQuotaStore":
        return cls(await PgConnection.open(dsn, min_version=QUOTA_SCHEMA_VERSION))

    async def close(self) -> None:
        await self._pg.close()

    async def reserve(
        self,
        subject: QuotaSubject,
        estimated_tokens: int,
        now: datetime,
        limits: QuotaLimits,
        attempt_id: str,
    ) -> Attempt:
        window = quota_window(now, limits.timezone)

        def work(conn: Conn) -> Attempt | tuple[QuotaScope, int]:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
            rows = [
                _attempt(row)
                for row in conn.execute(_COUNTED_SQL, (window.day, now - MINUTE)).fetchall()
            ]
            denial = decide(limits, subject, window, now, rows, estimated_tokens)
            if denial is not None:
                conn.execute(_DENY_SQL, (window.day, subject.pool.value, denial[0].value))
                return denial
            attempt = Attempt(
                id=attempt_id,
                created_at=now,
                quota_day=window.day,
                pool=subject.pool,
                subject_key=subject.subject_key,
                network_key=subject.network_key,
                state=AttemptState.IN_FLIGHT,
                estimated_tokens=estimated_tokens,
            )
            conn.execute(
                _INSERT_SQL,
                (
                    attempt.id,
                    attempt.created_at,
                    attempt.quota_day,
                    attempt.pool.value,
                    attempt.subject_key,
                    attempt.network_key,
                    attempt.state.value,
                    attempt.estimated_tokens,
                ),
            )
            return attempt

        result = await self._pg.run(work)
        if isinstance(result, Attempt):
            return result
        # The denial count was committed with the transaction; now refuse.
        raise QuotaExceededError(*result)

    async def finish(
        self,
        attempt_id: str,
        state: AttemptState,
        input_tokens: int | None,
        output_tokens: int | None,
        now: datetime,
    ) -> None:
        params = (state.value, input_tokens, output_tokens, now, attempt_id)
        await self._pg.run(lambda conn: conn.execute(_FINISH_SQL, params))

    async def day_rows(self, day: date) -> list[Attempt]:
        rows = await self._pg.run(lambda conn: conn.execute(_DAY_SQL, (day,)).fetchall())
        return [_attempt(row) for row in rows]

    async def recent_rows(self, since: datetime) -> list[Attempt]:
        rows = await self._pg.run(lambda conn: conn.execute(_RECENT_SQL, (since,)).fetchall())
        return [_attempt(row) for row in rows]

    async def denials(self, day: date) -> list[DenialCount]:
        rows = await self._pg.run(lambda conn: conn.execute(_DENIALS_SQL, (day,)).fetchall())
        known = {scope.value for scope in QuotaScope}
        return [
            DenialCount(
                pool=QuotaPool(row["pool"]), scope=QuotaScope(row["scope"]), count=row["count"]
            )
            for row in rows
            if row["scope"] in known
        ]

    async def purge(self, before: date) -> int:
        def work(conn: Conn) -> int:
            conn.execute("DELETE FROM ai_quota_denials WHERE quota_day < %s", (before,))
            return conn.execute(
                "DELETE FROM ai_quota_attempts WHERE quota_day < %s", (before,)
            ).rowcount

        return await self._pg.run(work)


_COLUMNS = (
    "id, created_at, quota_day, pool, subject_key, network_key, state, estimated_tokens, "
    "input_tokens, output_tokens, finished_at"
)
# Counted rows of the provider day, plus any counted row of the last minute (which may belong to
# the previous day just after midnight).
_COUNTED_SQL = f"""
SELECT {_COLUMNS} FROM ai_quota_attempts
WHERE state IN ('in_flight', 'completed') AND (quota_day = %s OR created_at > %s)
"""
_INSERT_SQL = """
INSERT INTO ai_quota_attempts
    (id, created_at, quota_day, pool, subject_key, network_key, state, estimated_tokens)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""
_DENY_SQL = """
INSERT INTO ai_quota_denials (quota_day, pool, scope, count) VALUES (%s, %s, %s, 1)
ON CONFLICT (quota_day, pool, scope) DO UPDATE SET count = ai_quota_denials.count + 1
"""
_FINISH_SQL = """
UPDATE ai_quota_attempts
SET state = %s, input_tokens = %s, output_tokens = %s, finished_at = %s
WHERE id = %s AND state = 'in_flight'
"""
_DAY_SQL = f"SELECT {_COLUMNS} FROM ai_quota_attempts WHERE quota_day = %s"
_RECENT_SQL = f"SELECT {_COLUMNS} FROM ai_quota_attempts WHERE created_at > %s"
_DENIALS_SQL = (
    "SELECT pool, scope, count FROM ai_quota_denials WHERE quota_day = %s ORDER BY pool, scope"
)
