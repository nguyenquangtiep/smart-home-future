"""Plan store: memory for tests and local work, PostgreSQL in production (P0-15B).

Both implement ``PlanStore`` from ``smarthome.control.plans``. The compare-and-set ``save_if`` is
what makes approval and the single run hold under concurrent requests: the database checks the
expected status in the same statement that writes the new one.
"""

from datetime import datetime
from typing import Any

from psycopg.types.json import Jsonb

from smarthome.control.plans import PlanStatus, PlanStep, PlanStepResult, StoredPlan
from smarthome.control.preferences import AppliedPreference
from smarthome.persistence.pgconn import Conn, PgConnection

PLAN_SCHEMA_VERSION = 13  # 0007 session_binding; 0011 plan_notes; 0013 applied_preferences


def _in_range(at: datetime, since: datetime | None, until: datetime | None) -> bool:
    return (since is None or at >= since) and (until is None or at < until)


class _Refused(Exception):
    """Raised inside a transaction so that every write of ``save_all_if`` is rolled back."""


class MemoryPlanStore:
    durable = False

    def __init__(self) -> None:
        self._plans: dict[tuple[str, str], StoredPlan] = {}

    async def create(self, plan: StoredPlan) -> None:
        self._plans[(plan.home_id, plan.id)] = plan.model_copy(deep=True)

    async def get(self, home_id: str, plan_id: str) -> StoredPlan | None:
        plan = self._plans.get((home_id, plan_id))
        return plan.model_copy(deep=True) if plan else None

    async def save_if(self, plan: StoredPlan, expected: PlanStatus) -> bool:
        # No await between the check and the write: atomic within the event loop.
        current = self._plans.get((plan.home_id, plan.id))
        if current is None or current.status is not expected:
            return False
        self._plans[(plan.home_id, plan.id)] = plan.model_copy(deep=True)
        return True

    async def count_by_status(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> dict[str, int]:
        counts: dict[str, int] = {}
        for (owner, _), plan in self._plans.items():
            if owner != home_id or not _in_range(plan.created_at, since, until):
                continue
            counts[plan.status.value] = counts.get(plan.status.value, 0) + 1
        return counts

    async def save_all_if(self, writes: list[tuple[StoredPlan, PlanStatus]]) -> bool:
        # No await between the checks and the writes: atomic within the event loop.
        for plan, expected in writes:
            current = self._plans.get((plan.home_id, plan.id))
            if current is None or current.status is not expected:
                return False
        for plan, _expected in writes:
            self._plans[(plan.home_id, plan.id)] = plan.model_copy(deep=True)
        return True

    async def list_live(self, home_id: str) -> list[StoredPlan]:
        live = (PlanStatus.PENDING_APPROVAL, PlanStatus.APPROVED, PlanStatus.AWAITING_REPLACEMENT)
        plans = [p for p in self._plans.values() if p.home_id == home_id and p.status in live]
        return [p.model_copy(deep=True) for p in sorted(plans, key=lambda p: p.created_at)]

    async def interrupt_executing(self, at: datetime) -> list[str]:
        closed: list[str] = []
        for plan in self._plans.values():
            if plan.status is PlanStatus.EXECUTING:
                plan.status = PlanStatus.INTERRUPTED
                plan.finished_at = at
                closed.append(plan.id)
        return closed

    async def close(self) -> None:
        return None


def _plan_from_row(row: dict[str, Any]) -> StoredPlan:
    return StoredPlan(
        id=row["id"],
        home_id=row["home_id"],
        status=PlanStatus(row["status"]),
        created_by=row["created_by"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        steps=[PlanStep.model_validate(item) for item in row["steps"]],
        digest=row["digest"],
        results=[PlanStepResult.model_validate(item) for item in row["results"]],
        approved_by=row["approved_by"],
        approved_at=row["approved_at"],
        rejected_at=row["rejected_at"],
        executed_at=row["executed_at"],
        finished_at=row["finished_at"],
        blocked_reason=row["blocked_reason"],
        session_binding=row["session_binding"],
        notes=list(row["plan_notes"] or []),
        applied_preferences=[
            AppliedPreference.model_validate(item) for item in (row["applied_preferences"] or [])
        ],
    )


def _params(plan: StoredPlan) -> tuple[object, ...]:
    return (
        plan.status.value,
        plan.approved_by,
        plan.approved_at,
        plan.rejected_at,
        plan.executed_at,
        plan.finished_at,
        plan.blocked_reason,
        Jsonb([result.model_dump(mode="json") for result in plan.results]),
    )


class PostgresPlanStore:
    durable = True

    def __init__(self, pg: PgConnection) -> None:
        self._pg = pg

    @classmethod
    async def open(cls, dsn: str) -> "PostgresPlanStore":
        return cls(await PgConnection.open(dsn, min_version=PLAN_SCHEMA_VERSION))

    async def close(self) -> None:
        await self._pg.close()

    async def create(self, plan: StoredPlan) -> None:
        params = (
            plan.id,
            plan.home_id,
            plan.status.value,
            plan.created_by,
            plan.created_at,
            plan.expires_at,
            Jsonb([step.model_dump(mode="json") for step in plan.steps]),
            plan.digest,
            Jsonb([result.model_dump(mode="json") for result in plan.results]),
            plan.session_binding,
            Jsonb(list(plan.notes)),
            Jsonb([a.model_dump(mode="json") for a in plan.applied_preferences]),
        )
        await self._pg.run(lambda conn: conn.execute(_INSERT_SQL, params))

    async def get(self, home_id: str, plan_id: str) -> StoredPlan | None:
        rows = await self._pg.run(
            lambda conn: conn.execute(_SELECT_SQL, (home_id, plan_id)).fetchall()
        )
        return _plan_from_row(rows[0]) if rows else None

    async def save_if(self, plan: StoredPlan, expected: PlanStatus) -> bool:
        params = (*_params(plan), plan.home_id, plan.id, expected.value)

        def update(conn: Conn) -> int:
            return conn.execute(_UPDATE_IF_SQL, params).rowcount

        return await self._pg.run(update) == 1

    async def count_by_status(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> dict[str, int]:
        rows = await self._pg.run(
            lambda conn: conn.execute(_COUNT_SQL, (home_id, since, since, until, until)).fetchall()
        )
        return {row["status"]: row["n"] for row in rows}

    async def save_all_if(self, writes: list[tuple[StoredPlan, PlanStatus]]) -> bool:
        """One transaction. The rows are updated in a fixed order (by household and plan id), so
        two replacements that touch the same plans cannot wait on each other in opposite order.
        A write that does not match raises inside the transaction, which rolls back every write."""
        ordered = sorted(writes, key=lambda item: (item[0].home_id, item[0].id))

        def work(conn: Conn) -> None:
            for plan, expected in ordered:
                params = (*_params(plan), plan.home_id, plan.id, expected.value)
                if conn.execute(_UPDATE_IF_SQL, params).rowcount != 1:
                    raise _Refused

        try:
            await self._pg.run(work)
        except _Refused:
            return False
        return True

    async def list_live(self, home_id: str) -> list[StoredPlan]:
        rows = await self._pg.run(lambda conn: conn.execute(_LIVE_SQL, (home_id,)).fetchall())
        return [_plan_from_row(row) for row in rows]

    async def interrupt_executing(self, at: datetime) -> list[str]:
        rows = await self._pg.run(lambda conn: conn.execute(_INTERRUPT_SQL, (at,)).fetchall())
        return [row["id"] for row in rows]


_COLUMNS = (
    "id, home_id, status, created_by, created_at, expires_at, steps, digest, results, "
    "approved_by, approved_at, rejected_at, executed_at, finished_at, blocked_reason, "
    "session_binding, plan_notes, applied_preferences"
)
_SELECT_SQL = f"SELECT {_COLUMNS} FROM plans WHERE home_id = %s AND id = %s"
_LIVE_SQL = (
    f"SELECT {_COLUMNS} FROM plans WHERE home_id = %s "
    "AND status IN ('pending_approval', 'approved', 'awaiting_replacement') "
    "ORDER BY created_at"
)
_INSERT_SQL = """
INSERT INTO plans (id, home_id, status, created_by, created_at, expires_at, steps, digest, results,
                   session_binding, plan_notes, applied_preferences)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
_UPDATE_IF_SQL = """
UPDATE plans
SET status = %s, approved_by = %s, approved_at = %s, rejected_at = %s, executed_at = %s,
    finished_at = %s, blocked_reason = %s, results = %s
WHERE home_id = %s AND id = %s AND status = %s
"""
_COUNT_SQL = """
SELECT status, count(*) AS n FROM plans
WHERE home_id = %s
  AND (%s::timestamptz IS NULL OR created_at >= %s::timestamptz)
  AND (%s::timestamptz IS NULL OR created_at < %s::timestamptz)
GROUP BY status
"""
_INTERRUPT_SQL = """
UPDATE plans SET status = 'interrupted', finished_at = %s
WHERE status = 'executing'
RETURNING id
"""
