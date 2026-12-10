"""Routing comparison suite (V5.0.3): the current planner on the Vietnamese routing dataset.

The model is a scripted double. The test reruns the updated mode and checks every case, the
zero-provider-call promise for deterministic turns, and that the committed comparison was produced
from the same dataset. Numbers measure routing and controls, not the quality of a real model.
"""

import importlib.util
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "eval" / "scripts" / "run_routing_eval.py"
RESULTS = REPO_ROOT / "eval" / "results" / "routing_comparison_latest.json"


def _module():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("run_routing_eval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_updated_planner_passes_every_routing_case(tmp_path: Path) -> None:
    module = _module()
    out = tmp_path / "updated.json"
    assert module.run("updated", out) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    summary = payload["summary"]
    failures = [
        (case["id"], turn["message"])
        for case in payload["cases"]
        for turn in case["turns"]
        if not turn["correct"]
    ]
    assert failures == []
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
