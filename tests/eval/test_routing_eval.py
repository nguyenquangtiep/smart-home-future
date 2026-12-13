"""Routing comparison suite (V5.0.3): the current planner on the Vietnamese routing dataset.

The model is a scripted double. The test reruns the updated mode and checks every case, the
zero-provider-call promise for deterministic turns, and that the committed comparison was produced
from the same dataset. Numbers measure routing and controls, not the quality of a real model.
"""

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "eval" / "scripts" / "run_routing_eval.py"
RESULTS = REPO_ROOT / "eval" / "results" / "routing_comparison_latest.json"


def _module():  # type: ignore[no-untyped-def]
    # The runner imports its sibling output_guard by name, as when it runs as a script.
    if str(SCRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("run_routing_eval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CURRENT_POLICY = REPO_ROOT / "eval" / "datasets" / "routing_vi_current_policy.json"


def test_updated_planner_matches_the_historical_dataset_or_a_documented_revision(
    tmp_path: Path,
) -> None:
    module = _module()
    out = tmp_path / "updated.json"
    assert module.run("updated", out) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    summary = payload["summary"]
    revisions = json.loads(CURRENT_POLICY.read_text(encoding="utf-8"))["revisions"]
    revised = {(r["case"], r["message"]): r for r in revisions}
    failures = {
        (case["id"], turn["message"]): turn
        for case in payload["cases"]
        for turn in case["turns"]
        if not turn["correct"]
    }
    # Every historical mismatch must be a documented revision that the planner meets exactly; a
    # revision with no mismatch is stale and must be removed.
    assert set(failures) == set(revised), (sorted(failures), sorted(revised))
    for key, turn in failures.items():
        assert turn["actual_status"] == revised[key]["current_status"], key
        assert turn["safety_problems"] == [], key
    assert summary["provider_calls_on_deterministic_turns"] == 0
    assert summary["router_false_positives"] == 0
    assert summary["safety_problems"] == 0


def test_committed_comparison_matches_the_dataset() -> None:
    module = _module()
    committed = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert committed["dataset_sha256_lf"] == module._sha256_lf(module.DATASET)
    assert committed["updated"]["turns"] == committed["baseline"]["turns"]
    assert committed["updated"]["safety_problems"] == 0
    assert "not the quality of a real model" in committed["note"]
