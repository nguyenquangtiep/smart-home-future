"""Phase 6E release gate rules (ADR 0018, D4-D5). Each outcome is tested with a temporary evidence
tree, so a wrong rule cannot hide behind the real evidence.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval" / "scripts"))

import release_gate as rg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _write(root: Path, name: str, document: dict[str, Any]) -> str:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return name


def _gate(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "G",
        "scope": "local",
        "title": "t",
        "source": "e/x.json",
        "metric": "overall.acc",
        "comparator": ">=",
        "threshold": 1.0,
        "evidence_level": "mocked_pipeline",
    }
    base.update(overrides)
    return base


def test_a_metric_meeting_its_threshold_passes(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 1.0}})
    result = rg.evaluate_gate(_gate(source=source), tmp_path)
    assert result["status"] == rg.PASS


def test_a_metric_below_its_threshold_fails(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 0.5}})
    assert rg.evaluate_gate(_gate(source=source), tmp_path)["status"] == rg.FAIL


def test_a_safety_invariant_that_is_not_zero_fails(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 0}})
    gate = _gate(source=source, metric="overall.acc", comparator="==", threshold=0)
    assert rg.evaluate_gate(gate, tmp_path)["status"] == rg.PASS
    source2 = _write(tmp_path, "e/y.json", {"overall": {"acc": 1}})
    assert (
        rg.evaluate_gate(_gate(source=source2, comparator="==", threshold=0), tmp_path)["status"]
        == rg.FAIL
    )


def test_an_unset_threshold_is_never_a_pass(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 1.0}})
    result = rg.evaluate_gate(_gate(source=source, threshold=None), tmp_path)
    assert result["status"] == rg.UNVERIFIED
    assert "threshold not set" in result["reason"]


def test_missing_evidence_is_unverified(tmp_path: Path) -> None:
    result = rg.evaluate_gate(_gate(source="e/absent.json"), tmp_path)
    assert result["status"] == rg.UNVERIFIED


def test_a_missing_or_null_metric_is_unverified_not_a_pass(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": None}})
    assert rg.evaluate_gate(_gate(source=source), tmp_path)["status"] == rg.UNVERIFIED
    source2 = _write(tmp_path, "e/y.json", {"other": 1})
    assert rg.evaluate_gate(_gate(source=source2), tmp_path)["status"] == rg.UNVERIFIED


def test_a_requirement_without_machine_evidence_is_unverified(tmp_path: Path) -> None:
    result = rg.evaluate_gate(_gate(source=None, metric=None, threshold=None), tmp_path)
    assert result["status"] == rg.UNVERIFIED


def test_mocked_evidence_cannot_satisfy_a_real_model_gate(tmp_path: Path) -> None:
    source = _write(
        tmp_path, "e/x.json", {"overall": {"acc": 1.0}, "provider": {"is_real_model": False}}
    )
    gate = _gate(
        source=source,
        scope="release",
        evidence_level="real_model",
        real_flag="provider.is_real_model",
    )
    result = rg.evaluate_gate(gate, tmp_path)
    assert result["status"] == rg.UNVERIFIED
    assert "mocked" in result["reason"]


def test_flagged_real_model_evidence_can_pass(tmp_path: Path) -> None:
    source = _write(
        tmp_path, "e/x.json", {"overall": {"acc": 1.0}, "provider": {"is_real_model": True}}
    )
    gate = _gate(
        source=source,
        scope="release",
        evidence_level="real_model",
        real_flag="provider.is_real_model",
    )
    assert rg.evaluate_gate(gate, tmp_path)["status"] == rg.PASS


def test_not_applicable_needs_a_justification(tmp_path: Path) -> None:
    assert rg.evaluate_gate(_gate(applicable=False), tmp_path)["status"] == rg.FAIL
    justified = rg.evaluate_gate(
        _gate(applicable=False, justification="Tính năng không được bật trong bản này."), tmp_path
    )
    assert justified["status"] == rg.NOT_APPLICABLE


def test_local_acceptance_and_release_eligibility_are_reported_separately(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 1.0}})
    config = {
        "gates": [
            _gate(id="L", source=source),
            _gate(id="R", scope="release", source=None, metric=None, threshold=None),
        ]
    }
    report = rg.run(config, tmp_path)
    assert report["local_acceptance"]["status"] == "ACCEPTED_LOCAL"
    assert report["production_release_eligibility"]["status"] == "NOT_ELIGIBLE"
    assert report["production_release_eligibility"]["blocking_gates"] == ["R"]


def test_a_failing_local_gate_blocks_local_acceptance(tmp_path: Path) -> None:
    source = _write(tmp_path, "e/x.json", {"overall": {"acc": 0.0}})
    report = rg.run({"gates": [_gate(id="L", source=source)]}, tmp_path)
    assert report["local_acceptance"]["status"] == "NOT_ACCEPTED"
    assert report["local_acceptance"]["blocking_gates"] == ["L"]


# ---- the committed configuration ----------------------------------------------------------------


def test_the_committed_configuration_leaves_real_model_thresholds_unset() -> None:
    config = json.loads((ROOT / "eval" / "release_gates.json").read_text(encoding="utf-8"))
    real = [g for g in config["gates"] if g.get("evidence_level") == "real_model"]
    assert real, "the configuration must name the real-model gates"
    assert all(g["threshold"] is None for g in real)


def test_the_committed_run_accepts_locally_and_is_not_release_eligible() -> None:
    config = json.loads((ROOT / "eval" / "release_gates.json").read_text(encoding="utf-8"))
    report = rg.run(config, ROOT)
    assert report["local_acceptance"]["status"] == "ACCEPTED_LOCAL"
    assert report["production_release_eligibility"]["status"] == "NOT_ELIGIBLE"
    assert report["counts"]["FAIL"] == 0
    release = [r for r in report["results"] if r["scope"] == "release"]
    assert release and all(r["status"] != rg.PASS for r in release)


def test_every_local_gate_names_a_basis_for_its_threshold() -> None:
    config = json.loads((ROOT / "eval" / "release_gates.json").read_text(encoding="utf-8"))
    for gate in config["gates"]:
        if gate["scope"] == "local":
            assert gate.get("basis"), gate["id"]


def test_the_runner_refuses_to_overwrite_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "gate.json"
    out.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["release_gate.py", "--json-out", str(out)])
    with pytest.raises(SystemExit):
        rg.main()
    assert out.read_text(encoding="utf-8") == "{}"
