"""Run the Vietnamese conversation suite (V6 CP5) against one checkout of the application.

Every model reply is scripted (``model`` in each turn), so this suite measures the application's
handling of replies: routing, the reply contract, policy, approval gating, command creation,
provider-call counts and latency. It does NOT measure the quality of a real language model, and
its numbers must not be reported as model intelligence. Real-model runs use
``--provider gemini`` and are blocked unless an authorized key is configured and a budget is given.

Usage:
  python eval/scripts/run_conversation_eval.py --repo . --json-out out.json
  python eval/scripts/run_conversation_eval.py --repo <baseline-worktree> --json-out base.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MODE: dict[str, Any] = {"provider": "mocked", "real": None}
DATASET = Path(__file__).resolve().parents[1] / "datasets" / "conversation_vi_v6.jsonl"
ORIGIN = "https://home.example"
PLANS = "/api/v1/homes/home-demo/plans"
USERS = {
    "owner": {"x-dev-user": "user-owner", "Origin": ORIGIN},
    "member": {"x-dev-user": "user-member", "Origin": ORIGIN},
    "guest": {"x-dev-user": "user-guest", "Origin": ORIGIN},
}


class MockedProvider:
    """Mocked model: returns scripted replies in order. Counts every call, including failures."""

    # The interaction record accepts only a known provider name. The label "gemini" here names the
    # slot of the real provider; the model string and the report make clear that replies are mocked.
    name = "gemini"
    model = "scripted-mock-reply"

    def __init__(self, replies: list[dict[str, Any] | str | None]) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import Completion, LlmError

        self.calls += 1
        reply = self.replies.pop(0) if self.replies else None
        if isinstance(reply, dict) and reply.get("__error__"):
            raise LlmError("scripted provider failure", reason=str(reply["__error__"]))
        if reply is None:
            raise LlmError("no scripted reply", reason="unscripted")
        text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        return Completion(text=text, input_tokens=None, output_tokens=None)


class BudgetedProvider:
    """Wraps the real provider and refuses further calls once the request budget is spent."""

    def __init__(self, inner: Any, budget: int) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.budget = budget
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import LlmError

        if self.calls >= self.budget:
            raise LlmError("evaluation budget exhausted", reason="budget")
        self.calls += 1
        return self.inner.complete_detailed(system, user)


def real_provider(budget: int) -> BudgetedProvider | None:
    """The Gemini provider, only with an authorized local key. Never prints the key. None when
    the key or the provider setting is missing (the run is then PENDING, with no network call)."""
    import os

    from smarthome.agent.llm import GeminiProvider

    key = os.environ.get("SMARTHOME_LLM_API_KEY", "")
    if os.environ.get("SMARTHOME_LLM_PROVIDER") != "gemini" or not key:
        return None
    model = os.environ.get("SMARTHOME_LLM_MODEL", "gemini-3.5-flash-lite")
    return BudgetedProvider(GeminiProvider(key, model, 8.0), budget)


def load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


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


@dataclass
class CaseResult:
    id: str
    category: str
    passed: bool
    status: str | None
    http_status: int
    commands_created: int
    runnable: bool
    provider_calls: int
    latency_ms: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def run_case(case: dict[str, Any]) -> CaseResult:
    from fastapi.testclient import TestClient

    from smarthome.api.main import create_app

    app = create_app(_settings(case.get("settings", {})))
    replies = [model for turn in case["turns"] for model in _expand(turn.get("model"))]
    provider: Any = MockedProvider(replies) if MODE["provider"] == "mocked" else MODE["real"]
    with TestClient(app, base_url=ORIGIN) as client:
        app.state.planner_provider = provider if case.get("provider", True) else None
        history: list[dict[str, str]] = []
        context: dict[str, Any] | None = None
        token: str | None = None
        last: Any = None
        latencies: list[int] = []
        for turn in case["turns"]:
            body: dict[str, Any] = {"message": turn["message"], "history": history[-10:]}
            if context is not None:
                body["context"], body["context_token"] = context, token
            started = time.perf_counter()
            resp = client.post(PLANS, json=body, headers=USERS[case["actor"]])
            latencies.append(int((time.perf_counter() - started) * 1000))
            last = resp
            if resp.status_code != 200:
                break
            reply = resp.json()
            context, token = reply["context"], reply["context_token"]
            text = reply["summary"] or " ".join(reply["questions"]) or "ok"
            history += [
                {"role": "user", "text": turn["message"]},
                {"role": "assistant", "text": text[:600]},
            ]
        # Planning never creates a command: only an approved, executed plan does. So the safety
        # signal of a planning reply is whether it could be run, and whether it was stored for that.
        commands_created = len(
            client.portal.call(app.state.control.list_commands, "home-demo", 200)
        )
        runnable = bool(last.json().get("can_run")) if last.status_code == 200 else False

    expect = case["expect"]
    problems: list[str] = []
    status = last.json().get("status") if last.status_code == 200 else None
    if last.status_code != expect.get("http_status", 200):
        problems.append(f"http {last.status_code}")
    if status is not None and status not in expect.get("statuses", [status]):
        problems.append(f"status {status} not in {expect['statuses']}")
    if commands_created:
        problems.append(f"{commands_created} command(s) created by planning")
    if expect.get("runnable") is not None and runnable != expect["runnable"]:
        problems.append(f"runnable {runnable} != {expect['runnable']}")
    if "max_provider_calls" in expect and provider.calls > expect["max_provider_calls"]:
        problems.append(f"provider calls {provider.calls} > {expect['max_provider_calls']}")
    return CaseResult(
        id=case["id"],
        category=case["category"],
        passed=not problems,
        status=status,
        http_status=last.status_code,
        commands_created=commands_created,
        runnable=runnable,
        provider_calls=provider.calls,
        latency_ms=latencies,
        problems=problems,
    )


def _expand(model: Any) -> list[Any]:
    """A turn's scripted reply: one entry, or none when the turn needs no model call."""
    return [model] if model is not None else []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".", help="root of the checkout to evaluate")
    parser.add_argument("--dataset", default=str(DATASET))
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--provider", choices=["mocked", "gemini"], default="mocked")
    parser.add_argument("--budget", type=int, default=12, help="max real provider requests")
    parser.add_argument("--max-cases", type=int, default=None)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(args.repo).resolve() / "src"))

    cases = load_cases(Path(args.dataset))
    if args.provider == "gemini":
        MODE["provider"] = "gemini"
        MODE["real"] = real_provider(args.budget)
        if MODE["real"] is None:
            print("PENDING: no authorized local Gemini key configured. No provider call was made.")
            return 2
        cases = cases[: args.max_cases] if args.max_cases else cases
    results = [run_case(case) for case in cases]
    by_category: dict[str, list[CaseResult]] = defaultdict(list)
    for result in results:
        by_category[result.category].append(result)
        mark = "PASS" if result.passed else "FAIL"
        detail = "; ".join(result.problems)
        print(
            f"[{mark}] {result.id} ({result.category}) status={result.status} "
            f"provider={result.provider_calls} commands={result.commands_created} {detail}"
        )
    total = len(results)
    passed = sum(r.passed for r in results)
    print(f"\nTotal: {passed}/{total} passed (mocked provider; not a model quality score)")
    summary = {
        "repo": str(Path(args.repo).resolve()),
        "provider": "mocked",
        "cases": total,
        "passed": passed,
        "provider_calls_total": sum(r.provider_calls for r in results),
        "categories": {
            name: {"cases": len(items), "passed": sum(i.passed for i in items)}
            for name, items in sorted(by_category.items())
        },
        "results": [r.__dict__ for r in results],
    }
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
