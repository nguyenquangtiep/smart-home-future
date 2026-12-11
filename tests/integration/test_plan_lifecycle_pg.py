"""Plan lifecycle transactions on PostgreSQL (V6 CP2/CP4).

Each test gets a fresh, migrated database seeded with the demo home (the ``stack`` fixture).
Two store instances mean two database connections, so the races below are real concurrency
inside PostgreSQL, not a single event loop. Needs ``SMARTHOME_TEST_DATABASE_URL``;
without it these tests are skipped locally and CI fails if the variable is missing
(``SMARTHOME_REQUIRE_POSTGRES=1``).
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

from smarthome.control.plans import PlanService, PlanStatus, PlanStep, StoredPlan
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.persistence.plan_store import PostgresPlanStore

HOME = "home-demo"
NOW = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


class _Control:
    """The only parts of ControlService that plan approval and withdrawal use."""

    def now(self) -> datetime:
        return NOW

    async def audit_plan(self, actor: Actor, action: str, detail: dict[str, Any]) -> None:
        return None


def _owner() -> Actor:
    return Actor(user_id="user-owner", home_id=HOME, role=Role.OWNER)


def _steps(device: str) -> list[PlanStep]:
    return [
        PlanStep(
            device_id=device,
            device_name="Thiết bị",
            capability=CapabilityKind("on_off"),
            value=True,
        )
    ]


async def _service(dsn: str) -> tuple[PlanService, PostgresPlanStore]:
    store = await PostgresPlanStore.open(dsn)
    return PlanService(_Control(), store, step_wait_s=0.01), store  # type: ignore[arg-type]


async def _pending(service: PlanService, plan_id: str, device: str) -> StoredPlan:
    return await service.register(_owner(), plan_id, _steps(device))


async def _status(store: PostgresPlanStore, plan_id: str) -> str:
    plan = await store.get(HOME, plan_id)
    assert plan is not None
    return plan.status.value


def test_a_replacement_commits_both_plans_together(stack: Any) -> None:
    async def scenario() -> None:
        service, store = await _service(stack.dsn)
        old = await _pending(service, "1" * 32, "dev-living-light")
        new = await _pending(service, "2" * 32, "dev-bedroom-light")
        await service.approve(_owner(), new.id, new.digest, replaces_plan_id=old.id)
        assert await _status(store, old.id) == "rejected"
        assert await _status(store, new.id) == "approved"
        await store.close()

    asyncio.run(scenario())


def test_a_failed_write_inside_the_transaction_rolls_back_the_first_write(stack: Any) -> None:
    async def scenario() -> None:
        service, store = await _service(stack.dsn)
        old = await _pending(service, "3" * 32, "dev-living-light")
        new = await _pending(service, "4" * 32, "dev-bedroom-light")
        # The first write (old plan withdrawn) matches; the second expects a status that is not
        # there. The whole unit must roll back, so the old plan keeps its status.
        withdrawn = old.model_copy(update={"status": PlanStatus.REJECTED})
        approved = new.model_copy(update={"status": PlanStatus.APPROVED})
        committed = await store.save_all_if(
            [(withdrawn, PlanStatus.PENDING_APPROVAL), (approved, PlanStatus.APPROVED)]
        )
        assert committed is False
        assert await _status(store, old.id) == "pending_approval"
        assert await _status(store, new.id) == "pending_approval"
        await store.close()

    asyncio.run(scenario())


def test_two_replacements_of_one_plan_across_connections_have_one_winner(stack: Any) -> None:
    async def scenario() -> None:
        first_service, first_store = await _service(stack.dsn)
        second_service, second_store = await _service(stack.dsn)
        old = await _pending(first_service, "5" * 32, "dev-living-light")
        a = await _pending(first_service, "6" * 32, "dev-bedroom-light")
        b = await _pending(first_service, "7" * 32, "dev-living-light")
        results = await asyncio.gather(
            first_service.approve(_owner(), a.id, a.digest, replaces_plan_id=old.id),
            second_service.approve(_owner(), b.id, b.digest, replaces_plan_id=old.id),
            return_exceptions=True,
        )
        winners = [r for r in results if isinstance(r, StoredPlan)]
        assert len(winners) == 1
        assert await _status(first_store, old.id) == "rejected"
        approved = [p for p in (a, b) if await _status(first_store, p.id) == "approved"]
        assert len(approved) == 1
        await first_store.close()
        await second_store.close()

    asyncio.run(scenario())


def test_a_replacement_racing_a_withdrawal_leaves_a_consistent_pair(stack: Any) -> None:
    async def scenario() -> None:
        first_service, first_store = await _service(stack.dsn)
        second_service, second_store = await _service(stack.dsn)
        old = await _pending(first_service, "8" * 32, "dev-living-light")
        new = await _pending(first_service, "9" * 32, "dev-bedroom-light")
        results = await asyncio.gather(
            first_service.approve(_owner(), new.id, new.digest, replaces_plan_id=old.id),
            second_service.reject(_owner(), old.id),
            return_exceptions=True,
        )
        approve_result, _reject_result = results
        assert await _status(first_store, old.id) == "rejected"
        new_status = await _status(first_store, new.id)
        assert new_status == (
            "approved" if isinstance(approve_result, StoredPlan) else "pending_approval"
        )
        await first_store.close()
        await second_store.close()

    asyncio.run(scenario())


def test_opposite_replacements_do_not_deadlock(stack: Any) -> None:
    """Each plan tries to replace the other. Rows are locked in one fixed order, so the database
    never reports a deadlock; at most one of the two replacements can commit."""

    async def scenario() -> None:
        first_service, first_store = await _service(stack.dsn)
        second_service, second_store = await _service(stack.dsn)
        a = await _pending(first_service, "a" * 32, "dev-living-light")
        b = await _pending(first_service, "b" * 32, "dev-bedroom-light")
        results = await asyncio.gather(
            first_service.approve(_owner(), a.id, a.digest, replaces_plan_id=b.id),
            second_service.approve(_owner(), b.id, b.digest, replaces_plan_id=a.id),
            return_exceptions=True,
        )
        assert not any(isinstance(r, Exception) and "deadlock" in str(r).lower() for r in results)
        assert sum(isinstance(r, StoredPlan) for r in results) <= 1
        await first_store.close()
        await second_store.close()

    asyncio.run(scenario())


def test_live_plans_are_listed_for_their_household_only(stack: Any) -> None:
    async def scenario() -> None:
        service, store = await _service(stack.dsn)
        live = await _pending(service, "c" * 32, "dev-living-light")
        done = await _pending(service, "d" * 32, "dev-bedroom-light")
        await service.reject(_owner(), done.id)
        listed = [p.id for p in await store.list_live(HOME)]
        assert listed == [live.id]
        assert await store.list_live("home-other") == []
        await store.close()

    asyncio.run(scenario())
