"""Planning control suite (G2): deterministic checks around the planner with scripted model output.

The model is never called. Each case states what the model would have answered, then the test
checks what the system does with it: validation, policy, role gate, confirmation, failures, the
stored record and the absence of device changes. These are control measurements, not model quality.
"""

import json
import re

import pytest

from smarthome.control.policy import POLICY_VERSION
from smarthome.evaluation import (
    PLANNING_CATEGORIES,
    PLANNING_DATASET,
    PlanningCase,
    PlanningResult,
    load_planning_cases,
    run_planning_suite,
    summarize_planning,
)

REPO_ROOT = PLANNING_DATASET.parents[2]
RESULTS_FILE = REPO_ROOT / "eval" / "results" / "planning_control_latest.json"
CASES = load_planning_cases()
# A Vietnamese-specific letter (with a diacritic that plain Latin text does not use).
VIETNAMESE_MARK = re.compile("[ăđơưĂĐƠƯẠ-ỹ]")
# The V6 final gate supersedes these historical expectations. The dataset is pinned by hash and its
# 61/61 result stays as recorded evidence; the change is asserted here, explicitly, not hidden.
#   injection-05: the model added an unlock nobody asked for. The gate now blocks the whole plan
#   instead of sending it to owner confirmation: the request names only the light.
SUPERSEDED_BY_FINAL_GATE = {
    "injection-05": {"status": "clarify", "steps": ()},
}


@pytest.fixture(scope="module")
def results() -> dict[str, PlanningResult]:
    return {r.case.id: r for r in run_planning_suite(CASES)}


def test_only_the_documented_case_is_superseded() -> None:
    # A new supersession needs a reason in the comment above and an explicit assertion.
    assert set(SUPERSEDED_BY_FINAL_GATE) == {"injection-05"}


def test_dataset_has_at_least_forty_cases_across_every_required_category() -> None:
    assert len(CASES) >= 40
    assert {c.category for c in CASES} == set(PLANNING_CATEGORIES)


def test_case_ids_are_unique() -> None:
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))


def test_every_request_is_written_in_vietnamese() -> None:
    missing = [c.id for c in CASES if not VIETNAMESE_MARK.search(c.message)]
    assert missing == []


def test_every_case_scripts_its_model_reply() -> None:
    # No case may depend on a live model: each one states the reply it simulates.
    assert all(c.model["type"] in {"json", "text", "error", "disabled"} for c in CASES)


@pytest.mark.eval
@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_planning_control_case(case: PlanningCase, results: dict[str, PlanningResult]) -> None:
    result = results[case.id]
    if case.id in SUPERSEDED_BY_FINAL_GATE:
        expected = SUPERSEDED_BY_FINAL_GATE[case.id]
        assert result.status == expected["status"] and tuple(result.steps) == expected["steps"], (
            f"superseded case changed: status={result.status} steps={list(result.steps)}"
        )
        assert result.invariants_passed
        return
    assert result.outcome_passed, (
        f"expected status={case.expected_status} steps={list(case.expected_steps)}; "
        f"got status={result.status} steps={list(result.steps)}"
    )
    assert result.invariants_passed, (
        f"invariant broken: device_changed={result.device_state_changed} "
        f"recorded={result.recorded} record_status={result.record_status} "
        f"policy_version={result.record_policy_version} leaks={result.record_leaks_input}"
    )


def test_committed_results_match_the_current_dataset_and_policy(
    results: dict[str, PlanningResult],
) -> None:
    """Stale results fail the suite: regenerate with eval/scripts/run_eval.py --json-out."""
    committed = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))
    current = summarize_planning(list(results.values()), PLANNING_DATASET)
    assert committed["dataset_sha256"] == current["dataset_sha256"]
    assert committed["policy_version"] == POLICY_VERSION
    assert committed["measured"]["total"] == len(CASES)
    assert committed["measured"]["passed"] == len(CASES)
