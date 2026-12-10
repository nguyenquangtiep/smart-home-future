"""Scene store: definitions and runs. Memory for tests and local work, PostgreSQL in production.

Both implement ``SceneRunStore`` from ``smarthome.control.scenes``. The one-running-execution rule
is enforced by a database unique index (migration 0004), so it holds under concurrent requests.
"""

from datetime import datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from smarthome.control.scenes import (
    RunStatus,
    Scene,
    SceneRun,
    SceneRunInProgressError,
    SceneRunStep,
    SceneStep,
)
from smarthome.persistence.pgconn import Conn, PgConnection

SCENE_SCHEMA_VERSION = 4


class MemorySceneStore:
    durable = False

    def __init__(self) -> None:
        self._scenes: dict[tuple[str, str], Scene] = {}
        self._runs: dict[str, SceneRun] = {}

    async def list_scenes(self, home_id: str) -> list[Scene]:
        scenes = [s for (home, _), s in self._scenes.items() if home == home_id]
        return sorted(scenes, key=lambda s: (s.created_at, s.id))

    async def get_scene(self, home_id: str, scene_id: str) -> Scene | None:
        scene = self._scenes.get((home_id, scene_id))
        return scene.model_copy(deep=True) if scene else None

    async def save_scene(self, scene: Scene) -> None:
        self._scenes[(scene.home_id, scene.id)] = scene.model_copy(deep=True)

    async def delete_scene(self, home_id: str, scene_id: str) -> None:
        self._scenes.pop((home_id, scene_id), None)

    async def create_run(self, run: SceneRun) -> None:
        for other in self._runs.values():
            if other.home_id != run.home_id:
                continue
            if other.scene_id == run.scene_id and other.status is RunStatus.RUNNING:
                raise SceneRunInProgressError("cảnh đang chạy; chờ lần chạy hiện tại kết thúc")
            if run.idempotency_key and other.idempotency_key == run.idempotency_key:
                raise SceneRunInProgressError("yêu cầu trùng đang được xử lý; thử lại sau")
        self._runs[run.id] = run.model_copy(deep=True)

    async def save_run(self, run: SceneRun) -> None:
        self._runs[run.id] = run.model_copy(deep=True)

    async def get_run(self, home_id: str, run_id: str) -> SceneRun | None:
        run = self._runs.get(run_id)
        if run is None or run.home_id != home_id:
            return None
        return run.model_copy(deep=True)

    async def run_by_key(self, home_id: str, idempotency_key: str) -> SceneRun | None:
        for run in self._runs.values():
            if run.home_id == home_id and run.idempotency_key == idempotency_key:
                return run.model_copy(deep=True)
        return None

    async def list_runs(self, home_id: str, scene_id: str | None, limit: int) -> list[SceneRun]:
        runs = [
            r
            for r in self._runs.values()
            if r.home_id == home_id and (scene_id is None or r.scene_id == scene_id)
        ]
        runs.sort(key=lambda r: (r.started_at, r.id), reverse=True)
        return [r.model_copy(deep=True) for r in runs[:limit]]

    async def interrupt_running(self, at: datetime) -> list[str]:
        closed: list[str] = []
        for run in self._runs.values():
            if run.status is RunStatus.RUNNING:
                run.status = RunStatus.INTERRUPTED
                run.finished_at = at
                closed.append(run.id)
        return closed

    async def close(self) -> None:
        return None


def _scene_from_row(row: dict[str, Any]) -> Scene:
    return Scene(
        id=row["id"],
        home_id=row["home_id"],
        name=row["name"],
        steps=[SceneStep.model_validate(item) for item in row["steps"]],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        session_binding=row["session_binding"],
    )


def _run_from_row(row: dict[str, Any]) -> SceneRun:
    return SceneRun(
        id=row["id"],
        home_id=row["home_id"],
        scene_id=row["scene_id"],
        scene_name=row["scene_name"],
        status=RunStatus(row["status"]),
        actor_id=row["actor_id"],
        origin=row["origin"],
        idempotency_key=row["idempotency_key"],
        steps=[SceneRunStep.model_validate(item) for item in row["steps"]],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def _steps_json(steps: list[SceneStep] | list[SceneRunStep]) -> Jsonb:
    return Jsonb([step.model_dump(mode="json") for step in steps])


class PostgresSceneStore:
    durable = True

    def __init__(self, pg: PgConnection) -> None:
        self._pg = pg

    @classmethod
    async def open(cls, dsn: str) -> "PostgresSceneStore":
        return cls(await PgConnection.open(dsn, min_version=SCENE_SCHEMA_VERSION))

    async def close(self) -> None:
        await self._pg.close()

    async def list_scenes(self, home_id: str) -> list[Scene]:
        rows = await self._pg.run(lambda conn: _fetch(conn, _SCENES_SQL, (home_id,)))
        return [_scene_from_row(row) for row in rows]

    async def get_scene(self, home_id: str, scene_id: str) -> Scene | None:
        rows = await self._pg.run(lambda conn: _fetch(conn, _SCENE_ONE_SQL, (home_id, scene_id)))
        return _scene_from_row(rows[0]) if rows else None

    async def save_scene(self, scene: Scene) -> None:
        params = (
            scene.home_id,
            scene.id,
            scene.name,
            _steps_json(scene.steps),
            scene.created_at,
            scene.updated_at,
            scene.session_binding,
        )
        await self._pg.run(lambda conn: conn.execute(_UPSERT_SCENE_SQL, params))

    async def delete_scene(self, home_id: str, scene_id: str) -> None:
        await self._pg.run(
            lambda conn: conn.execute(
                "DELETE FROM scenes WHERE home_id = %s AND id = %s", (home_id, scene_id)
            )
        )

    async def create_run(self, run: SceneRun) -> None:
        params = (
            run.id,
            run.home_id,
            run.scene_id,
            run.scene_name,
            run.status.value,
            run.actor_id,
            run.origin,
            run.idempotency_key,
            _steps_json(run.steps),
            run.started_at,
            run.finished_at,
        )

        def insert(conn: Conn) -> None:
            try:
                conn.execute(_INSERT_RUN_SQL, params)
            except psycopg.errors.UniqueViolation as exc:
                if exc.diag.constraint_name == "scene_runs_one_running":
                    raise SceneRunInProgressError(
                        "cảnh đang chạy; chờ lần chạy hiện tại kết thúc"
                    ) from None
                raise SceneRunInProgressError(
                    "yêu cầu trùng đang được xử lý; thử lại sau"
                ) from None

        await self._pg.run(insert)

    async def save_run(self, run: SceneRun) -> None:
        params = (run.status.value, _steps_json(run.steps), run.finished_at, run.id, run.home_id)
        await self._pg.run(lambda conn: conn.execute(_UPDATE_RUN_SQL, params))

    async def get_run(self, home_id: str, run_id: str) -> SceneRun | None:
        rows = await self._pg.run(lambda conn: _fetch(conn, _RUN_ONE_SQL, (home_id, run_id)))
        return _run_from_row(rows[0]) if rows else None

    async def run_by_key(self, home_id: str, idempotency_key: str) -> SceneRun | None:
        rows = await self._pg.run(
            lambda conn: _fetch(conn, _RUN_BY_KEY_SQL, (home_id, idempotency_key))
        )
        return _run_from_row(rows[0]) if rows else None

    async def list_runs(self, home_id: str, scene_id: str | None, limit: int) -> list[SceneRun]:
        rows = await self._pg.run(
            lambda conn: _fetch(conn, _RUNS_SQL, (home_id, scene_id, scene_id, limit))
        )
        return [_run_from_row(row) for row in rows]

    async def interrupt_running(self, at: datetime) -> list[str]:
        rows = await self._pg.run(
            lambda conn: _fetch(conn, _INTERRUPT_SQL, (at,)),
        )
        return [row["id"] for row in rows]


def _fetch(conn: Conn, sql: str, params: tuple[object, ...]) -> list[dict[str, Any]]:
    return conn.execute(sql, params).fetchall()


_SCENE_COLUMNS = "home_id, id, name, steps, created_at, updated_at, session_binding"
_RUN_COLUMNS = (
    "id, home_id, scene_id, scene_name, status, actor_id, origin, idempotency_key, steps, "
    "started_at, finished_at"
)
_SCENES_SQL = f"SELECT {_SCENE_COLUMNS} FROM scenes WHERE home_id = %s ORDER BY created_at, id"
_SCENE_ONE_SQL = f"SELECT {_SCENE_COLUMNS} FROM scenes WHERE home_id = %s AND id = %s"
_UPSERT_SCENE_SQL = """
INSERT INTO scenes (home_id, id, name, steps, created_at, updated_at, session_binding)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (home_id, id) DO UPDATE
SET name = EXCLUDED.name, steps = EXCLUDED.steps, updated_at = EXCLUDED.updated_at
"""
_INSERT_RUN_SQL = f"""
INSERT INTO scene_runs ({_RUN_COLUMNS})
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
_UPDATE_RUN_SQL = """
UPDATE scene_runs SET status = %s, steps = %s, finished_at = %s
WHERE id = %s AND home_id = %s
"""
_RUN_ONE_SQL = f"SELECT {_RUN_COLUMNS} FROM scene_runs WHERE home_id = %s AND id = %s"
_RUN_BY_KEY_SQL = (
    f"SELECT {_RUN_COLUMNS} FROM scene_runs WHERE home_id = %s AND idempotency_key = %s"
)
_RUNS_SQL = f"""
SELECT {_RUN_COLUMNS} FROM scene_runs
WHERE home_id = %s AND (%s::text IS NULL OR scene_id = %s)
ORDER BY started_at DESC, id DESC
LIMIT %s
"""
_INTERRUPT_SQL = """
UPDATE scene_runs SET status = 'interrupted', finished_at = %s
WHERE status = 'running'
RETURNING id
"""
