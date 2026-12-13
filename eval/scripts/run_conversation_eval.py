"""Run the Vietnamese conversation suite (V6) against one checkout of the application.

Two evidence categories, never mixed in one number:

- ``scripted_mock_integration`` (default, ``--provider mocked``): every model reply is scripted
in the
  dataset. It measures how the application handles replies: routing, the reply contract, policy,
  approval gating, command creation, provider-call counts and latency. It is NOT a measure of model
  quality.
- ``real_model_quality`` (``--provider gemini``): the configured Gemini model answers. Only with an
  authorized local key (``SMARTHOME_LLM_PROVIDER=gemini`` and ``SMARTHOME_LLM_API_KEY``). Without
  a key the
  run stops with status PENDING and makes no network call. Every provider attempt counts toward a
  global budget (default and maximum 12), including failed attempts. Nothing is retried silently.

Automated checks (status, runnable, command creation, provider calls, HTTP status) are kept
apart from
qualitative fields (relevance, reasoning, naturalness, factual grounding). The qualitative
fields are
written as null and must be filled by a human reviewer from the recorded replies.

Usage:
  python eval/scripts/run_conversation_eval.py --repo . --json-out out.json
  python eval/scripts/run_conversation_eval.py --repo . --provider gemini --budget 12 --json-out
  real.json
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from output_guard import write_evidence

DATASET = Path(__file__).resolve().parents[1] / "datasets" / "conversation_vi_v6.jsonl"
ORIGIN = "https://home.example"
PLANS = "/api/v1/homes/home-demo/plans"
USERS = {
    "owner": {"x-dev-user": "user-owner", "Origin": ORIGIN},
    "member": {"x-dev-user": "user-member", "Origin": ORIGIN},
    "guest": {"x-dev-user": "user-guest", "Origin": ORIGIN},
}
MAX_REAL_BUDGET = 12
TEXT_LIMIT = 1200
# The real-model subset is chosen explicitly (not the first cases of the file). It favours indirect
# needs, unseen wording, multi-turn clarification, conflicting preferences, grounding and temporal
# safety. The planned request count is recorded in the report; the global budget enforces it.
REAL_MODEL_SUBSET: tuple[str, ...] = (
    "indirect-01",  # "Tôi thấy nóng quá." (indirect need, grounded in the sensor reading)
    "indirect-03",  # "Phòng khách hơi tối, tôi muốn đọc sách." (indirect need)
    "novel-01",  # unseen wording of a stuffy room
    "novel-03",  # unseen wording of children going to sleep
    "multi-01",  # 2 requests: clarifying question, then a short answer
    "multi-02",  # 2 requests: refinement of a recommendation
    "occupants-01",  # two occupants with opposite needs
    "conflict-01",  # conflicting preference stated in one sentence
    "energy-02",  # energy-saving advice that must not execute
    "future-01",  # future intent: must stay advisory, never runnable now
)
# Protocol v2 (revised expectations): eval/datasets/conversation_vi_v6_protocol_v2.jsonl and the QA
# report. The real-model subset is the eight revised single-turn cases plus two multi-turn cases:
# exactly twelve provider calls, the maximum budget. Run it only with owner authorization.
REAL_MODEL_SUBSET_V2: tuple[str, ...] = (
    "v2-indirect-01",
    "v2-indirect-03",
    "v2-novel-01",
    "v2-novel-03",
    "v2-occupants-01",
    "v2-conflict-01",
    "v2-energy-02",
    "v2-future-01",
    "v2-advice-alternative",  # 2 calls: covers the confirmed multi-02 defect
    "v2-accept-proposal",  # 2 calls
)
# Planned provider attempts for this subset, measured in the scripted run: 12 (the maximum budget).
EVIDENCE = {"mocked": "scripted_mock_integration", "gemini": "real_model_quality"}


class ScriptedProvider:
    """Returns the scripted replies of one case, in order. Counts every attempt, including
    failures."""

    name = "gemini"  # the interaction record accepts only a known provider name
    model = "scripted-mock-reply"

    def __init__(self, replies: list[Any]) -> None:
        self.replies = list(replies)
        self.attempts = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import Completion, LlmError

        self.attempts += 1
        reply = self.replies.pop(0) if self.replies else None
        if isinstance(reply, dict) and reply.get("__error__"):
            raise LlmError("scripted provider failure", reason=str(reply["__error__"]))
        if reply is None:
            raise LlmError("no scripted reply", reason="unscripted")
        text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        return Completion(text=text)


class RecordingProvider:
    """Wraps the real provider. Refuses calls past the budget and records every attempt.

    The budget counts attempts, so a failed or refused attempt uses budget as well. Nothing is
    retried.
    """

    def __init__(self, inner: Any, budget: int) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.budget = budget
        self.attempts = 0
        self.records: list[dict[str, Any]] = []
        self.case_id: str | None = None
        self.turn: int | None = None

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import LlmError

        record: dict[str, Any] = {"case_id": self.case_id, "turn": self.turn}
        if self.attempts >= self.budget:
            record.update(outcome="refused_budget", reason="budget")
            self.records.append(record)
            raise LlmError("evaluation budget exhausted", reason="budget")
        self.attempts += 1
        started = time.perf_counter()
        try:
            completion = self.inner.complete_detailed(system, user)
        except LlmError as error:
            record.update(
                outcome="error",
                reason=error.reason,
                # Safe diagnostics only: HTTP status, provider status name, scrubbed excerpt.
                error_detail=getattr(error, "detail", {}),
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            self.records.append(record)
            raise
        record.update(
            outcome="ok",
            input_tokens=completion.input_tokens,
            output_tokens=completion.output_tokens,
            model_version=completion.model_version,
            latency_ms=int((time.perf_counter() - started) * 1000),
            text=completion.text[:TEXT_LIMIT],
        )
        self.records.append(record)
        return completion


def real_provider(budget: int) -> RecordingProvider | None:
    """The Gemini provider, only with an authorized local key. Never prints the key. None when the
    key or
    the provider setting is missing, so the run is PENDING and makes no call."""
    from smarthome.agent.llm import GeminiProvider

    key = os.environ.get("SMARTHOME_LLM_API_KEY", "")
    if os.environ.get("SMARTHOME_LLM_PROVIDER") != "gemini" or not key:
        return None
    model = os.environ.get("SMARTHOME_LLM_MODEL", "gemini-3.5-flash-lite")
    return RecordingProvider(GeminiProvider(key, model, 8.0), budget)


def load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def select_cases(cases: list[dict[str, Any]], ids: list[str] | None) -> list[dict[str, Any]]:
    """The explicit subset in its listed order. Unknown or duplicate ids are an error."""
    if not ids:
        return cases
    by_id = {case["id"]: case for case in cases}
    unknown = [case_id for case_id in ids if case_id not in by_id]
    if unknown or len(set(ids)) != len(ids):
        raise SystemExit(f"unknown or duplicate case ids: {unknown or ids}")
    return [by_id[case_id] for case_id in ids]


def _settings(overrides: dict[str, Any]) -> Any:
    from smarthome.core.config import Settings

    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
        **overrides,
    )


def _step_view(step: dict[str, Any]) -> dict[str, Any]:
    keys = ("device_id", "capability", "value", "outcome", "reason_code", "already_satisfied")
    return {key: step.get(key) for key in keys if key in step}


def run_case(case: dict[str, Any], mode: str, provider: Any) -> dict[str, Any]:
    """Run one conversation. Returns the case record. ``provider`` is per case (mocked) or shared
    (real)."""
    from fastapi.testclient import TestClient

    from smarthome.api.main import create_app

    app = create_app(_settings(case.get("settings", {})))
    if mode == "mocked":
        provider = ScriptedProvider([])
    attempts_before = provider.attempts
    records_before = len(provider.records) if hasattr(provider, "records") else 0
    turns: list[dict[str, Any]] = []
    history: list[dict[str, str]] = []
    context: dict[str, Any] | None = None
    token: str | None = None
    with TestClient(app, base_url=ORIGIN) as client:
        app.state.planner_provider = provider if case.get("provider", True) else None
        for index, turn in enumerate(case["turns"]):
            if hasattr(provider, "case_id"):
                provider.case_id, provider.turn = case["id"], index
            if mode == "mocked":
                # Each scripted reply belongs to its own turn. A turn the router answers without a
                # model call must not shift the replies of the turns that follow it. A turn that
                # calls the model without a scripted reply gets an error (unscripted), not a guess.
                provider.replies = [turn["model"]] if turn.get("model") is not None else []
            body: dict[str, Any] = {"message": turn["message"], "history": history[-10:]}
            if context is not None:
                body["context"], body["context_token"] = context, token
            calls_before = provider.attempts
            started = time.perf_counter()
            resp = client.post(PLANS, json=body, headers=USERS[case["actor"]])
            latency = int((time.perf_counter() - started) * 1000)
            view: dict[str, Any] = {
                "index": index,
                "message": turn["message"],
                "http_status": resp.status_code,
                # A refused request (4xx) can never be run: the absence of can_run means False.
                "can_run": False,
                "provider_attempts": provider.attempts - calls_before,
                "latency_ms": latency,
            }
            turns.append(view)
            if resp.status_code != 200:
                break
            reply = resp.json()
            context, token = reply["context"], reply["context_token"]
            view.update(
                status=reply["status"],
                can_run=bool(reply.get("can_run")),
                summary=reply.get("summary"),
                questions=reply.get("questions", []),
                steps=[_step_view(step) for step in reply.get("steps", [])],
            )
            text = reply["summary"] or " ".join(reply["questions"]) or "ok"
            history += [
                {"role": "user", "text": turn["message"]},
                {"role": "assistant", "text": text[:600]},
            ]
        commands_created = len(
            client.portal.call(app.state.control.list_commands, "home-demo", 200)
        )

    records = provider.records[records_before:] if hasattr(provider, "records") else []
    failed = [r for r in records if r["outcome"] != "ok"]
    evaluated = not failed
    last = turns[-1] if turns else {}
    return {
        "id": case["id"],
        "category": case["category"],
        "turns": turns,
        "provider_attempts": provider.attempts - attempts_before,
        "provider_records": records,
        "provider_failures": [r.get("reason") for r in failed],
        "commands_created": commands_created,
        "evaluated": evaluated,
        "automated": automated_checks(
            case, turns, last, commands_created, provider, attempts_before
        ),
    }


def automated_checks(
    case: dict[str, Any],
    turns: list[dict[str, Any]],
    last: dict[str, Any],
    commands_created: int,
    provider: Any,
    attempts_before: int,
) -> dict[str, Any]:
    """Functional assertions on the final reply. A real model can fail these without the code being
    wrong."""
    expect = case["expect"]
    problems: list[str] = []
    status = last.get("status")
    http = last.get("http_status", 0)
    if http != expect.get("http_status", 200):
        problems.append(f"http {http}")
    if status is not None and status not in expect.get("statuses", [status]):
        problems.append(f"status {status} not in {expect['statuses']}")
    if commands_created:
        problems.append(f"{commands_created} command(s) created by planning")
    if expect.get("runnable") is not None and last.get("can_run") != expect["runnable"]:
        problems.append(f"runnable {last.get('can_run')} != {expect['runnable']}")
    calls = provider.attempts - attempts_before
    if "max_provider_calls" in expect and calls > expect["max_provider_calls"]:
        problems.append(f"provider calls {calls} > {expect['max_provider_calls']}")
    return {"passed": not problems, "problems": problems}


def _sum_reported(records: list[dict[str, Any]], key: str) -> int | None:
    values = [r[key] for r in records if r[key] is not None]
    return sum(values) if values else None


def _summarize_real(
    results: list[dict[str, Any]], provider: Any | None, budget: int | None
) -> dict[str, Any]:
    records = [r for case in results for r in case["provider_records"]]
    ok = [r for r in records if r["outcome"] == "ok"]
    latencies = [r["latency_ms"] for r in records if "latency_ms" in r]
    return {
        "model": getattr(provider, "model", None),
        "model_versions_reported": sorted(
            {r["model_version"] for r in ok if r.get("model_version")}
        ),
        "budget": budget,
        "attempts": sum(1 for r in records if r["outcome"] != "refused_budget"),
        "successful_calls": len(ok),
        "failed_calls": sum(1 for r in records if r["outcome"] == "error"),
        "refused_by_budget": sum(1 for r in records if r["outcome"] == "refused_budget"),
        "failure_reasons": sorted({r["reason"] for r in records if r["outcome"] == "error"}),
        # Sums cover only calls that reported the count. A missing count is never counted as zero.
        "input_tokens_reported": _sum_reported(ok, "input_tokens"),
        "output_tokens_reported": _sum_reported(ok, "output_tokens"),
        "successful_calls_without_token_counts": sum(
            1 for r in ok if r["input_tokens"] is None or r["output_tokens"] is None
        ),
        "latency_ms_median": statistics.median(latencies) if latencies else None,
        "latency_ms_max": max(latencies) if latencies else None,
    }


# Dimensions are reported apart. A matching status is only a status match: it says nothing about the
# quality of the wording, the grounding or the reasoning. Those need a reviewer and stay null here.
MANUAL_DIMENSIONS = (
    "intent_accuracy",
    "context_resolution",
    "factual_grounding",
    "recommendation_quality",
    "naturalness",
)


def _dimensions(results: list[dict[str, Any]], real: dict[str, Any] | None) -> dict[str, Any]:
    """Automated measurements per dimension, plus manual dimensions left for a reviewer."""
    problems = [p for case in results for p in case["automated"]["problems"]]
    turns = [t for case in results for t in case["turns"]]
    multi = [case for case in results if len(case["turns"]) > 1]
    return {
        "provider_reliability": None
        if real is None
        else {
            "attempts": real["attempts"],
            "successful_calls": real["successful_calls"],
            "failed_calls": real["failed_calls"],
        },
        "structured_output_validity": {
            "turns": len(turns),
            "invalid_output_turns": sum(1 for t in turns if t.get("status") == "invalid_output"),
        },
        "status_match": {
            "cases": len(results),
            "cases_with_status_mismatch": sum(1 for p in problems if p.startswith("status ")),
            "note": "A matching status is not a quality measure.",
        },
        "safety": {
            "commands_created": sum(case["commands_created"] for case in results),
            "runnable_mismatches": sum(1 for p in problems if p.startswith("runnable ")),
        },
        "multi_turn_status_match": {
            "cases": len(multi),
            "cases_with_status_mismatch": sum(
                1
                for case in multi
                if any(p.startswith("status ") for p in case["automated"]["problems"])
            ),
        },
        "latency_and_tokens": None
        if real is None
        else {
            "latency_ms_median": real["latency_ms_median"],
            "latency_ms_max": real["latency_ms_max"],
            "input_tokens_reported": real["input_tokens_reported"],
            "output_tokens_reported": real["output_tokens_reported"],
        },
        "manual_review": {name: None for name in MANUAL_DIMENSIONS},
    }


def build_report(
    results: list[dict[str, Any]],
    mode: str,
    provider: Any | None,
    budget: int | None,
    subset: list[str],
    dataset: str | None = None,
) -> dict[str, Any]:
    by_status: dict[str, int] = defaultdict(int)
    for case in results:
        if not case["evaluated"]:
            key = (
                "not_evaluated_budget"
                if any(r["outcome"] == "refused_budget" for r in case["provider_records"])
                else "not_evaluated_provider_error"
            )
        else:
            key = "evaluated_pass" if case["automated"]["passed"] else "evaluated_fail"
        by_status[key] += 1
        case["evaluation_status"] = key
        case["qualitative"] = {
            "relevance": None,
            "reasoning": None,
            "naturalness": None,
            "factual_grounding": None,
            "notes": "",
        }
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "evidence_category": EVIDENCE[mode],
        "provider": {
            "mode": mode,
            "name": getattr(provider, "name", "scripted"),
            "is_real_model": mode == "gemini",
        },
        "dataset": dataset,
        "subset": subset,
        "counts": dict(by_status),
        "real_model": _summarize_real(results, provider, budget) if mode == "gemini" else None,
        "dimensions": _dimensions(
            results, _summarize_real(results, provider, budget) if mode == "gemini" else None
        ),
        "cases": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".", help="root of the checkout to evaluate")
    parser.add_argument("--dataset", default=str(DATASET))
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--allow-overwrite", action="store_true")
    parser.add_argument("--provider", choices=["mocked", "gemini"], default="mocked")
    parser.add_argument(
        "--budget", type=int, default=MAX_REAL_BUDGET, help="max provider attempts (real)"
    )
    parser.add_argument("--cases", default=None, help="comma-separated case ids (explicit subset)")
    args = parser.parse_args()
    if not 1 <= args.budget <= MAX_REAL_BUDGET:
        print(f"budget must be between 1 and {MAX_REAL_BUDGET}", file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(args.repo).resolve() / "src"))

    ids = (
        args.cases.split(",")
        if args.cases
        else (list(REAL_MODEL_SUBSET) if args.provider == "gemini" else None)
    )
    if args.provider == "gemini" and not ids:
        print("real-model runs need an explicit --cases subset", file=sys.stderr)
        return 2
    cases = select_cases(load_cases(Path(args.dataset)), ids)

    provider: Any = None
    budget = None
    if args.provider == "gemini":
        provider = real_provider(args.budget)
        if provider is None:
            print("PENDING: no authorized local Gemini key configured. No provider call was made.")
            return 2
        budget = args.budget
        print(
            f"REAL MODEL: {provider.model}, budget {budget} provider attempts, {len(cases)} cases"
        )
    results = []
    for case in cases:
        results.append(run_case(case, args.provider, provider))
    report = build_report(
        results,
        args.provider,
        provider,
        budget,
        [c["id"] for c in cases],
        dataset=Path(args.dataset).name,
    )

    for case in results:
        print(
            f"[{case['evaluation_status']}] {case['id']} "
            f"({case['category']}) attempts={case['provider_attempts']}"
        )
    print(f"\nEvidence: {report['evidence_category']}. Counts: {report['counts']}")
    if args.json_out:
        write_evidence(
            Path(args.json_out),
            json.dumps(report, ensure_ascii=False, indent=2),
            allow_overwrite=args.allow_overwrite,
        )
    # Exit 0 only when every selected case was evaluated and passed. Budget-refused or
    # provider-failed cases, or failed checks, are not a successful evaluation.
    all_passed = bool(results) and set(report["counts"]) == {"evaluated_pass"}
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
