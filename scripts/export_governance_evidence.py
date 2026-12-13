"""Export the governance evidence snapshot for the AI Governance dashboard (G3).

The dashboard is a web bundle built from ``web/`` alone (the render Docker image copies no other
folder), so it cannot read ``docs/`` or ``eval/`` at build time. This script copies the three
sources into one JSON file inside ``web/``:

- ``docs/09_security_and_governance/AI_RISK_REGISTER.md`` (risk rows);
- ``docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md`` (control rows);
- ``eval/results/planning_control_latest.json`` (deterministic evaluation results).

The snapshot is a derived copy, not a second source of truth.
``tests/unit/test_governance_evidence`` regenerates it in memory and fails if the committed
file differs, so the dashboard cannot show stale evidence without a failing check.

Usage: ``python scripts/export_governance_evidence.py`` (write) or ``--check`` (compare only).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RISK_REGISTER = ROOT / "docs" / "09_security_and_governance" / "AI_RISK_REGISTER.md"
CONTROL_EVIDENCE = ROOT / "docs" / "09_security_and_governance" / "AI_CONTROL_EVIDENCE.md"
EVAL_RESULTS = ROOT / "eval" / "results" / "planning_control_latest.json"
SNAPSHOT = ROOT / "web" / "src" / "governance" / "evidence.snapshot.json"

LEVELS = ("Thấp", "TB", "Cao")
EXPECTED_RISKS = 21  # V5.0.2 added R-15..R-17; V5.0.3 added R-18, R-19; Phase 6E added R-20, R-21
EXPECTED_CONTROLS = 24  # V5.0.2 added C-18..C-20; V5.0.3 added C-21..C-24
# Stable text labels; the dashboard shows these, never the raw register wording.
CONTROL_STATUS_LABELS = {
    "verified": "Đã xác minh",
    "mixed": "Đã xác minh một phần",
    "partial": "Xác minh một phần",
    "planned": "Kế hoạch",
}


def _plain(text: str) -> str:
    """Remove the Markdown emphasis and code marks that the register uses for layout."""
    return re.sub(r"[*`]", "", text).strip()


def classify_control(status_text: str) -> str:
    if "Kế hoạch" in status_text:
        return "planned"
    if "Đã xác minh" in status_text and (
        "Xác minh một phần" in status_text or "chưa chạy" in status_text
    ):
        return "mixed"
    if "Xác minh một phần" in status_text:
        return "partial"
    if "Đã xác minh" in status_text:
        return "verified"
    raise ValueError(f"unrecognised control status: {status_text!r}")


def read_risks(text: str) -> list[dict[str, str]]:
    rows = []
    for line in text.splitlines():
        cells = [_plain(cell) for cell in line.strip().strip("|").split("|")]
        if len(cells) == 7 and re.fullmatch(r"R-\d{2}", cells[0]) and cells[2] in LEVELS:
            rows.append(
                {
                    "id": cells[0],
                    "description": cells[1],
                    "likelihood": cells[2],
                    "impact": cells[3],
                    "residual": cells[4],
                    "owner": cells[5],
                    "review_status": cells[6],
                }
            )
    if len(rows) != EXPECTED_RISKS:
        raise ValueError(f"expected {EXPECTED_RISKS} risks, found {len(rows)}")
    return rows


def read_controls(text: str) -> list[dict[str, Any]]:
    rows = []
    for line in text.splitlines():
        match = re.match(r"^\|\s*\*\*(C-\d{2})\*\*\s*(.*)$", line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            raise ValueError(f"control row {match.group(1)} has {len(cells)} cells, expected 6")
        status = classify_control(cells[5])
        rows.append(
            {
                "id": match.group(1),
                "description": _plain(cells[0].split("**", 2)[-1]),
                "risks": [_plain(part) for part in cells[1].split(",") if _plain(part)],
                "tests": _plain(cells[2]),
                "events": _plain(cells[3]),
                "evidence": _plain(cells[4]),
                "status": status,
                "status_label": CONTROL_STATUS_LABELS[status],
            }
        )
    if len(rows) != EXPECTED_CONTROLS:
        raise ValueError(f"expected {EXPECTED_CONTROLS} controls, found {len(rows)}")
    return rows


def read_evaluation(text: str) -> dict[str, Any]:
    raw = json.loads(text)
    return {
        "suite": raw["suite"],
        "policy_version": raw["policy_version"],
        "dataset": raw["dataset"],
        "dataset_sha256": raw["dataset_sha256"],
        "generated_at": raw["generated_at"],
        "measured": raw["measured"],
        "proposed_targets": raw["proposed_targets"],
    }


def build_snapshot() -> dict[str, Any]:
    return {
        "sources": [
            "docs/09_security_and_governance/AI_RISK_REGISTER.md",
            "docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md",
            "eval/results/planning_control_latest.json",
        ],
        "risks": read_risks(RISK_REGISTER.read_text(encoding="utf-8")),
        "controls": read_controls(CONTROL_EVIDENCE.read_text(encoding="utf-8")),
        "evaluation": read_evaluation(EVAL_RESULTS.read_text(encoding="utf-8")),
    }


def render(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if the snapshot is stale")
    args = parser.parse_args(argv)
    expected = render(build_snapshot())
    if args.check:
        current = SNAPSHOT.read_text(encoding="utf-8") if SNAPSHOT.exists() else ""
        if current != expected:
            print(f"{SNAPSHOT} is stale: run python scripts/export_governance_evidence.py")
            return 1
        print("governance evidence snapshot is current")
        return 0
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(expected, encoding="utf-8", newline="\n")
    print(f"wrote {SNAPSHOT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
