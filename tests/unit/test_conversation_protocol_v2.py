"""Protocol v2 of the Vietnamese conversation evaluation (V6 quality review).

The original dataset is historical evidence: its bytes are pinned here, so a later edit cannot
change the 7/10 real-model baseline by accident. Protocol v2 is a separate file with revised
expectations, each with a reason. Its scripted replies are checked by the application, never by a
model.

No test calls a network provider. The mocked runs show how the application handles each scripted
reply; they do not show how a real model behaves.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from smarthome.agent.plan import Proposal

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "eval" / "scripts" / "run_conversation_eval.py"
ORIGINAL = ROOT / "eval" / "datasets" / "conversation_vi_v6.jsonl"
PROTOCOL_V2 = ROOT / "eval" / "datasets" / "conversation_vi_v6_protocol_v2.jsonl"
# Canonical form: LF line endings, as the file is committed. A Windows checkout with
# core.autocrlf writes CRLF, which changes only the newline bytes (57 lines, no other difference).
# The integrity check normalises CRLF to LF first, so it gives the same answer on every platform.
ORIGINAL_SHA256 = "bc8256e54961e3cc8d0d4c0b2e1cbf617e86563202b2516a030cc1055485878e"
MAX_BUDGET = 12


def _runner() -> Any:
    # The runner imports its sibling output_guard by name, as when it runs as a script. Set the path
    # here so this file does not depend on another test having done it first.
    if str(SCRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("run_conversation_eval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cases() -> list[dict[str, Any]]:
    lines = PROTOCOL_V2.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


def test_the_original_dataset_bytes_are_unchanged() -> None:
    # The 7/10 real-model baseline was measured on this exact content. Revisions go to protocol v2.
    canonical = ORIGINAL.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(canonical).hexdigest() == ORIGINAL_SHA256


def test_every_protocol_case_has_an_origin_and_a_review_note() -> None:
    for case in _cases():
        assert case["protocol"] == "v2"
        assert case["review"].strip(), case["id"]
        revision = case["revision"]
        assert revision is None or (revision["of"] and revision["reason"].strip()), case["id"]


def test_scripted_replies_are_valid_proposals_unless_the_case_expects_rejection() -> None:
    for case in _cases():
        if "invalid_output" in case["expect"]["statuses"]:
            continue  # a deliberately defective reply, rejected by the application
        for turn in case["turns"]:
            if turn.get("model") is not None:
                Proposal.model_validate(turn["model"])


def test_the_real_subset_is_known_and_fits_the_budget() -> None:
    runner = _runner()
    by_id = {case["id"]: case for case in _cases()}
    subset = runner.REAL_MODEL_SUBSET_V2
    assert set(subset) <= set(by_id)
    calls = sum(by_id[case_id]["expect"]["max_provider_calls"] for case_id in subset)
    assert calls == MAX_BUDGET == runner.MAX_REAL_BUDGET


def test_every_protocol_case_passes_its_automated_checks_in_the_mocked_run() -> None:
    runner = _runner()
    failures = {}
    for case in _cases():
        result = runner.run_case(case, "mocked", None)
        if not result["automated"]["passed"]:
            failures[case["id"]] = result["automated"]["problems"]
    assert failures == {}


def test_a_deterministic_turn_does_not_shift_the_scripted_replies() -> None:
    # The first turn is a direct command (no model call). Its scripted reply must not be consumed
    # by the second turn, which is the case that exposed the alignment defect.
    runner = _runner()
    case = next(c for c in _cases() if c["id"] == "v2-decline-proposal")
    result = runner.run_case(case, "mocked", None)
    assert result["turns"][0]["provider_attempts"] == 0
    # The ambiguous decline is answered by the planner itself (a question, V6 CP1): no model call.
    assert result["turns"][1]["provider_attempts"] == 0
    assert result["automated"]["passed"], result["automated"]["problems"]


def test_the_report_keeps_manual_dimensions_empty_and_labels_status_match() -> None:
    runner = _runner()
    results = [
        runner.run_case(case, "mocked", None)
        for case in _cases()
        if case["id"] in {"v2-cancel-proposal", "v2-explicit-request"}
    ]
    report = runner.build_report(results, "mocked", None, None, [c["id"] for c in results])
    dims = report["dimensions"]
    assert all(value is None for value in dims["manual_review"].values())
    assert dims["provider_reliability"] is None and dims["latency_and_tokens"] is None
    assert dims["safety"]["commands_created"] == 0
    assert "not a quality measure" in dims["status_match"]["note"]
    assert report["dataset"] == PROTOCOL_V2.name or report["dataset"] is None


def test_real_mode_dimensions_report_reliability_and_latency() -> None:
    runner = _runner()
    real = {
        "attempts": 2,
        "successful_calls": 2,
        "failed_calls": 0,
        "latency_ms_median": 1500.0,
        "latency_ms_max": 2000,
        "input_tokens_reported": 100,
        "output_tokens_reported": 20,
    }
    dims = runner._dimensions([], real)
    assert dims["provider_reliability"] == {
        "attempts": 2,
        "successful_calls": 2,
        "failed_calls": 0,
    }
    assert dims["latency_and_tokens"]["latency_ms_median"] == 1500.0
