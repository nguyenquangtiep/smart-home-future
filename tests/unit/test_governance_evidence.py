"""Governance evidence snapshot (G3): the dashboard copy of the register and evaluation results must
match the repository sources exactly, and the parsers must classify control status correctly.
Also covers the stored-plan outcome count used by the governance summary.
"""

import asyncio
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

from smarthome.control.plans import PlanStatus, StoredPlan
from smarthome.persistence.plan_store import MemoryPlanStore

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "web" / "src" / "governance" / "evidence.snapshot.json"


def _exporter() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "export_governance_evidence", ROOT / "scripts" / "export_governance_evidence.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_snapshot_matches_the_repository_sources() -> None:
    exporter = _exporter()
    expected = json.loads(exporter.render(exporter.build_snapshot()))
    committed = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert committed == expected, "run: python scripts/export_governance_evidence.py"


def test_snapshot_has_twenty_one_risks_and_twenty_four_controls() -> None:
    # V5.0.2 added R-15..R-17 and C-18..C-20 (AI quota and demo AI scope); V5.0.3 added
    # R-18, R-19 and C-21..C-24 (deterministic routing, signed context, advisory, request limit).
    # Phase 6E added R-20 (personalization) and R-21 (review-label misreading).
    # It added no C- controls.
    committed = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert len(committed["risks"]) == 21
    assert len(committed["controls"]) == 24
    assert {risk["id"] for risk in committed["risks"]} == {f"R-{n:02d}" for n in range(1, 22)}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("**Đã xác minh** (kịch bản giả lập)", "verified"),
        ("**Xác minh một phần** (chưa có PostgreSQL)", "partial"),
        ("**Đã xác minh một phần** (mã đã có, chưa chạy)", "mixed"),
        ("**Kế hoạch**", "planned"),
    ],
)
def test_control_status_wording_maps_to_one_category(text: str, expected: str) -> None:
    assert _exporter().classify_control(text) == expected


def test_unknown_control_status_wording_is_refused() -> None:
    with pytest.raises(ValueError):
        _exporter().classify_control("Hoàn thành")


def test_stored_plan_outcomes_count_only_the_requested_household_and_range() -> None:
    store = MemoryPlanStore()

    def plan(index: int, home: str, status: PlanStatus, created: datetime) -> StoredPlan:
        return StoredPlan(
            id=f"plan-{index}",
            home_id=home,
            status=status,
            created_by="user-owner",
            created_at=created,
            expires_at=created,
            steps=[],
            digest="d",
        )

    inside = datetime(2026, 12, 2, 10, tzinfo=UTC)
    outside = datetime(2026, 12, 9, 10, tzinfo=UTC)
    asyncio.run(store.create(plan(1, "home-a", PlanStatus.SUCCEEDED, inside)))
    asyncio.run(store.create(plan(2, "home-a", PlanStatus.PENDING_APPROVAL, inside)))
    asyncio.run(store.create(plan(3, "home-a", PlanStatus.SUCCEEDED, outside)))
    asyncio.run(store.create(plan(4, "home-b", PlanStatus.SUCCEEDED, inside)))

    counts = asyncio.run(
        store.count_by_status(
            "home-a",
            since=datetime(2026, 12, 1, tzinfo=UTC),
            until=datetime(2026, 12, 3, tzinfo=UTC),
        )
    )
    assert counts == {"succeeded": 1, "pending_approval": 1}
