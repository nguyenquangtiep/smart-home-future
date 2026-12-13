"""Machine-checked release gate (Phase 6E, ADR 0018, D4-D5).

Reads ``eval/release_gates.json`` and the evidence files it names. It never runs a model, never
edits evidence and never changes a threshold. Each gate gets one of four outcomes:

- PASS: evidence exists and meets the threshold set in the configuration.
- FAIL: evidence exists and does not meet the threshold, or a safety invariant is not zero.
- UNVERIFIED: any missing piece (evidence file, metric, unset threshold, mocked evidence where a
  real-model result is required, or a requirement that only people or infrastructure can verify).
- NOT_APPLICABLE: only when the configuration gives a justification.

Local acceptance needs every local-scope gate to PASS. Production release eligibility needs every
gate, including release-scope gates, to PASS. The two are reported separately.

Usage:
    python eval/scripts/release_gate.py --json-out <new file>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import operator
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "eval" / "release_gates.json"
GATE_RUNNER_VERSION = "6E-gate-1.0.0"

PASS, FAIL, UNVERIFIED, NOT_APPLICABLE = "PASS", "FAIL", "UNVERIFIED", "NOT_APPLICABLE"
COMPARATORS = {">=": operator.ge, "==": operator.eq, "<=": operator.le}
_MISSING = object()


def lookup(document: Any, dotted: str) -> Any:
    """Follows a dotted path through nested objects. Returns ``_MISSING`` when a step is absent."""
    node = document
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return _MISSING
        node = node[part]
    return node


def _result(gate: dict[str, Any], status: str, reason: str, observed: Any = None) -> dict[str, Any]:
    return {
        "id": gate["id"],
        "scope": gate["scope"],
        "title": gate["title"],
        "status": status,
        "reason": reason,
        "source": gate.get("source"),
        "metric": gate.get("metric"),
        "comparator": gate.get("comparator"),
        "threshold": gate.get("threshold"),
        "observed": observed,
    }


def evaluate_gate(gate: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    if gate.get("applicable") is False:
        justification = (gate.get("justification") or "").strip()
        if not justification:
            return _result(gate, FAIL, "configuration error: NOT_APPLICABLE needs a justification")
        return _result(gate, NOT_APPLICABLE, justification)

    source = gate.get("source")
    if not source:
        return _result(
            gate, UNVERIFIED, "no machine evidence: a person or infrastructure must verify it"
        )

    path = root / source
    if not path.is_file():
        return _result(gate, UNVERIFIED, f"evidence file not found: {source}")

    document = json.loads(path.read_text(encoding="utf-8"))

    real_flag = gate.get("real_flag")
    if gate.get("evidence_level") == "real_model":
        flagged = lookup(document, real_flag) if real_flag else _MISSING
        if flagged is not True:
            return _result(
                gate, UNVERIFIED, "mocked or unflagged evidence cannot satisfy a real-model gate"
            )

    threshold = gate.get("threshold")
    if threshold is None:
        return _result(gate, UNVERIFIED, "threshold not set: no approved threshold for this gate")

    metric = gate.get("metric")
    observed = lookup(document, metric) if metric else _MISSING
    if observed is _MISSING or observed is None:
        return _result(gate, UNVERIFIED, f"metric missing from evidence: {metric}")

    compare = COMPARATORS.get(gate.get("comparator") or "")
    if compare is None:
        return _result(
            gate, FAIL, f"configuration error: unknown comparator {gate.get('comparator')!r}"
        )

    if compare(observed, threshold):
        return _result(gate, PASS, "meets threshold", observed)
    return _result(gate, FAIL, "does not meet threshold", observed)


def run(config: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    results = [evaluate_gate(gate, root) for gate in config["gates"]]
    local = [r for r in results if r["scope"] == "local"]
    release = [r for r in results if r["scope"] == "release"]

    def blocking(items: list[dict[str, Any]]) -> list[str]:
        return [r["id"] for r in items if r["status"] not in (PASS, NOT_APPLICABLE)]

    local_block = blocking(local)
    release_block = blocking(local + release)
    counts = {
        status: sum(1 for r in results if r["status"] == status)
        for status in (PASS, FAIL, UNVERIFIED, NOT_APPLICABLE)
    }
    return {
        "gate_runner_version": GATE_RUNNER_VERSION,
        "config_sha256": hashlib.sha256(
            json.dumps(config, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "generated_at": datetime.now(UTC).isoformat(),
        "implementation_commit": _commit(root),
        "counts": counts,
        "local_acceptance": {
            "status": "ACCEPTED_LOCAL" if not local_block else "NOT_ACCEPTED",
            "blocking_gates": local_block,
        },
        "production_release_eligibility": {
            "status": "ELIGIBLE" if not release_block else "NOT_ELIGIBLE",
            "blocking_gates": release_block,
        },
        "note": "Mocked, scripted and deterministic evidence never satisfy a real-model gate.",
        "results": results,
    }


def _commit(root: Path) -> str:
    completed = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() or "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--json-out", required=True)
    args = parser.parse_args()
    out = Path(args.json_out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing evidence: {out}")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    report = run(config)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(
        json.dumps(
            {
                "counts": report["counts"],
                "local_acceptance": report["local_acceptance"]["status"],
                "production_release_eligibility": report["production_release_eligibility"][
                    "status"
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
