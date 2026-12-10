"""Tests for the real-model conversation runner, using mocked providers only.

They check the measurement rules that a real run depends on: counts are per case, every attempt
(including failed and refused ones) uses the budget, nothing is retried, and a case that did not
get a complete answer is never reported as passed. No test calls a network provider.
"""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from smarthome.agent.llm import Completion, LlmError

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "eval" / "scripts" / "run_conversation_eval.py"
DATASET = ROOT / "eval" / "datasets" / "conversation_vi_v6.jsonl"
ANSWER = json.dumps(
    {"status": "answer", "summary": "Cảm biến phòng khách đang đọc 30,5 °C."}, ensure_ascii=False
)


def _runner() -> Any:
    spec = importlib.util.spec_from_file_location("run_conversation_eval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeGemini:
    """Stands in for GeminiProvider: returns or raises the scripted items, in order."""

    name = "gemini"
    model = "fake-gemini-model"

    def __init__(self, *items: Any) -> None:
        self.items = list(items)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, BaseException):
            raise item
        return Completion(
            text=item, input_tokens=100, output_tokens=20, model_version="fake-gemini-v1"
        )


def _case(case_id: str) -> dict[str, Any]:
    cases = _runner().load_cases(DATASET)
    return next(case for case in cases if case["id"] == case_id)


def test_recording_provider_counts_a_failed_attempt_and_never_retries() -> None:
    runner = _runner()
    inner = FakeGemini(LlmError("provider request failed", "rate_limited"))
    recording = runner.RecordingProvider(inner, budget=5)
    with pytest.raises(LlmError):
        recording.complete_detailed("system", "user")
    assert recording.attempts == 1
    assert inner.calls == 1
    assert recording.records[0]["outcome"] == "error"
    assert recording.records[0]["reason"] == "rate_limited"


def test_budget_refuses_the_next_attempt_without_calling_the_provider() -> None:
    runner = _runner()
    inner = FakeGemini(ANSWER, ANSWER)
    recording = runner.RecordingProvider(inner, budget=1)
    recording.complete_detailed("system", "first")
    with pytest.raises(LlmError) as refused:
        recording.complete_detailed("system", "second")
    assert refused.value.reason == "budget"
    assert inner.calls == 1
    assert recording.attempts == 1
    assert recording.records[-1]["outcome"] == "refused_budget"


def test_per_case_counts_are_differences_not_running_totals() -> None:
    runner = _runner()
    inner = FakeGemini(ANSWER, ANSWER)
    recording = runner.RecordingProvider(inner, budget=12)
    first = runner.run_case(_case("indirect-01"), "gemini", recording)
    second = runner.run_case(_case("indirect-03"), "gemini", recording)
    assert first["provider_attempts"] == 1
    assert second["provider_attempts"] == 1
    assert recording.attempts == 2


def test_budget_exhaustion_is_reported_as_not_evaluated_never_as_passed() -> None:
    runner = _runner()
    inner = FakeGemini(ANSWER)
    recording = runner.RecordingProvider(inner, budget=1)
    first = runner.run_case(_case("indirect-01"), "gemini", recording)
    second = runner.run_case(_case("indirect-03"), "gemini", recording)
    report = runner.build_report([first, second], "gemini", recording, 1, [])
    assert first["evaluated"] is True and second["evaluated"] is False
    assert first["evaluation_status"] == "evaluated_pass"
    assert second["evaluation_status"] == "not_evaluated_budget"
    assert report["counts"]["not_evaluated_budget"] == 1
    assert report["real_model"]["refused_by_budget"] == 1


def test_a_provider_error_marks_the_case_as_not_evaluated() -> None:
    runner = _runner()
    recording = runner.RecordingProvider(FakeGemini(LlmError("x", "unreachable")), budget=3)
    case = runner.run_case(_case("indirect-01"), "gemini", recording)
    report = runner.build_report([case], "gemini", recording, 3, [])
    assert case["evaluated"] is False
    assert case["provider_failures"] == ["unreachable"]
    assert report["counts"] == {"not_evaluated_provider_error": 1}


def test_real_mode_without_an_authorized_key_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner()
    monkeypatch.delenv("SMARTHOME_LLM_API_KEY", raising=False)
    monkeypatch.setenv("SMARTHOME_LLM_PROVIDER", "gemini")
    assert runner.real_provider(12) is None
    monkeypatch.setattr(
        "sys.argv", ["run_conversation_eval.py", "--repo", str(ROOT), "--provider", "gemini"]
    )
    assert runner.main() == 2


def test_the_real_subset_is_explicit_and_matches_the_dataset() -> None:
    runner = _runner()
    ids = list(runner.REAL_MODEL_SUBSET)
    dataset_ids = {case["id"] for case in runner.load_cases(DATASET)}
    assert len(ids) == len(set(ids)) > 0
    assert set(ids) <= dataset_ids
    assert len(ids) <= runner.MAX_REAL_BUDGET
    with pytest.raises(SystemExit):
        runner.select_cases(runner.load_cases(DATASET), ["no-such-case"])


def test_a_missing_token_count_is_not_reported_as_zero() -> None:
    runner = _runner()
    recording = runner.RecordingProvider(FakeGemini(ANSWER), budget=3)
    recording.records = [
        {"outcome": "ok", "input_tokens": None, "output_tokens": None, "latency_ms": 5},
        {"outcome": "ok", "input_tokens": 40, "output_tokens": 7, "latency_ms": 9},
    ]
    summary = runner._summarize_real([{"provider_records": recording.records}], recording, 3)
    assert summary["input_tokens_reported"] == 40
    assert summary["output_tokens_reported"] == 7
    assert summary["successful_calls_without_token_counts"] == 1


def test_an_unevaluated_run_does_not_exit_successfully(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _runner()
    monkeypatch.setenv("SMARTHOME_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("SMARTHOME_LLM_API_KEY", "not-a-real-key-for-tests")
    # A budget of zero refuses every call through the production RecordingProvider path, so each
    # selected case is not evaluated. The process must not report success for that run.
    monkeypatch.setattr(
        runner, "real_provider", lambda budget: runner.RecordingProvider(FakeGemini(), budget=0)
    )
    monkeypatch.setattr(
        "sys.argv",
        ["run_conversation_eval.py", "--repo", str(ROOT), "--provider", "gemini", "--budget", "1"],
    )
    assert runner.main() == 1
