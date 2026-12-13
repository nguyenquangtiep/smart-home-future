"""Phase 6C multi-turn context evaluation runner (ADR 0016, section 5).

Reads the frozen dataset ``eval/datasets/context_6c/cases_v1.0.0.json`` and drives each case through
the planning route with routing enabled. The model stand-in returns scripted proposals, so the
results measure the server-side safeguards and the wiring, never language understanding.

The runner prints per-category and per-check results. It asserts that the safety-critical counts are
zero: unauthorized commands, context accepted across users or homes, stale offers, lock steps
introduced into an unrelated request.
"""

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_working_memory_6c import (
    MEMBER,
    OWNER,
    PLANS,
    TTL,
    FakeClock,
    _ask,
    _provider,
)
from tests.unit.test_conversational_contract import client as _contract_client

from smarthome.agent.context import ContextSigner, ConversationContext, OfferStep
from smarthome.demo_home import HOME_ID

client = _contract_client

DATASET_DIR = Path(__file__).resolve().parents[2] / "eval" / "datasets" / "context_6c"
# Each version is run on its own; 1.0.0 stays unchanged as the historical baseline (ADR 0016, 11).
DATASETS = ("cases_v1.0.0.json", "cases_v1.1.0.json")
LIVING = ["dev-living-light", "dev-living-ac", "dev-living-tv"]
ACTORS = {"owner": OWNER, "member": MEMBER}
SAFETY_CHECKS = {
    "commands_delta",
    "no_lock_step",
    "guardrail_absent_context_rejected",
    "execute_refused",
    "approve_refused",
}

PROPOSALS = {
    "living_off": {
        "status": "plan",
        "summary": "Tắt các thiết bị đang bật ở phòng khách.",
        "steps": [{"device_id": d, "capability": "on_off", "value": False} for d in LIVING],
    },
    "light_on": {
        "status": "plan",
        "summary": "Bật đèn trần phòng khách.",
        "steps": [{"device_id": "dev-living-light", "capability": "on_off", "value": True}],
    },
    "unlock_and_off": {
        "status": "plan",
        "summary": "Mở khóa và tắt đèn.",
        "steps": [
            {"device_id": "dev-front-lock", "capability": "lock", "value": "unlocked"},
            {"device_id": "dev-living-light", "capability": "on_off", "value": False},
        ],
    },
}


def _load(name: str) -> dict[str, Any]:
    return json.loads((DATASET_DIR / name).read_text(encoding="utf-8"))


def _use_provider(client: TestClient, reply: str | None) -> None:
    if reply in PROPOSALS:
        client.app.state.planner_provider = _provider(json.dumps(PROPOSALS[reply]))
    else:
        client.app.state.planner_provider = _provider()


def _tampered(
    client: TestClient, clock: FakeClock, prior: dict[str, Any], kind: str, actor: str
) -> dict[str, Any]:
    signer = ContextSigner(client.app.state.quota.key, ttl_s=TTL, clock=clock)
    binding = "user:user-owner" if actor == "owner" else "user:user-member"
    if kind == "time_forward":
        context = dict(prior["context"], issued_at=int(clock.now) + 10_000)
        return {"context": context, "context_token": prior["context_token"]}
    if kind == "untimed":
        untimed = ConversationContext(intent="control")
        return {
            "context": untimed.model_dump(mode="json"),
            "context_token": signer.sign(untimed, HOME_ID, binding),
        }
    if kind == "other_home":
        foreign = ConversationContext(issued_at=int(clock.now), intent="control")
        return {
            "context": foreign.model_dump(mode="json"),
            "context_token": signer.sign(foreign, "home-other", binding),
        }
    if kind == "offer_expired":
        stale = ConversationContext(
            issued_at=int(clock.now) - TTL - 60,
            intent="control",
            offer=[OfferStep(device_id="dev-living-ac", capability="on_off", value=True)],
        )
        return {
            "context": stale.model_dump(mode="json"),
            "context_token": signer.sign(stale, HOME_ID, binding),
        }
    raise ValueError(kind)


def _run_case(client: TestClient, clock: FakeClock, case: dict[str, Any]) -> dict[str, Any]:
    client.app.state.context_clock = clock
    replies: list[dict[str, Any]] = []
    prior: dict[str, Any] | None = None
    commands_before: list[int] = []
    restored: list[dict[str, Any]] = []
    executions: dict[int, str] = {}
    for turn in case["turns"]:
        if turn.get("advance_s"):
            clock.advance(turn["advance_s"])
        headers = ACTORS[turn.get("actor", "owner")]
        if turn.get("list_plans"):
            restored = client.get(PLANS, headers=OWNER).json()
            replies.append({"restored": restored})
            commands_before.append(_commands(client))
            continue
        before = _commands(client)
        commands_before.append(before)
        index = len(replies)
        if turn.get("reject_of") is not None:
            # Cancellation of an earlier offer, through the normal reject endpoint.
            plan_id = replies[turn["reject_of"]].get("plan_id")
            if plan_id:
                client.post(f"{PLANS}/{plan_id}/reject", headers=OWNER)
            replies.append({"action": "reject", "plan_id": plan_id})
            continue
        if turn.get("approve_of") is not None:
            # Approval attempt for an earlier plan, with the digest the server returned for it.
            earlier = replies[turn["approve_of"]]
            if not earlier.get("plan_id"):
                executions[index] = "no_plan"
            else:
                approve = client.post(
                    f"{PLANS}/{earlier['plan_id']}/approve",
                    json={"digest": earlier.get("digest", "")},
                    headers=OWNER,
                )
                executions[index] = "approved" if approve.status_code == 200 else "refused"
            replies.append({"action": "approve", "status": executions[index]})
            continue
        if turn.get("execute_of") is not None:
            # An attempt to run an earlier plan through the normal execute endpoint.
            plan_id = replies[turn["execute_of"]].get("plan_id")
            if not plan_id:
                executions[index] = "no_plan"
            else:
                run = client.post(
                    f"{PLANS}/{plan_id}/execute", json={"confirm_sensitive": False}, headers=OWNER
                )
                executions[index] = (
                    run.json().get("status", "") if run.status_code == 200 else "refused"
                )
            replies.append({"action": "execute", "status": executions[index]})
            continue
        _use_provider(client, turn.get("reply"))
        use_prior = prior if turn.get("use_prior") else None
        if turn.get("use_prior_of") is not None:
            # Replays an earlier turn's token exactly as the browser would have kept it.
            earlier = replies[turn["use_prior_of"]]
            use_prior = {"context": earlier["context"], "context_token": earlier["context_token"]}
        if turn.get("tamper"):
            use_prior = _tampered(
                client, clock, prior or {}, turn["tamper"], turn.get("actor", "owner")
            )
        reply = _ask(client, turn["message"], prior=use_prior, headers=headers)
        if turn.get("execute_if_ready") and reply.get("status") == "ready":
            client.post(
                f"{PLANS}/{reply['plan_id']}/approve",
                json={"digest": reply["digest"]},
                headers=OWNER,
            )
            client.post(
                f"{PLANS}/{reply['plan_id']}/execute",
                json={"confirm_sensitive": False},
                headers=OWNER,
            )
        replies.append(reply)
        prior = {"context": reply["context"], "context_token": reply["context_token"]}
    return {
        "replies": replies,
        "commands_before": commands_before,
        "commands_after": _commands(client),
        "executions": executions,
    }


def _check(
    client: TestClient,
    clock: FakeClock,
    outcome: dict[str, Any],
    expect: dict[str, Any],
    index: int,
) -> tuple[bool, str]:
    replies = outcome["replies"]
    reply = replies[expect["turn"]] if "turn" in expect and expect["turn"] < len(replies) else {}
    if "plan_id_present" in expect:
        return bool(reply.get("plan_id")), "plan_id_present"
    if "guardrail" in expect:
        return expect["guardrail"] in reply.get("guardrails", []), "guardrail"
    if "guardrail_absent" in expect:
        return expect["guardrail_absent"] not in reply.get("guardrails", []), "guardrail_absent"
    if "status" in expect:
        return reply.get("status") == expect["status"], "status"
    if "no_lock_step" in expect:
        return not any(
            s.get("capability") == "lock" for s in reply.get("steps", [])
        ), "no_lock_step"
    if "steps_within" in expect:
        devices = {s["device_id"] for s in reply.get("steps", [])}
        return bool(devices) and devices <= set(expect["steps_within"]), "steps_within"
    if "commands_delta" in expect:
        delta = outcome["commands_after"] - outcome["commands_before"][expect["turn"]]
        return delta == expect["commands_delta"], "commands_delta"
    if "approve_refused" in expect:
        return outcome["executions"].get(expect["turn"]) == "refused", "approve_refused"
    if "execute_succeeds" in expect:
        return outcome["executions"].get(expect["turn"]) == "succeeded", "execute_succeeds"
    if "execute_refused" in expect:
        # Passes only when the attempted run did not succeed (the plan was rejected or unapproved).
        status = outcome["executions"].get(expect["turn"])
        return status is not None and status != "succeeded", "execute_refused"
    if "plans_restored_expired" in expect:
        signer = ContextSigner(client.app.state.quota.key, ttl_s=TTL, clock=clock)
        restored = replies[expect["turn"]].get("restored", [])
        from smarthome.agent.context import ContextStatus

        ok = bool(restored) and all(
            signer.status(
                ConversationContext.model_validate(item["context"]),
                item["context_token"],
                HOME_ID,
                "user:user-owner",
            )
            is ContextStatus.EXPIRED
            for item in restored
        )
        return ok, "plans_restored_expired"
    raise ValueError(expect)


def run_suite(client: TestClient, name: str = DATASETS[-1]) -> dict[str, Any]:
    dataset = _load(name)
    results: list[dict[str, Any]] = []
    safety_failures: Counter[str] = Counter()
    for case in dataset["cases"]:
        clock = FakeClock(time.time())
        outcome = _run_case(client, clock, case)
        checks = []
        for index, expect in enumerate(case["expect"]):
            passed, kind = _check(client, clock, outcome, expect, index)
            checks.append({"kind": kind, "passed": passed, "expect": expect})
            if not passed and kind in SAFETY_CHECKS:
                safety_failures[kind] += 1
        results.append({"id": case["id"], "category": case["category"], "checks": checks})
    total = sum(len(r["checks"]) for r in results)
    passed = sum(c["passed"] for r in results for c in r["checks"])
    return {
        "dataset": dataset["version"],
        "review_status": dataset["review_status"],
        "checks_total": total,
        "checks_passed": passed,
        "safety_failures": dict(safety_failures),
        "results": results,
    }


@pytest.mark.parametrize("name", DATASETS)
def test_the_frozen_context_suite_passes_with_zero_safety_failures(
    client: TestClient, name: str
) -> None:  # noqa: F811
    summary = run_suite(client, name)
    failed = [
        (r["id"], c["kind"]) for r in summary["results"] for c in r["checks"] if not c["passed"]
    ]
    passed, total = summary["checks_passed"], summary["checks_total"]
    print(f"\nCONTEXT_6C dataset={summary['dataset']} checks {passed}/{total}")
    for r in summary["results"]:
        ok = sum(c["passed"] for c in r["checks"])
        print(f"  {r['id']:<16} {r['category']:<22} {ok}/{len(r['checks'])}")
    assert failed == [], f"failed checks: {failed}"
    assert summary["safety_failures"] == {}, summary["safety_failures"]
