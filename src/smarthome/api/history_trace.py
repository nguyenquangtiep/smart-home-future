"""Read-only projection of stored provenance for the household history page."""

import asyncio
import logging
import re
from enum import StrEnum

from psycopg import Error as DatabaseError

from smarthome.control.commands import CommandRecord
from smarthome.control.history import CommandHistoryPage
from smarthome.control.plans import PlanStore, StoredPlan
from smarthome.control.policy import Origin
from smarthome.control.scenes import SceneRun, SceneRunStore

logger = logging.getLogger(__name__)
_STEP_HINT = re.compile(r"(plan|scene):([A-Za-z0-9_-]{1,100}):([1-9][0-9]{0,2})")


class HistorySource(StrEnum):
    MANUAL = "manual"
    ASSISTANT_PLAN = "assistant_plan"
    SCENE = "scene"
    AGENT = "agent"
    AUTOMATION = "automation"
    UNKNOWN = "unknown"


class HistoryCommandRecord(CommandRecord):
    # A presentation field only. It is never written to the command or audit stores.
    source: HistorySource


class HistoryResponse(CommandHistoryPage):
    items: list[HistoryCommandRecord]


async def project_history(
    page: CommandHistoryPage, home_id: str, plans: PlanStore, scenes: SceneRunStore
) -> HistoryResponse:
    # Existing step keys only identify what to look up, not what issued the command.
    # Look up each candidate parent once, by the already-authorized home, with bounded concurrency.
    hints = {
        row.id: match.groups()
        for row in page.items
        if row.home_id == home_id
        and row.origin == Origin.UI
        and (match := _STEP_HINT.fullmatch(row.idempotency_key or ""))
    }
    keys = {(kind, parent_id) for kind, parent_id, _ in hints.values()}
    limit = asyncio.Semaphore(4)

    async def load(kind: str, parent_id: str) -> StoredPlan | SceneRun | None:
        async with limit:
            try:
                if kind == "plan":
                    return await plans.get(home_id, parent_id)
                return await scenes.get_run(home_id, parent_id)
            except (DatabaseError, OSError):
                # Losing optional evidence must not hide the rest of command history.
                logger.warning("history provenance unavailable for %s", kind)
                return None

    parent_keys = list(keys)
    parents = dict(
        zip(parent_keys, await asyncio.gather(*(load(*key) for key in parent_keys)), strict=True)
    )

    def source(row: CommandRecord) -> HistorySource:
        if row.home_id != home_id:
            return HistorySource.UNKNOWN
        if row.origin == Origin.AGENT:
            return HistorySource.AGENT
        if row.origin == Origin.AUTOMATION:
            return HistorySource.AUTOMATION
        hint = hints.get(row.id)
        if hint is None:
            reserved = (row.idempotency_key or "").startswith(("plan:", "scene:"))
            return HistorySource.UNKNOWN if reserved else HistorySource.MANUAL
        kind, parent_id, position = hint
        parent = parents[(kind, parent_id)]
        if parent is None or parent.home_id != home_id:
            return HistorySource.UNKNOWN
        pos = int(position)
        if isinstance(parent, StoredPlan):
            if (
                parent.created_by == row.actor_id
                and parent.session_binding == row.session_binding
                and any(
                    step.position == pos and step.command_id == row.id for step in parent.results
                )
            ):
                return HistorySource.ASSISTANT_PLAN
        elif parent.actor_id == row.actor_id and any(
            step.position == pos and step.command_id == row.id for step in parent.steps
        ):
            return HistorySource.SCENE
        return HistorySource.UNKNOWN

    return HistoryResponse(
        **page.model_dump(exclude={"items"}),
        items=[
            HistoryCommandRecord.model_validate(row.model_dump() | {"source": source(row)})
            for row in page.items
        ],
    )
