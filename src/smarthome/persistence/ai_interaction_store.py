"""AI interaction registry stores (G1): memory for tests and local work, PostgreSQL in production.

Both implement ``InteractionStore`` from ``smarthome.agent.interactions``. Reads are keyset-paged
(newest first, by creation time then ID) so a page never depends on an offset.
"""

from datetime import datetime
from typing import Any

from psycopg.types.json import Jsonb

from smarthome.agent.interactions import AiInteraction, ValidationSummary
from smarthome.persistence.pgconn import Conn, PgConnection

# 8: route and guardrail codes (V5.0.3). The store refuses to start on an older schema.
AI_SCHEMA_VERSION = 14


def _sort_key(item: AiInteraction) -> tuple[datetime, str]:
    return item.created_at, item.id


def _in_range(at: datetime, since: datetime | None, until: datetime | None) -> bool:
    return (since is None or at >= since) and (until is None or at < until)


class MemoryInteractionStore:
    durable = False

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], AiInteraction] = {}

    async def record(self, interaction: AiInteraction) -> None:
        self._items[(interaction.home_id, interaction.id)] = interaction

    async def attach_plan(self, home_id: str, interaction_id: str, plan_id: str) -> bool:
        current = self._items.get((home_id, interaction_id))
        if current is None:
            return False
        self._items[(home_id, interaction_id)] = current.model_copy(update={"plan_id": plan_id})
        return True

    async def get(self, home_id: str, interaction_id: str) -> AiInteraction | None:
        return self._items.get((home_id, interaction_id))

    async def list_interactions(
        self,
        home_id: str,
        *,
        limit: int,
        status: str | None,
        provider: str | None,
        before: tuple[datetime, str] | None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> tuple[list[AiInteraction], tuple[datetime, str] | None]:
        matching = [
            item
            for (owner, _), item in self._items.items()
            if owner == home_id
            and (status is None or item.status == status)
            and (provider is None or item.provider == provider)
            and (before is None or _sort_key(item) < before)
            and _in_range(item.created_at, since, until)
        ]
        matching.sort(key=_sort_key, reverse=True)
        page = matching[:limit]
        more = len(matching) > limit
        return page, (_sort_key(page[-1]) if more and page else None)

    async def list_in_range(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> list[AiInteraction]:
        return [
            item
            for (owner, _), item in self._items.items()
            if owner == home_id and _in_range(item.created_at, since, until)
        ]

    async def purge(self, older_than: datetime) -> int:
        stale = [key for key, item in self._items.items() if item.created_at < older_than]
        for key in stale:
            del self._items[key]
        return len(stale)

    async def close(self) -> None:
        return None


def _interaction_from_row(row: dict[str, Any]) -> AiInteraction:
    return AiInteraction(
        id=row["id"],
        home_id=row["home_id"],
        actor_user_id=row["actor_user_id"],
        created_at=row["created_at"],
        provider=row["provider"],
        model=row["model"],
        status=row["status"],
        error_code=row["error_code"],
        latency_ms=row["latency_ms"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        validation=ValidationSummary.model_validate(row["validation"]),
        policy_version=row["policy_version"],
        plan_id=row["plan_id"],
        route=row["route"],
        guardrail_codes=list(row["guardrail_codes"] or []),
        prompt_fingerprint=row["prompt_fingerprint"],
        dataset_version=row["dataset_version"],
    )


class PostgresInteractionStore:
    durable = True

    def __init__(self, pg: PgConnection) -> None:
        self._pg = pg

    @classmethod
    async def open(cls, dsn: str) -> "PostgresInteractionStore":
        return cls(await PgConnection.open(dsn, min_version=AI_SCHEMA_VERSION))

    async def close(self) -> None:
        await self._pg.close()

    async def record(self, interaction: AiInteraction) -> None:
        params = (
            interaction.id,
            interaction.home_id,
            interaction.actor_user_id,
            interaction.created_at,
            interaction.provider,
            interaction.model,
            interaction.status.value,
            interaction.error_code,
            interaction.latency_ms,
            interaction.input_tokens,
            interaction.output_tokens,
            Jsonb(interaction.validation.model_dump(mode="json")),
            interaction.policy_version,
            interaction.plan_id,
            interaction.route,
            Jsonb(list(interaction.guardrail_codes)),
            interaction.prompt_fingerprint,
            interaction.dataset_version,
        )
        await self._pg.run(lambda conn: conn.execute(_INSERT_SQL, params))

    async def attach_plan(self, home_id: str, interaction_id: str, plan_id: str) -> bool:
        def update(conn: Conn) -> int:
            return conn.execute(_ATTACH_SQL, (plan_id, home_id, interaction_id)).rowcount

        return await self._pg.run(update) == 1

    async def get(self, home_id: str, interaction_id: str) -> AiInteraction | None:
        rows = await self._pg.run(
            lambda conn: conn.execute(_SELECT_ONE_SQL, (home_id, interaction_id)).fetchall()
        )
        return _interaction_from_row(rows[0]) if rows else None

    async def list_interactions(
        self,
        home_id: str,
        *,
        limit: int,
        status: str | None,
        provider: str | None,
        before: tuple[datetime, str] | None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> tuple[list[AiInteraction], tuple[datetime, str] | None]:
        cursor_at, cursor_id = before if before is not None else (None, None)
        params = (
            home_id,
            status,
            status,
            provider,
            provider,
            since,
            since,
            until,
            until,
            cursor_at,
            cursor_at,
            cursor_id,
            limit + 1,
        )
        rows = await self._pg.run(lambda conn: conn.execute(_LIST_SQL, params).fetchall())
        items = [_interaction_from_row(row) for row in rows[:limit]]
        more = len(rows) > limit
        return items, (_sort_key(items[-1]) if more and items else None)

    async def list_in_range(
        self, home_id: str, *, since: datetime | None, until: datetime | None
    ) -> list[AiInteraction]:
        rows = await self._pg.run(
            lambda conn: conn.execute(_RANGE_SQL, (home_id, since, since, until, until)).fetchall()
        )
        return [_interaction_from_row(row) for row in rows]

    async def purge(self, older_than: datetime) -> int:
        def delete(conn: Conn) -> int:
            return conn.execute(_PURGE_SQL, (older_than,)).rowcount

        return await self._pg.run(delete)


_COLUMNS = (
    "id, home_id, actor_user_id, created_at, provider, model, status, error_code, latency_ms, "
    "input_tokens, output_tokens, validation, policy_version, plan_id, route, guardrail_codes, "
    "prompt_fingerprint, dataset_version"
)
_INSERT_SQL = """
INSERT INTO ai_interactions (id, home_id, actor_user_id, created_at, provider, model, status,
    error_code, latency_ms, input_tokens, output_tokens, validation, policy_version, plan_id,
    route, guardrail_codes, prompt_fingerprint, dataset_version)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
_ATTACH_SQL = "UPDATE ai_interactions SET plan_id = %s WHERE home_id = %s AND id = %s"
_SELECT_ONE_SQL = f"SELECT {_COLUMNS} FROM ai_interactions WHERE home_id = %s AND id = %s"
_LIST_SQL = f"""
SELECT {_COLUMNS} FROM ai_interactions
WHERE home_id = %s
  AND (%s::text IS NULL OR status = %s)
  AND (%s::text IS NULL OR provider = %s)
  AND (%s::timestamptz IS NULL OR created_at >= %s::timestamptz)
  AND (%s::timestamptz IS NULL OR created_at < %s::timestamptz)
  AND (%s::timestamptz IS NULL OR (created_at, id) < (%s::timestamptz, %s::text))
ORDER BY created_at DESC, id DESC
LIMIT %s
"""
_RANGE_SQL = f"""
SELECT {_COLUMNS} FROM ai_interactions
WHERE home_id = %s
  AND (%s::timestamptz IS NULL OR created_at >= %s::timestamptz)
  AND (%s::timestamptz IS NULL OR created_at < %s::timestamptz)
ORDER BY created_at DESC, id DESC
"""
_PURGE_SQL = "DELETE FROM ai_interactions WHERE created_at < %s"
