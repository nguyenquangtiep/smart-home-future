"""Store contract used by the execution engine."""

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from smarthome.control.audit import AuditEvent, AuditEventIn
from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.history import CommandHistoryQuery


class StoreConflictError(Exception):
    """A uniqueness rule was violated, e.g. a second in-flight command for one capability."""


class StaleRecordError(Exception):
    """A conditional write was refused: the stored command no longer has the expected status,
    or it is already terminal with a different status. Nothing was written (F4)."""


class PreloadOverflowError(Exception):
    """The complete active snapshot exceeds its configured bound; nothing is truncated."""


def check_preload(rows: list[CommandRecord], limit: int) -> list[CommandRecord]:
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    if len(rows) > limit:
        raise PreloadOverflowError("active command snapshot exceeds limit")
    return rows


class StoreClosedError(RuntimeError):
    """The store was closed (shutdown): no new database work is started and no connection is
    reopened. A late callback gets this error instead of a fresh connection (F13)."""


# How long ``close()`` waits for a worker thread that is still running a statement. A cancelled
# coroutine does not stop its thread: close takes the connection lock so it never closes the
# connection under a running statement. If the worker is stuck, close returns and the worker
# closes the connection itself as soon as its statement ends (it sees the closed flag).
CLOSE_WAIT_S = 5.0


class InstanceLockError(RuntimeError):
    """Another backend instance is already running against this database."""


class IdempotencyHit(BaseModel):
    """An unexpired idempotency key already exists in this scope."""

    record: CommandRecord
    fingerprint: str


class CommandStore(Protocol):
    durable: bool

    async def create(
        self,
        record: CommandRecord,
        fingerprint: str | None,
        key_expires_at: datetime | None,
        now: datetime,
    ) -> IdempotencyHit | None:
        """Atomically reserve ``record.idempotency_key`` (if any) and insert ``record``.

        Returns the existing entry instead of inserting when an unexpired key exists in the
        scope ``(home_id, actor_id, key)``. An expired key is rebound to the new record.
        """
        ...

    async def bind_key(
        self,
        home_id: str,
        actor_id: str,
        key: str,
        fingerprint: str,
        command_id: str,
        key_expires_at: datetime,
        now: datetime,
    ) -> IdempotencyHit | None:
        """Bind an idempotency key to an existing command without inserting a new one.

        Used when a new request is answered by a pending command that already exists (M-02), so
        a retry with the same key keeps replaying that command. Same rules as ``create``: an
        unexpired key is returned instead, an expired key is rebound. Returns None when bound.
        """
        ...

    async def save(self, record: CommandRecord, expected: CommandStatus | None = None) -> None:
        """Persist all mutable fields. Raises StoreConflictError on the in-flight rule.

        Raises StaleRecordError, writing nothing, when ``expected`` is given and the stored
        status differs, or when the stored status is terminal and differs from
        ``record.status``: a terminal command is never revived by an outdated record.
        """
        ...

    async def claim(
        self,
        command_id: str,
        expected: CommandStatus,
        new_status: CommandStatus,
        confirmed_by: str,
        now: datetime,
    ) -> bool:
        """Conditional transition used for approvals: succeeds once, only before expiry."""
        ...

    async def get(self, command_id: str) -> CommandRecord | None: ...

    async def list_unfinished(self) -> list[CommandRecord]: ...

    async def list_for_home(self, home_id: str, limit: int) -> list[CommandRecord]:
        """Newest first, at most ``limit`` commands of one home (persisted history)."""
        ...

    async def query_for_home(
        self, home_id: str, query: CommandHistoryQuery
    ) -> tuple[list[CommandRecord], int]:
        """One page of one home's history after filtering, plus the total number of matches."""
        ...

    async def preload_active(self, home_id: str, limit: int = 500) -> list[CommandRecord]: ...

    async def append_audit(self, event: AuditEventIn) -> AuditEvent: ...

    async def list_audit(self, home_id: str, limit: int = 100) -> list[AuditEvent]: ...

    async def purge(self, commands_before: datetime, audit_before: datetime) -> tuple[int, int]:
        """Delete finished commands and audit events older than the given instants."""
        ...

    async def acquire_instance_lock(self) -> None:
        """Claim exclusive use of the data for this process (startup recovery assumes it).

        Raises InstanceLockError when another instance holds it.
        """
        ...

    async def close(self) -> None: ...
