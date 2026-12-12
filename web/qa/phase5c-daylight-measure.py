"""Phase 5C daylight measurements for the living room.

Input: the captures written by phase5c-curtain-run.mjs. Method: the same regions and luma
as the Phase 5B living measurement (phase5b-final-living-ceiling-measure.py), namely Rec. 709
mean luma of sRGB pixels in fixed rectangles and the clipped share (luma >= 250). This is image
brightness, not lux, and not physical daylight. The script also writes an overlay that draws
the regions on one capture.

Usage (repository root): PYTHONIOENCODING=utf-8 python web/qa/phase5c-daylight-measure.py <run_id>
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REC709 = np.array([0.2126, 0.7152, 0.0722])
DIR = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "04_ui_ux_and_frontend"
    / "assets"
    / "v6-1-living"
)
# Same living-room rectangles as the Phase 5B measurement, on the 1140 x 593 medium canvas.
REGIONS = {
    "wall_above_painting": (430, 60, 580, 140),
    "floor_right_of_sofa": (860, 470, 1000, 560),
    "sofa_seat": (260, 330, 500, 400),
    "exterior_window": (880, 250, 990, 330),
}
DAY_LEVELS = [0, 25, 50, 75, 100]


def load(name):
    return np.asarray(Image.open(DIR / name).convert("RGB"), dtype=float)


def stats(image, box):
    x0, y0, x1, y1 = box
    values = image[y0:y1, x0:x1, :3] @ REC709
    return {
        "mean": round(float(values.mean()), 1),
        "clipped_share_pct": round(float((values >= 250).mean() * 100), 2),
    }


def measure(name):
    image = load(name)
    return {region: stats(image, box) for region, box in REGIONS.items()}


def overlay(name, out_name):
    image = Image.open(DIR / name).convert("RGB")
    draw = ImageDraw.Draw(image)
    for region, box in REGIONS.items():
        draw.rectangle(box, outline=(255, 0, 0), width=3)
        draw.text((box[0] + 4, box[1] + 4), region, fill=(255, 0, 0))
    image.save(DIR / out_name)
    return out_name


def main():
    run = sys.argv[1]
    prefix = f"phase5c-{run}"
    day = {level: f"{prefix}-noon-living-{level}.png" for level in DAY_LEVELS}
    night = {"closed": f"{prefix}-night-living-0.png", "open": f"{prefix}-night-living-100.png"}
    result = {
        "runId": run,
        "method": "Rec. 709 mean luma and clipped share (luma >= 250); image brightness, not lux.",
        "day": {},
        "night": {},
    }
    missing = [
        name for name in list(day.values()) + list(night.values()) if not (DIR / name).exists()
    ]
    if missing:
        result["missing"] = missing
    day_present = {level: name for level, name in day.items() if (DIR / name).exists()}
    for level, name in day_present.items():
        result["day"][str(level)] = measure(name)
    for label, name in night.items():
        if (DIR / name).exists():
            result["night"][label] = measure(name)
    # Monotonic check across the noon openness levels, per region. Reported, not forced.
    result["day_monotonic_nondecreasing"] = {}
    for region in REGIONS:
        means = [
            result["day"][str(level)][region]["mean"]
            for level in DAY_LEVELS
            if str(level) in result["day"]
        ]
        result["day_monotonic_nondecreasing"][region] = (
            bool(all(b >= a - 0.5 for a, b in zip(means, means[1:], strict=False)))
            if means
            else None
        )
    if day_present:
        first = next(iter(day_present.values()))
        result["overlay"] = overlay(first, f"{prefix}-daylight-regions-overlay.png")
    out = DIR / f"{prefix}-daylight-measurements.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                "written": out.name,
                "day_levels": list(result["day"]),
                "night": list(result["night"]),
                "missing": result.get("missing", []),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
