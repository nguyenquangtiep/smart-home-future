"""Compare two Phase 5C room captures pixel by pixel.

Usage (from the repository root):
    python web/qa/phase5c-closeout-compare.py <before-prefix> <after-prefix> <out-name>

Each prefix is the evidence prefix of one run, for example phase5c-closeout-base1.
For every room and curtain state the script compares the two captures of the same
room, camera and state. Results are image brightness (Rec. 709 luma, 0 to 255),
not physical lux. The output name must be new; existing evidence is never overwritten.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

EVIDENCE = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "04_ui_ux_and_frontend"
    / "assets"
    / "v6-1-living"
)
ROOMS = ["living", "master", "guest", "bedroom2"]
STATES = ["open", "closed"]
LUMA = np.array([0.2126, 0.7152, 0.0722])
CHANGED_THRESHOLD = 8.0


def luma(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=float) @ LUMA


def compare(before: np.ndarray, after: np.ndarray) -> dict[str, float]:
    diff = after - before
    changed = np.abs(diff) > CHANGED_THRESHOLD
    return {
        "mean_before": round(float(before.mean()), 2),
        "mean_after": round(float(after.mean()), 2),
        "mean_delta": round(float(diff.mean()), 2),
        "changed_share": round(float(changed.mean()), 4),
        "brighter_share": round(float((diff > CHANGED_THRESHOLD).mean()), 4),
        "darker_share": round(float((diff < -CHANGED_THRESHOLD).mean()), 4),
    }


def main() -> None:
    before_prefix, after_prefix, out_name = sys.argv[1], sys.argv[2], sys.argv[3]
    out_path = EVIDENCE / f"{out_name}.json"
    if out_path.exists():
        raise SystemExit(f"refusing to overwrite existing evidence: {out_path}")
    result: dict[str, dict[str, dict[str, float]]] = {}
    for room in ROOMS:
        result[room] = {}
        for state in STATES:
            before = EVIDENCE / f"{before_prefix}-{room}-{state}.png"
            after = EVIDENCE / f"{after_prefix}-{room}-{state}.png"
            result[room][state] = compare(luma(before), luma(after))
    payload = {
        "before": before_prefix,
        "after": after_prefix,
        "threshold": CHANGED_THRESHOLD,
        "rooms": result,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(out_path)


if __name__ == "__main__":
    main()
