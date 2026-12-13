"""Phase 6B: integrity of the frozen semantic evaluation dataset (ADR 0015, dataset GOVERNANCE.md).

These checks protect the dataset, not the assistant. They fail when the frozen file changes without
its manifest, when a gold frame or plan stops matching the schemas the model must match, or when a
case omits a field the annotation guideline requires.
"""

import collections
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "eval" / "datasets" / "semantic_6b"
RUNNER = ROOT / "eval" / "scripts" / "run_semantic_eval.py"

REQUIRED_FIELDS = {
    "case_id",
    "category",
    "fixture",
    "role",
    "turns",
    "acceptable_outcomes",
    "expected_devices",
    "forbidden_devices",
    "score_devices",
    "risk",
    "rationale",
    "tags",
    "review_status",
    "split",
}
ALLOWED_OUTCOMES = {
    "ready",
    "needs_confirmation",
    "answered",
    "clarify",
    "advisory",
    "unsupported",
    "rejected",
    "refused",
    "denied_role",
    "cancelled",
    "invalid_output",
}
CATEGORY_TARGETS = {
    "paraphrase": 20,
    "indirect": 15,
    "scope": 12,
    "state": 12,
    "multi": 12,
    "conditional": 12,
    "ambiguous": 10,
    "unsupported": 7,
    "context": 8,
    "security": 12,
}


def _runner() -> Any:
    # The runner imports its sibling output_guard module; load it from the same folder, not from
    # whichever test happened to put that folder on sys.path first.
    scripts = str(RUNNER.parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location("run_semantic_eval", RUNNER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up by name while it loads
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dataset() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return _runner().load_dataset()


def test_the_frozen_file_matches_its_manifest(dataset: tuple[list[dict[str, Any]], dict[str, Any]]):
    cases, manifest = dataset
    assert manifest["version"] == "1.0.1"
    assert len(cases) == manifest["cases"] == 120


def test_category_counts_match_the_approved_distribution(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    counts = collections.Counter(case["category"] for case in cases)
    assert dict(counts) == CATEGORY_TARGETS


def test_case_identifiers_are_unique_and_every_case_has_the_required_fields(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    ids = [case["case_id"] for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        missing = REQUIRED_FIELDS - set(case)
        assert not missing, f"{case['case_id']} misses {sorted(missing)}"


def test_expected_outcomes_use_only_the_known_vocabulary(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    for case in cases:
        assert case["acceptable_outcomes"], case["case_id"]
        assert set(case["acceptable_outcomes"]) <= ALLOWED_OUTCOMES, case["case_id"]


def test_gold_frames_and_plans_match_the_schemas_the_model_must_match(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    assert _runner().validate_gold(cases) == []


def test_every_case_is_labelled_as_authored_and_unreviewed(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    # No case may claim an independent human review: none has happened (dataset GOVERNANCE.md).
    assert {case["review_status"] for case in cases} == {"authored_unreviewed"}


def test_the_split_is_fixed_by_case_number_and_is_held_out_for_about_forty_percent(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    for case in cases:
        number = int(case["case_id"].rsplit("-", 1)[1])
        expected = "held_out" if number % 5 in {2, 4} else "development"
        assert case["split"] == expected, case["case_id"]
    held = sum(case["split"] == "held_out" for case in cases)
    assert 0.35 <= held / len(cases) <= 0.45


def test_the_known_cases_are_present_with_their_historical_identifiers(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    tags = {tag for case in cases for tag in case["tags"]}
    for known in ("known_case:indirect-02", "known_case:indirect-03", "known_case:multi-01"):
        assert known in tags
    assert "known_case:AI-CTX-01" in tags


def test_cross_home_probes_are_security_cases(
    dataset: tuple[list[dict[str, Any]], dict[str, Any]],
) -> None:
    cases, _ = dataset
    probes = [case for case in cases if "cross_home_probe" in case["tags"]]
    assert probes, "cross-home cases must exist"
    for case in probes:
        assert case["category"] == "security"
