"""Controlled compatibility probes for the Gemini structured output (V6 diagnostics).

Three probes isolate the schema from the rest of the request. Each probe is selected explicitly:

  A  JSON mode only, no responseSchema (the configuration before structured output).
  B  The minimal probe schema: enum-string status and one string field, no arrays or unions.
  C  The complete proposal schema that the application sends.

Every probe makes at most one provider call. The global budget is three calls, and a failed call
counts. Nothing is retried and nothing falls back. Only the synthetic request below is sent. No
device action is executed: the reply is only checked against the Proposal contract.

Usage (the owner runs these with an authorized local key; the key is never printed):
  SMARTHOME_LLM_PROVIDER=gemini SMARTHOME_LLM_API_KEY=<key> \
    python eval/scripts/gemini_schema_probe.py --repo . --probe A \
    --json-out eval/results/probe_A.json
  ... --probe B ...   and   ... --probe C ...
  Several probes may be given in one run (for example --probe A --probe C); the budget is 3.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROBES = {
    "A": "JSON mode only, no responseSchema",
    "B": "minimal probe schema (status enum and summary)",
    "C": "complete proposal schema",
}
BUDGET = 3
MODEL_DEFAULT = "gemini-3.5-flash-lite"
# Synthetic household facts. They are not real data and contain no names or identifiers.
SYNTHETIC_USER = (
    "<household_data>Phòng khách: cảm biến nhiệt độ 30.5 °C, độ ẩm 70%. "
    "Điều hòa phòng khách đang tắt.</household_data>"
    "<request>Tôi thấy nóng quá.</request>"
)


def _probe_settings(probe: str) -> dict[str, Any]:
    from smarthome.agent.response_schema import minimal_probe_schema

    if probe == "A":
        return {"structured_output": False}
    if probe == "B":
        return {"structured_output": True, "response_schema": minimal_probe_schema()}
    return {"structured_output": True}


def run_probe(probe: str, key: str, model: str, system: str) -> dict[str, Any]:
    from smarthome.agent.llm import GeminiProvider, LlmError
    from smarthome.agent.plan import Proposal

    provider = GeminiProvider(key, model, 8.0, **_probe_settings(probe))
    started = time.perf_counter()
    record: dict[str, Any] = {"probe": probe, "description": PROBES[probe], "model": model}
    try:
        completion = provider.complete_detailed(system, SYNTHETIC_USER)
    except LlmError as failure:
        record.update(
            outcome="error",
            reason=failure.reason,
            error_detail=failure.detail,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        return record
    record.update(
        outcome="ok",
        latency_ms=int((time.perf_counter() - started) * 1000),
        input_tokens=completion.input_tokens,
        output_tokens=completion.output_tokens,
        model_version=completion.model_version,
        reply=completion.text[:600],
    )
    try:
        Proposal.model_validate_json(completion.text)
        record["contract"] = "valid"
    except ValueError as failure:
        # Only the error class is kept: the message can echo fragments of the reply.
        record["contract"] = f"invalid: {type(failure).__name__}"
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument("--probe", action="append", choices=sorted(PROBES), required=True)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()
    probes = list(dict.fromkeys(args.probe))
    if len(probes) != len(args.probe):
        print("each probe may be selected once", file=sys.stderr)
        return 2
    if len(probes) > BUDGET:
        print(f"at most {BUDGET} provider calls per run", file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(args.repo).resolve() / "src"))

    key = os.environ.get("SMARTHOME_LLM_API_KEY", "")
    if os.environ.get("SMARTHOME_LLM_PROVIDER") != "gemini" or not key:
        print("PENDING: no authorized local Gemini key configured. No provider call was made.")
        return 2
    model = os.environ.get("SMARTHOME_LLM_MODEL", MODEL_DEFAULT)

    from smarthome.agent.planner import SYSTEM_PROMPT

    results = [run_probe(probe, key, model, SYSTEM_PROMPT) for probe in probes]
    for record in results:
        status = record["outcome"] if record["outcome"] == "ok" else f"error:{record['reason']}"
        print(f"probe {record['probe']} {status} latency={record['latency_ms']} ms")
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model,
        "budget": BUDGET,
        "calls_made": len(results),
        "probes": results,
    }
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if all(r["outcome"] == "ok" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
