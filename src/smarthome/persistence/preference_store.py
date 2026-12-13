"""Explicit preference stores (ADR 0017): memory for tests and local work, PostgreSQL in production.

Every operation is keyed by ``(home_id, subject_user_id)``, so one person's preference is never
returned or changed for another person or another home. A deleted row keeps its key, version and
time of deletion, never its value. The version only ever grows, so a plan that recorded an older
version can never match a newer one.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Protocol

from smarthome.control.preferences import Preference, PreferenceStatus, expires_at
from smarthome.persistence.pgconn import Conn, PgConnection

# The schema version that carries the preferences table (migration 0013).
PREFERENCE_SCHEMA_VERSION = 13


class PreferenceStore(Protocol):
    durable: bool

    async def close(self) -> None: ...

    async def list_for(self, home_id: str, user_id: str) -> list[Preference]: ...

    async def get(self, home_id: str, user_id: str, key: str) -> Preference | None: ...

    async def save_explicit(
        self, home_id: str, user_id: str, key: str, value: float, now: datetime, days: int
    ) -> Preference: ...

    async def set_active(
        self, home_id: str, user_id: str, key: str, active: bool, now: datetime, days: int
    ) -> Preference | None: ...

    async def renew(
        self, home_id: str, user_id: str, keys: list[str], now: datetime, days: int
    ) -> None: ...

    async def delete(
        self, home_id: str, user_id: str, key: str, now: datetime
    ) -> Preference | None: ...

    async def delete_in_home(self, home_id: str, user_id: str, now: datetime) -> int: ...

    async def saving_paused(self, home_id: str, user_id: str) -> bool: ...

    async def set_saving_paused(
        self, home_id: str, user_id: str, paused: bool, now: datetime
    ) -> list[str]: ...

    async def purge_expired(self, now: datetime) -> int: ...


def _new_id() -> str:
    return secrets.token_hex(16)


class MemoryPreferenceStore:
    durable = False

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str, str], Preference] = {}
        self._paused: dict[tuple[str, str], bool] = {}

    async def close(self) -> None:
        """Nothing to release: the rows live in memory with the process."""

    async def list_for(self, home_id: str, user_id: str) -> list[Preference]:
        return [
            row
            for (home, user, _), row in self._rows.items()
            if home == home_id and user == user_id and row.status is not PreferenceStatus.DELETED
        ]

    async def get(self, home_id: str, user_id: str, key: str) -> Preference | None:
        return self._rows.get((home_id, user_id, key))

    async def save_explicit(
        self, home_id: str, user_id: str, key: str, value: float, now: datetime, days: int
    ) -> Preference:
        current = self._rows.get((home_id, user_id, key))
        row = Preference(
            id=current.id if current else _new_id(),
            home_id=home_id,
            subject_user_id=user_id,
            key=key,
            value=value,
            version=(current.version + 1) if current else 1,
            status=PreferenceStatus.ACTIVE,
            created_at=current.created_at if current else now,
            updated_at=now,
            last_renewed_at=now,
            expires_at=expires_at(now, days),
            deleted_at=None,
        )
        self._rows[(home_id, user_id, key)] = row
        return row

    async def set_active(
        self, home_id: str, user_id: str, key: str, active: bool, now: datetime, days: int
    ) -> Preference | None:
        current = self._rows.get((home_id, user_id, key))
        if current is None or current.status is PreferenceStatus.DELETED:
            return None
        status = PreferenceStatus.ACTIVE if active else PreferenceStatus.DISABLED
        # Turning a preference back on is a deliberate user action, so it renews retention.
        # Turning it off is not use, so it does not.
        renewed = now if active else current.last_renewed_at
        row = current.model_copy(
            update={
                "status": status,
                "version": current.version + 1,
                "updated_at": now,
                "last_renewed_at": renewed,
                "expires_at": expires_at(renewed, days),
            }
        )
        self._rows[(home_id, user_id, key)] = row
        return row

    async def renew(
        self, home_id: str, user_id: str, keys: list[str], now: datetime, days: int
    ) -> None:
        for key in keys:
            current = self._rows.get((home_id, user_id, key))
            if current is not None and current.status is PreferenceStatus.ACTIVE:
                self._rows[(home_id, user_id, key)] = current.model_copy(
                    update={"last_renewed_at": now, "expires_at": expires_at(now, days)}
                )

    async def delete(
        self, home_id: str, user_id: str, key: str, now: datetime
    ) -> Preference | None:
        current = self._rows.get((home_id, user_id, key))
        if current is None or current.status is PreferenceStatus.DELETED:
            return None
        row = _erased(current, now)
        self._rows[(home_id, user_id, key)] = row
        return row

    async def delete_in_home(self, home_id: str, user_id: str, now: datetime) -> int:
        count = 0
        for (home, user, key), row in list(self._rows.items()):
            if home == home_id and user == user_id and row.status is not PreferenceStatus.DELETED:
                self._rows[(home, user, key)] = _erased(row, now)
                count += 1
        self._paused.pop((home_id, user_id), None)
        return count

    async def saving_paused(self, home_id: str, user_id: str) -> bool:
        return self._paused.get((home_id, user_id), False)

    async def set_saving_paused(
        self, home_id: str, user_id: str, paused: bool, now: datetime
    ) -> list[str]:
        """Pausing disables every active preference of this person in this home and returns
        their keys. Resuming only clears the pause: nothing is re-enabled (ADR 0017, section 8)."""
        self._paused[(home_id, user_id)] = paused
        disabled: list[str] = []
        if not paused:
            return disabled
        for (home, user, key), row in list(self._rows.items()):
            if home == home_id and user == user_id and row.status is PreferenceStatus.ACTIVE:
                self._rows[(home, user, key)] = row.model_copy(
                    update={
                        "status": PreferenceStatus.DISABLED,
                        "version": row.version + 1,
                        "updated_at": now,
                    }
                )
                disabled.append(key)
        return disabled

    async def purge_expired(self, now: datetime) -> int:
        count = 0
        for (home, user, key), row in list(self._rows.items()):
            if row.status is not PreferenceStatus.DELETED and now >= row.expires_at:
                self._rows[(home, user, key)] = _erased(row, now)
                count += 1
        return count


def _erased(row: Preference, now: datetime) -> Preference:
    """A deleted row: no value, the same id and key, and the time of deletion."""
    return row.model_copy(
        update={
            "status": PreferenceStatus.DELETED,
            "value": None,
            "version": row.version + 1,
            "updated_at": now,
            "deleted_at": now,
        }
    )


_COLUMNS = (
    "id, home_id, subject_user_id, key, value, version, status, created_at, updated_at, "
    "last_renewed_at, expires_at, deleted_at"
)


def _row(record: dict[str, object]) -> Preference:
    return Preference(
        id=str(record["id"]),
        home_id=str(record["home_id"]),
        subject_user_id=str(record["subject_user_id"]),
        key=str(record["key"]),
        value=None if record["value"] is None else float(record["value"]),  # type: ignore[arg-type]
        version=int(record["version"]),  # type: ignore[call-overload]
        status=PreferenceStatus(record["status"]),
        created_at=record["created_at"],  # type: ignore[arg-type]
        updated_at=record["updated_at"],  # type: ignore[arg-type]
        last_renewed_at=record["last_renewed_at"],  # type: ignore[arg-type]
        expires_at=record["expires_at"],  # type: ignore[arg-type]
        deleted_at=record["deleted_at"],  # type: ignore[arg-type]
    )


class PostgresPreferenceStore:
    durable = True

    def __init__(self, pg: PgConnection) -> None:
        self._pg = pg

    @classmethod
    async def open(cls, dsn: str) -> PostgresPreferenceStore:
        return cls(await PgConnection.open(dsn, min_version=PREFERENCE_SCHEMA_VERSION))

    async def close(self) -> None:
        await self._pg.close()

    async def list_for(self, home_id: str, user_id: str) -> list[Preference]:
        def tx(conn: Conn) -> list[Preference]:
            rows = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND status <> 'deleted' ORDER BY key",
                (home_id, user_id),
            ).fetchall()
            return [_row(r) for r in rows]

        return await self._pg.run(tx)

    async def get(self, home_id: str, user_id: str, key: str) -> Preference | None:
        def tx(conn: Conn) -> Preference | None:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND key = %s",
                (home_id, user_id, key),
            ).fetchone()
            return _row(row) if row else None

        return await self._pg.run(tx)

    async def save_explicit(
        self, home_id: str, user_id: str, key: str, value: float, now: datetime, days: int
    ) -> Preference:
        def tx(conn: Conn) -> Preference:
            # Serialise writes to one (home, person, key) so the version grows by exactly one.
            current = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND key = %s FOR UPDATE",
                (home_id, user_id, key),
            ).fetchone()
            if current is None:
                conn.execute(
                    "INSERT INTO preferences (id, home_id, subject_user_id, key, value, version, "
                    "status, created_at, updated_at, last_renewed_at, expires_at) "
                    "VALUES (%s, %s, %s, %s, %s, 1, 'active', %s, %s, %s, %s)",
                    (
                        _new_id(),
                        home_id,
                        user_id,
                        key,
                        value,
                        now,
                        now,
                        now,
                        expires_at(now, days),
                    ),
                )
            else:
                conn.execute(
                    "UPDATE preferences SET value = %s, version = version + 1, status = 'active', "
                    "updated_at = %s, last_renewed_at = %s, expires_at = %s, deleted_at = NULL "
                    "WHERE id = %s",
                    (value, now, now, expires_at(now, days), current["id"]),
                )
            saved = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND key = %s",
                (home_id, user_id, key),
            ).fetchone()
            assert saved is not None
            return _row(saved)

        return await self._pg.run(tx)

    async def set_active(
        self, home_id: str, user_id: str, key: str, active: bool, now: datetime, days: int
    ) -> Preference | None:
        def tx(conn: Conn) -> Preference | None:
            current = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND key = %s FOR UPDATE",
                (home_id, user_id, key),
            ).fetchone()
            if current is None or current["status"] == "deleted":
                return None
            status = "active" if active else "disabled"
            renewed = now if active else current["last_renewed_at"]
            conn.execute(
                "UPDATE preferences SET status = %s, version = version + 1, updated_at = %s, "
                "last_renewed_at = %s, expires_at = %s WHERE id = %s",
                (status, now, renewed, expires_at(renewed, days), current["id"]),
            )
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE id = %s", (current["id"],)
            ).fetchone()
            return _row(row) if row else None

        return await self._pg.run(tx)

    async def renew(
        self, home_id: str, user_id: str, keys: list[str], now: datetime, days: int
    ) -> None:
        if not keys:
            return

        def tx(conn: Conn) -> None:
            conn.execute(
                "UPDATE preferences SET last_renewed_at = %s, expires_at = %s "
                "WHERE home_id = %s AND subject_user_id = %s AND key = ANY(%s) "
                "AND status = 'active'",
                (now, expires_at(now, days), home_id, user_id, keys),
            )

        await self._pg.run(tx)

    async def delete(
        self, home_id: str, user_id: str, key: str, now: datetime
    ) -> Preference | None:
        def tx(conn: Conn) -> Preference | None:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE home_id = %s AND subject_user_id = %s "
                "AND key = %s FOR UPDATE",
                (home_id, user_id, key),
            ).fetchone()
            if row is None or row["status"] == "deleted":
                return None
            _erase_row(conn, row["id"], now)
            erased = conn.execute(
                f"SELECT {_COLUMNS} FROM preferences WHERE id = %s", (row["id"],)
            ).fetchone()
            return _row(erased) if erased else None

        return await self._pg.run(tx)

    async def delete_in_home(self, home_id: str, user_id: str, now: datetime) -> int:
        def tx(conn: Conn) -> int:
            cursor = conn.execute(
                "UPDATE preferences SET status = 'deleted', value = NULL, "
                "version = version + 1, updated_at = %s, deleted_at = %s "
                "WHERE home_id = %s AND subject_user_id = %s AND status <> 'deleted'",
                (now, now, home_id, user_id),
            )
            conn.execute(
                "DELETE FROM preference_settings WHERE home_id = %s AND user_id = %s",
                (home_id, user_id),
            )
            return cursor.rowcount

        return await self._pg.run(tx)

    async def saving_paused(self, home_id: str, user_id: str) -> bool:
        def tx(conn: Conn) -> bool:
            row = conn.execute(
                "SELECT saving_paused FROM preference_settings WHERE home_id = %s AND user_id = %s",
                (home_id, user_id),
            ).fetchone()
            return bool(row["saving_paused"]) if row else False

        return await self._pg.run(tx)

    async def set_saving_paused(
        self, home_id: str, user_id: str, paused: bool, now: datetime
    ) -> list[str]:
        def tx(conn: Conn) -> list[str]:
            conn.execute(
                "INSERT INTO preference_settings (home_id, user_id, saving_paused, updated_at) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (home_id, user_id) DO UPDATE SET "
                "saving_paused = EXCLUDED.saving_paused, updated_at = EXCLUDED.updated_at",
                (home_id, user_id, paused, now),
            )
            if not paused:
                return []
            rows = conn.execute(
                "UPDATE preferences SET status = 'disabled', version = version + 1, "
                "updated_at = %s WHERE home_id = %s AND subject_user_id = %s "
                "AND status = 'active' RETURNING key",
                (now, home_id, user_id),
            ).fetchall()
            return sorted(str(row["key"]) for row in rows)

        return await self._pg.run(tx)

    async def purge_expired(self, now: datetime) -> int:
        def tx(conn: Conn) -> int:
            cursor = conn.execute(
                "UPDATE preferences SET status = 'deleted', value = NULL, "
                "version = version + 1, updated_at = %s, deleted_at = %s "
                "WHERE status <> 'deleted' AND expires_at <= %s",
                (now, now, now),
            )
            return cursor.rowcount

        return await self._pg.run(tx)


def _erase_row(conn: Conn, row_id: str, now: datetime) -> None:
    conn.execute(
        "UPDATE preferences SET status = 'deleted', value = NULL, version = version + 1, "
        "updated_at = %s, deleted_at = %s WHERE id = %s",
        (now, now, row_id),
    )
