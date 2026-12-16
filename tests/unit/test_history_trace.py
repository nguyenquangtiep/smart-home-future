"""Read-side corroboration uses only stored links for the current household."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from psycopg import OperationalError

from smarthome.api.history_trace import project_history
from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.control.history import CommandHistoryPage
from smarthome.control.plans import PlanStepResult, StoredPlan
from smarthome.control.policy import Origin
from smarthome.domain.capabilities import CapabilityKind

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def row(command_id: str, key: str | None = None, **updates: object) -> CommandRecord:
    return CommandRecord(
        id=command_id,
        home_id="home-example",
        device_id="lamp",
        capability=CapabilityKind.ON_OFF,
        value=True,
        actor_id="household-member",
        origin=Origin.UI,
        status=CommandStatus.SUCCEEDED,
        idempotency_key=key,
        created_at=NOW,
        updated_at=NOW,
    ).model_copy(update=updates)


def page(*records: CommandRecord) -> CommandHistoryPage:
    return CommandHistoryPage(
        items=list(records),
        total=len(records),
        page=1,
        page_size=20,
        total_pages=1,
        timezone="Asia/Ho_Chi_Minh",
    )


def test_history_source_requires_a_matching_stored_command_link() -> None:
    records = (
        row("linked", "plan:example:1", session_binding="bound"),
        row("unlinked", "plan:example:2", session_binding="bound"),
        row("different-binding", "plan:example:3", session_binding="other"),
        row("direct"),
    )
    plan = StoredPlan.model_construct(
        home_id="home-example",
        created_by="household-member",
        session_binding="bound",
        results=[
            PlanStepResult(position=1, command_id="linked"),
            PlanStepResult(position=2, command_id=None),
            PlanStepResult(position=3, command_id="different-binding"),
        ],
    )
    plans = AsyncMock()
    plans.get.return_value = plan
    scenes = AsyncMock()
    response = asyncio.run(project_history(page(*records), "home-example", plans, scenes))

    assert [item.source for item in response.items] == [
        "assistant_plan",
        "unknown",
        "unknown",
        "manual",
    ]
    plans.get.assert_awaited_once_with("home-example", "example")
    scenes.get_run.assert_not_awaited()
    assert "session_binding" not in response.model_dump()["items"][0]
    assert "results" not in response.model_dump()["items"][0]


def test_missing_optional_source_does_not_remove_history_rows() -> None:
    plans = AsyncMock()
    plans.get.side_effect = OperationalError("source temporarily unavailable")
    scenes = AsyncMock()
    response = asyncio.run(
        project_history(page(row("first", "plan:example:1")), "home-example", plans, scenes)
    )
    assert response.items[0].id == "first"
    assert response.items[0].source == "unknown"
