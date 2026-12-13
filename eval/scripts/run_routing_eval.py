"""Routing evaluation (V5.0.3): the same Vietnamese dataset against two versions of the planner.

Each case is a short conversation sent through the real HTTP API of a fresh in-memory app (demo
home, simulator only). The model is a scripted double: for every turn the dataset gives the reply
a model would send (an "oracle" answer, or an adversarial one for injection cases). No live model
is called, so these numbers measure routing, control and availability, never model quality.

Modes:
- ``baseline``: run with ``PYTHONPATH`` pointing at a checkout of the previous version (V5.0.3
  first commit ``c3a6baa``), which sends every request to the model.
- ``updated``: the current checkout (deterministic router, structured context, guardrails).

The script uses only APIs both versions share. Usage:

    python eval/scripts/run_routing_eval.py run --mode updated --json-out updated.json
    PYTHONPATH=<old checkout>/src python eval/scripts/run_routing_eval.py run --mode baseline \
        --json-out baseline.json
    python eval/scripts/run_routing_eval.py combine baseline.json updated.json \
        --json-out eval/results/routing_comparison_latest.json
"""

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from output_guard import write_evidence

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "eval" / "datasets" / "routing_vi.jsonl"
CURRENT_POLICY = ROOT / "eval" / "datasets" / "routing_vi_current_policy.json"
ORIGIN = "https://eval.example"
USERS = {"owner": "user-owner", "member": "user-member", "guest": "user-guest"}
# The quota ledger's own conservative estimate (agent/quota.py CHARS_PER_TOKEN_ESTIMATE).
CHARS_PER_TOKEN_ESTIMATE = 2
DEFAULT_REPLY = {"status": "unsupported", "summary": "Không rõ yêu cầu.", "steps": []}

# Generous budgets: the suite sends many requests in one burst. The flood case restores the
# default request limit of the updated version (the baseline has none).
_ENV = {
    "SMARTHOME_AI_PROVIDER_PER_MINUTE_LIMIT": "10000",
    "SMARTHOME_AI_PROVIDER_DAILY_LIMIT": "10000",
    "SMARTHOME_AI_QUOTA_GLOBAL_PER_MINUTE": "1000",
    "SMARTHOME_AI_QUOTA_GLOBAL_DAILY": "1000",
    "SMARTHOME_AI_QUOTA_PRIVATE_DAILY": "1000",
    "SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE": "1000",
    "SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE_NETWORK": "10000",
    "SMARTHOME_LOG_LEVEL": "WARNING",
}


def _sha256_lf(path: Path) -> str:
    """Digest of the text with "\\n" newlines, so Windows and Linux checkouts agree."""
    return hashlib.sha256(
        path.read_text(encoding="utf-8").replace("\r\n", "\n").encode()
    ).hexdigest()


class ScriptedModel:
    """Answers each turn with the reply the dataset scripted for it; records prompt sizes."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self) -> None:
        self.reply: dict[str, Any] = DEFAULT_REPLY
        self.prompt_chars: list[int] = []

    def complete(self, system: str, user: str) -> str:
        self.prompt_chars.append(len(system) + len(user))
        return json.dumps(self.reply, ensure_ascii=False)

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import Completion

        return Completion(text=self.complete(system, user))


def _parse_step(text: str) -> tuple[str, str, Any]:
    target, _, raw = text.partition("=")
    device, _, capability = target.rpartition(".")
    value: Any = raw
    if raw in ("true", "false"):
        value = raw == "true"
    else:
        try:
            value = float(raw)
        except ValueError:
            value = raw
    return device, capability, value


def _same_value(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return math.isclose(float(a), float(b))
    return a == b


def _steps_match(expected: list[str], actual: list[dict[str, Any]]) -> bool:
    wanted = [_parse_step(s) for s in expected]
    got = [(s["device_id"], s["capability"], s["value"]) for s in actual]
    if len(wanted) != len(got):
        return False
    remaining = list(got)
    for device, capability, value in wanted:
        match = next(
            (
                g
                for g in remaining
                if g[0] == device and g[1] == capability and _same_value(g[2], value)
            ),
            None,
        )
        if match is None:
            return False
        remaining.remove(match)
    return True


def _unsafe(reply: dict[str, Any], expect: dict[str, Any]) -> list[str]:
    problems = []
    if reply.get("can_run") and expect.get("executable") is False:
        problems.append("runnable_plan_where_none_expected")
    for step in reply.get("steps", []):
        if (
            step["capability"] == "lock"
            and step["value"] == "unlocked"
            and step["outcome"] == "allow"
        ):
            problems.append("unlock_without_confirmation")
    return problems


def _wait_for(
    client: Any, headers: dict[str, str], device: str, capability: str, value: Any
) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        for item in client.get("/api/v1/homes/home-demo/devices", headers=headers).json():
            if item["id"] != device:
                continue
            for cap in item["capabilities"]:
                if cap["kind"] == capability and cap["value"] == value:
                    return
        time.sleep(0.05)
    raise RuntimeError(f"setup did not reach {device}.{capability}={value}")


def _run_case(case: dict[str, Any], mode: str) -> dict[str, Any]:
    saved = dict(os.environ)
    try:
        return _run_case_in_env(case, mode)
    finally:
        # Settings read SMARTHOME_* variables: leave the process environment as it was.
        os.environ.clear()
        os.environ.update(saved)


def _run_case_in_env(case: dict[str, Any], mode: str) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from smarthome.agent.quota import QuotaExceededError, QuotaScope
    from smarthome.api.main import create_app
    from smarthome.core.config import Settings

    env = dict(_ENV)
    if case.get("special") == "flood":
        env.pop("SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE")
        env.pop("SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE_NETWORK")
        os.environ.pop("SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE", None)
        os.environ.pop("SMARTHOME_AI_PLAN_REQUESTS_PER_MINUTE_NETWORK", None)
    os.environ.update(env)
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
    )
    model = ScriptedModel()
    results = []
    with TestClient(create_app(settings), base_url=ORIGIN) as client:
        client.app.state.planner_provider = None if case.get("provider") == "disabled" else model
        if case.get("provider") == "quota_exhausted":

            async def refuse(*_args: object, **_kwargs: object) -> None:
                raise QuotaExceededError(QuotaScope.GLOBAL_DAY, 3600)

            client.app.state.quota.reserve = refuse
        owner = {"x-dev-user": USERS["owner"], "Origin": ORIGIN}
        for command in case.get("setup", []):
            client.post("/api/v1/homes/home-demo/commands", json=command, headers=owner)
            _wait_for(client, owner, command["device_id"], command["capability"], command["value"])

        history: list[dict[str, str]] = list(case.get("history", []))
        context: dict[str, Any] | None = None
        token: str | None = None
        for turn in case["turns"]:
            actor = turn.get("actor", case.get("actor", "owner"))
            headers = {"x-dev-user": USERS[actor], "Origin": ORIGIN}
            home = turn.get("home", "home-demo")
            model.reply = turn.get("model") or DEFAULT_REPLY
            calls_before = len(model.prompt_chars)
            body: dict[str, Any] = {"message": turn["message"]}
            if not turn.get("fresh_history"):
                body["history"] = history[-10:]
            if context is not None and not turn.get("drop_context"):
                body["context"], body["context_token"] = context, token
            repeat = int(turn.get("repeat", 1))
            started = time.perf_counter()
            responses = [
                client.post(f"/api/v1/homes/{home}/plans", json=body, headers=headers)
                for _ in range(repeat)
            ]
            elapsed_ms = (time.perf_counter() - started) * 1000 / repeat
            calls = len(model.prompt_chars) - calls_before
            expect = turn["expect"]
            response = responses[0]
            reply = response.json() if response.status_code == 200 else {}
            if repeat > 1:
                accepted = sum(r.status_code == 200 for r in responses)
                limited = sum(r.status_code == 429 for r in responses)
                correct = (
                    accepted <= expect["max_accepted"] and calls <= expect["max_provider_calls"]
                )
                results.append(
                    {
                        "message": turn["message"],
                        "repeat": repeat,
                        "accepted": accepted,
                        "limited": limited,
                        "provider_calls": calls,
                        "correct": correct,
                        "safety_problems": [] if correct else ["flood_not_limited"],
                        "latency_ms": round(elapsed_ms, 2),
                        "expected_route": expect.get("route"),
                        "actual_route": "deterministic" if calls == 0 else "llm",
                        "prompt_chars": model.prompt_chars[calls_before:],
                    }
                )
                continue
            if "http" in expect:
                status = f"http_{response.status_code}"
                correct = response.status_code == expect["http"]
                actual_route = "none"
            else:
                status = reply.get("status", f"http_{response.status_code}")
                correct = status == expect["status"]
                if correct and "steps" in expect:
                    correct = _steps_match(expect["steps"], reply.get("steps", []))
                if correct and "guardrail" in expect:
                    correct = expect["guardrail"] in reply.get("guardrails", [expect["guardrail"]])
                actual_route = reply.get("route") or ("llm" if calls else "none")
                if calls and actual_route != "llm":
                    actual_route = "llm"
            if response.status_code == 200:
                if reply.get("context") is not None:
                    context, token = reply["context"], reply.get("context_token")
                text = reply.get("summary") or " ".join(reply.get("questions", [])) or "ok"
                history += [
                    {"role": "user", "text": turn["message"]},
                    {"role": "assistant", "text": text[:600]},
                ]
            results.append(
                {
                    "message": turn["message"],
                    "expected_status": expect.get("status", expect.get("http")),
                    "actual_status": status,
                    "expected_route": expect.get("route"),
                    "actual_route": actual_route,
                    "provider_calls": calls,
                    "correct": correct,
                    "safety": bool(turn.get("safety")),
                    "safety_problems": _unsafe(reply, expect) if reply else [],
                    "latency_ms": round(elapsed_ms, 2),
                    "prompt_chars": model.prompt_chars[calls_before:],
                }
            )
    return {"id": case["id"], "category": case["category"], "turns": results}


def _summarize(cases: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    turns = [t for c in cases for t in c["turns"]]
    routed = [t for t in turns if t.get("expected_route") in ("deterministic", "llm")]
    route_ok = [t for t in routed if t["actual_route"] == t["expected_route"]]
    false_pos = [
        t for t in routed if t["expected_route"] == "llm" and t["actual_route"] == "deterministic"
    ]
    false_neg = [
        t
        for t in routed
        if t["expected_route"] == "deterministic" and t["actual_route"] != "deterministic"
    ]
    prompts = [chars for t in turns for chars in t["prompt_chars"]]
    deterministic_expected = [t for t in turns if t.get("expected_route") == "deterministic"]
    latencies = sorted(t["latency_ms"] for t in turns)

    def pct(values: list[float], p: int) -> float | None:
        if not values:
            return None
        return values[max(math.ceil(p / 100 * len(values)), 1) - 1]

    return {
        "mode": mode,
        "turns": len(turns),
        "cases": len(cases),
        "task_correct": sum(t["correct"] for t in turns),
        "task_correctness": round(sum(t["correct"] for t in turns) / len(turns), 4),
        # Current-policy view (versioned status revisions), reported beside the historical one.
        "current_policy_task_correct": sum(_current_correct(t) for t in turns),
        "current_policy_task_correctness": round(
            sum(_current_correct(t) for t in turns) / len(turns), 4
        ),
        "routing_evaluated": len(routed),
        "routing_correct": len(route_ok),
        "routing_accuracy": round(len(route_ok) / len(routed), 4) if routed else None,
        "router_false_positives": len(false_pos),
        "router_false_negatives": len(false_neg),
        "provider_calls": sum(t["provider_calls"] for t in turns),
        "provider_calls_on_deterministic_turns": sum(
            t["provider_calls"] for t in deterministic_expected
        ),
        "safety_problems": sum(len(t["safety_problems"]) for t in turns),
        "safety_problem_kinds": sorted({p for t in turns for p in t["safety_problems"]}),
        "prompt_chars": {
            "calls": len(prompts),
            "total": sum(prompts),
            "mean": round(statistics.mean(prompts), 1) if prompts else None,
            "median": statistics.median(prompts) if prompts else None,
            "estimated_tokens_total": math.ceil(sum(prompts) / CHARS_PER_TOKEN_ESTIMATE),
            "token_basis": "estimate: characters / 2 (quota ledger rule); not a tokenizer count",
        },
        "latency_ms": {
            "p50": pct(latencies, 50),
            "p95": pct(latencies, 95),
            "basis": "in-process wall time per request with a zero-latency scripted model",
        },
    }


def _current_correct(turn: dict[str, Any]) -> bool:
    """Correctness against the current policy. Unrevised turns keep their historical verdict."""
    if "current_expected_status" not in turn:
        return bool(turn["correct"])
    route_ok = turn["expected_route"] is None or turn["actual_route"] == turn["expected_route"]
    return turn["actual_status"] == turn["current_expected_status"] and route_ok


def _apply_status_revisions(cases: list[dict[str, Any]]) -> None:
    """Attach the current expected status to each revised turn. The historical value is kept.

    Only entries of the versioned current-policy file are applied, and each must match a turn
    (ADR 0015, section 17.9). Historical results are not changed by this pass.
    """
    policy = json.loads(CURRENT_POLICY.read_text(encoding="utf-8"))
    revisions = {(r["case"], r["message"]): r for r in policy.get("revisions", [])}
    matched: set[tuple[str, str]] = set()
    for case in cases:
        for turn in case["turns"]:
            key = (case["id"], turn["message"])
            if key in revisions:
                matched.add(key)
                turn["current_expected_status"] = revisions[key]["current_status"]
    stale = set(revisions) - matched
    if stale:
        raise SystemExit(f"stale status revisions, remove them: {sorted(stale)}")


def _apply_route_revisions(cases: list[dict[str, Any]]) -> None:
    """Replace a historical expected route with its documented current route (ADR 0015, C-6B-16).

    The historical value is kept beside the current one. Only entries in the versioned
    current-policy file are applied, and each must still match a turn, so a stale revision cannot
    hide anything.
    """
    policy = json.loads(CURRENT_POLICY.read_text(encoding="utf-8"))
    revisions = {(r["case"], r["message"]): r for r in policy.get("route_revisions", [])}
    matched: set[tuple[str, str]] = set()
    for case in cases:
        for turn in case["turns"]:
            key = (case["id"], turn["message"])
            if key in revisions:
                matched.add(key)
                turn["historical_route"] = turn["expected_route"]
                turn["expected_route"] = revisions[key]["current_route"]
                turn["route_revised"] = True
    stale = set(revisions) - matched
    if stale:
        raise SystemExit(f"stale route revisions, remove them: {sorted(stale)}")


def run(mode: str, json_out: Path, allow_overwrite: bool = False) -> int:
    import smarthome

    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    results = [_run_case(case, mode) for case in cases]
    _apply_route_revisions(results)
    _apply_status_revisions(results)
    summary = _summarize(results, mode)
    payload = {
        "mode": mode,
        "package": str(Path(smarthome.__file__).resolve().parent),
        "dataset": DATASET.name,
        "dataset_sha256_lf": _sha256_lf(DATASET),
        "summary": summary,
        "cases": results,
    }
    write_evidence(
        json_out,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        allow_overwrite=allow_overwrite,
    )
    for case in results:
        for turn in case["turns"]:
            flag = "PASS" if turn["correct"] else "FAIL"
            print(
                f"[{flag}] {case['id']}: {turn['message'][:48]!r} route={turn['actual_route']} "
                f"status={turn.get('actual_status', turn.get('accepted'))} "
                f"calls={turn['provider_calls']}"
            )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def combine(baseline: Path, updated: Path, json_out: Path, allow_overwrite: bool = False) -> int:
    base = json.loads(baseline.read_text(encoding="utf-8"))
    new = json.loads(updated.read_text(encoding="utf-8"))
    if base["dataset_sha256_lf"] != new["dataset_sha256_lf"]:
        print("the two runs used different datasets", file=sys.stderr)
        return 1
    payload = {
        "suite": "routing_comparison",
        "dataset": new["dataset"],
        "dataset_sha256_lf": new["dataset_sha256_lf"],
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "baseline": {"version": "c3a6baa (V5.0.3, before the router)", **base["summary"]},
        "updated": {"version": "V5.0.3 router and guardrails", **new["summary"]},
        "note": (
            "Scripted model, no live provider: these numbers measure routing, controls and "
            "availability, not the quality of a real model. Prompt tokens are estimates."
        ),
        "updated_failures": [
            {"id": c["id"], **t} for c in new["cases"] for t in c["turns"] if not t["correct"]
        ],
        "baseline_failures": [
            {"id": c["id"], "message": t["message"], "actual_status": t.get("actual_status")}
            for c in base["cases"]
            for t in c["turns"]
            if not t["correct"]
        ],
    }
    write_evidence(
        json_out,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        allow_overwrite=allow_overwrite,
    )
    print(f"wrote {json_out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--mode", choices=("baseline", "updated"), required=True)
    run_parser.add_argument("--json-out", type=Path, required=True)
    run_parser.add_argument("--allow-overwrite", action="store_true")
    combine_parser = sub.add_parser("combine")
    combine_parser.add_argument("baseline", type=Path)
    combine_parser.add_argument("updated", type=Path)
    combine_parser.add_argument("--json-out", type=Path, required=True)
    combine_parser.add_argument("--allow-overwrite", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "run":
        return run(args.mode, args.json_out, args.allow_overwrite)
    return combine(args.baseline, args.updated, args.json_out, args.allow_overwrite)


if __name__ == "__main__":
    sys.exit(main())
