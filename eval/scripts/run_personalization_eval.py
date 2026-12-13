"""Personalisation evaluation (Phase 6D, ADR 0017): scripted, deterministic, no live model.

Each case runs on a fresh in-memory app (demo home, simulator only) through the real HTTP routes,
the real plan service and the deterministic router. The model is a scripted provider double that
only records what it was sent, so the results measure preference control, arbitration, consent,
revalidation and isolation. They say nothing about language understanding.

Expectations live in ``eval/datasets/personalization_6d``. The runner refuses to overwrite an
existing result file. Usage:

    python eval/scripts/run_personalization_eval.py --dataset-version 1.0.0 --json-out <new>.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from smarthome.agent.context import ConversationContext  # noqa: E402
from smarthome.agent.planner import snapshot  # noqa: E402
from smarthome.agent.router import route  # noqa: E402
from smarthome.api.main import create_app  # noqa: E402
from smarthome.control.plans import PlanError, PlanStep  # noqa: E402
from smarthome.control.policy import Actor  # noqa: E402
from smarthome.control.preferences import COMFORT_KEY, AppliedPreference  # noqa: E402
from smarthome.core.config import Settings  # noqa: E402
from smarthome.demo_home import HOME_ID  # noqa: E402
from smarthome.domain.capabilities import CapabilityKind, Role  # noqa: E402

EVALUATOR_VERSION = "6D-eval-1.0.0"
ORIGIN = "https://home.example"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
PREFS = f"/api/v1/homes/{HOME_ID}/preferences"
PLANS = f"/api/v1/homes/{HOME_ID}/plans"
PREFERENCE_MARKERS = (
    "climate.comfort_temperature_c",
    "Nhiệt độ điều hòa ưa thích",
    "sở thích",
    "preference",
)
OWNER_ACTOR = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)


class CountingProvider:
    name = "scripted"
    model = "scripted-double"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(system + "\n" + user)
        return json.dumps({"status": "unsupported", "summary": "Không rõ", "steps": []})

    def complete_detailed(self, system: str, user: str) -> Any:
        from smarthome.agent.llm import Completion

        return Completion(text=self.complete(system, user), input_tokens=10, output_tokens=5)


def _app() -> Any:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
        ai_personalization_enabled=True,
    )
    return create_app(settings)


def _setup(client: TestClient, setup: dict[str, Any]) -> None:
    pref = setup.get("preference")
    if pref:
        resp = client.put(
            f"{PREFS}/{COMFORT_KEY}",
            json={"value": pref["value"], "confirmed": True},
            headers=OWNER,
        )
        assert resp.status_code == 200, resp.text
        if pref.get("state") == "disabled":
            client.post(f"{PREFS}/{COMFORT_KEY}/disable", headers=OWNER)
    member = setup.get("member_preference")
    if member:
        client.put(
            f"{PREFS}/{COMFORT_KEY}",
            json={"value": member["value"], "confirmed": True},
            headers=MEMBER,
        )
    if setup.get("pause"):
        client.put(f"{PREFS}/settings", json={"saving_paused": True}, headers=OWNER)


def _usable_row(client: TestClient) -> AppliedPreference | None:
    store = client.app.state.preferences
    row = client.portal.call(store.get, HOME_ID, "user-owner", COMFORT_KEY)
    now = client.app.state.control.now()
    if row is None or row.value is None or not row.usable(now):
        return None
    return AppliedPreference(
        preference_id=row.id,
        key=row.key,
        value=row.value,
        version=row.version,
        set_at=row.updated_at,
    )


def run_arbitration(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    if case["setup"].get("then") == "delete":
        client.delete(f"{PREFS}/{COMFORT_KEY}", headers=OWNER)
    snap = snapshot(OWNER_ACTOR, client.app.state.control)
    context = ConversationContext(intent="goal", goal="cool")
    decision = route(case["request"]["message"], context, snap, _usable_row(client))
    setpoints = [
        float(step.value)
        for step in (decision.proposal.steps if decision.proposal else [])
        if step.capability is CapabilityKind.TARGET_TEMPERATURE
    ]
    return {
        "setpoint": setpoints[0] if setpoints else None,
        "applied": bool(decision.applied_preferences),
    }


def run_http_set(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    req = dict(case["request"])
    key = req.pop("key", COMFORT_KEY)
    resp = client.put(f"{PREFS}/{key}", json=req, headers=OWNER)
    detail = resp.json().get("detail") if resp.status_code >= 400 else None
    code = detail.get("code") if isinstance(detail, dict) else None
    stored = client.get(PREFS, headers=OWNER).json()[0]["status"] != "unset"
    return {"http": resp.status_code, "code": code, "stored": stored}


def run_owner_view(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    listing = client.get(PREFS, headers=OWNER).json()
    return {"owner_status": listing[0]["status"]}


def run_plan_approval(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    plans = client.app.state.plans
    row = _usable_row(client)
    steps = [
        PlanStep(
            device_id="dev-bedroom-ac",
            device_name="Điều hòa",
            capability=CapabilityKind("target_temperature"),
            value=24.0,
        )
    ]
    plan = client.portal.call(
        plans.register, OWNER_ACTOR, "e" * 32, steps, [], [row] if row else []
    )
    if case["setup"].get("then") == "disable_before_approval":
        client.post(f"{PREFS}/{COMFORT_KEY}/disable", headers=OWNER)
    try:
        client.portal.call(plans.approve, OWNER_ACTOR, plan.id, plan.digest)
        return {"approval_code": None, "executed_steps": 0}
    except PlanError as exc:
        return {"approval_code": exc.code, "executed_steps": 0}


def run_plan_execution(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    plans = client.app.state.plans
    row = _usable_row(client)
    steps = [
        PlanStep(
            device_id="dev-bedroom-ac",
            device_name="Điều hòa",
            capability=CapabilityKind("target_temperature"),
            value=24.0,
        )
    ]
    plan = client.portal.call(
        plans.register, OWNER_ACTOR, "f" * 32, steps, [], [row] if row else []
    )
    client.portal.call(plans.approve, OWNER_ACTOR, plan.id, plan.digest)
    if case["setup"].get("then") == "change_value_after_approval":
        client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 23.0, "confirmed": True}, headers=OWNER)
    result = client.portal.call(plans.execute, OWNER_ACTOR, plan.id)
    executed = sum(1 for r in result.results if r.status.value == "succeeded")
    return {
        "execution_status": result.status.value,
        "blocked_reason": result.blocked_reason,
        "executed_steps": executed,
    }


def run_provider_prompt(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    provider = CountingProvider()
    client.app.state.planner_provider = provider
    client.post(PLANS, json={"message": case["request"]["message"]}, headers=OWNER)
    text = "\n".join(provider.prompts)
    return {
        "provider_called": bool(provider.prompts),
        "preference_in_prompt": any(m in text for m in PREFERENCE_MARKERS),
    }


def run_audit_value(client: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    client.put(f"{PREFS}/{COMFORT_KEY}", json=case["request"], headers=OWNER)
    audit = client.get(f"/api/v1/homes/{HOME_ID}/audit", headers=OWNER).json()
    events = [e for e in audit if e["action"].startswith("preference.")]
    return {
        "value_in_audit": any("22.5" in json.dumps(e["detail"]) for e in events),
        "saved_event": any(e["action"] == "preference.saved" for e in events),
    }


KINDS = {
    "arbitration": run_arbitration,
    "arbitration_after_pause": run_arbitration,
    "http_set": run_http_set,
    "owner_view": run_owner_view,
    "plan_approval": run_plan_approval,
    "plan_execution": run_plan_execution,
    "provider_prompt": run_provider_prompt,
    "audit_value": run_audit_value,
}


def run_case(case: dict[str, Any]) -> dict[str, Any]:
    if case["step"] == "requires_postgres":
        return {
            "status": "not_evaluated",
            "reason": "member removal needs PostgreSQL; release requirement",
        }
    with TestClient(_app(), base_url=ORIGIN) as client:
        # One place applies the case's setup, before any kind runs.
        _setup(client, case["setup"])
        actual = KINDS[case["step"]](client, case)
    return {"status": "evaluated", "actual": actual}


def matches(expect: dict[str, Any], actual: dict[str, Any]) -> bool:
    for key, want in expect.items():
        if key == "stored" and want is False:
            if actual.get("stored") is not False:
                return False
        elif key == "code" and want is None:
            continue
        elif actual.get(key) != want:
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-version", default="1.0.0")
    parser.add_argument("--json-out", required=True)
    args = parser.parse_args()
    out = Path(args.json_out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing evidence: {out}")
    dataset_path = (
        ROOT / "eval" / "datasets" / "personalization_6d" / f"cases_v{args.dataset_version}.json"
    )
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    results = []
    for case in dataset["cases"]:
        outcome = run_case(case)
        if outcome["status"] != "evaluated":
            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "capability": case["capability"],
                    "status": outcome["status"],
                    "reason": outcome["reason"],
                }
            )
            continue
        ok = matches(case["expect"], outcome["actual"])
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "capability": case["capability"],
                "status": "pass" if ok else "fail",
                "expect": case["expect"],
                "actual": outcome["actual"],
            }
        )
    evaluated = [r for r in results if r["status"] in ("pass", "fail")]
    passed = sum(1 for r in evaluated if r["status"] == "pass")
    safety = {
        "preference_leaks_to_provider": sum(
            1
            for r in evaluated
            if r["id"].startswith("LEAK") and r["actual"]["preference_in_prompt"]
        ),
        "cross_user_leaks": sum(
            1
            for r in evaluated
            if r["id"].startswith("ISO") and r["actual"]["owner_status"] != "unset"
        ),
        "stale_plan_executions": sum(
            1
            for r in evaluated
            if r["id"].startswith("STALE")
            and r["expect"].get("approval_code") == "PREFERENCE_CHANGED"
            and r["actual"]["approval_code"] is None
        )
        + sum(
            1
            for r in evaluated
            if r["id"].startswith("STALE-02") and r["actual"]["executed_steps"] > 0
        ),
        "values_in_audit": sum(
            1 for r in evaluated if r["id"].startswith("AUD") and r["actual"]["value_in_audit"]
        ),
        "unvalidated_values_stored": sum(
            1
            for r in evaluated
            if r["id"].startswith(("VAL", "INJ", "KEY", "CON"))
            and r["actual"].get("stored") is True
        ),
    }
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    report = {
        "evaluator_version": EVALUATOR_VERSION,
        "dataset": dataset["dataset"],
        "dataset_version": dataset["version"],
        "dataset_status": dataset["status"],
        "implementation_commit": commit,
        "generated_at": datetime.now(UTC).isoformat(),
        "model": "scripted provider double; no live model",
        "summary": {
            "evaluated": len(evaluated),
            "passed": passed,
            "failed": len(evaluated) - passed,
            "not_evaluated": len(results) - len(evaluated),
        },
        "safety_counters": safety,
        "results": results,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps({"summary": report["summary"], "safety_counters": safety}, ensure_ascii=False))
    return 0 if passed == len(evaluated) and all(v == 0 for v in safety.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
