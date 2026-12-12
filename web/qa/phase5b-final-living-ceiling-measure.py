"""Phase 5B checkpoint 4 (section E): living ceiling light, exterior-window ablation and living-
room wall/sofa response.

Pairs (same camera, time, quality and viewport): lights-off vs living-ceiling-on, with the
exterior scene shown and hidden.
Usage (repository root): python web/qa/phase5b-final-living-ceiling-measure.py <off_run> <on_run>
Writes phase5b-final-<on_run>-cp4e-measurements.json. Image brightness (Rec. 709 luma of sRGB),
not lux.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
REC709 = np.array([0.2126, 0.7152, 0.0722])
DIR = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "04_ui_ux_and_frontend"
    / "assets"
    / "v6-1-living"
)
# Same living-room regions as phase5b-lighting-brightness.py, plus a sofa-only region for the
# clipping check.
REGIONS = {
    "wall_above_painting": (430, 60, 580, 140),
    "floor_right_of_sofa": (860, 470, 1000, 560),
    "sofa_seat": (260, 330, 500, 400),
    "exterior_window": (880, 250, 990, 330),
}


def load(name):
    return np.asarray(Image.open(DIR / name).convert("RGB"), dtype=float)


def stats(image, box):
    x0, y0, x1, y1 = box
    values = image[y0:y1, x0:x1, :3] @ REC709
    return {
        "mean": round(float(values.mean()), 1),
        "clipped_share_pct": round(float((values >= 250).mean() * 100), 2),
    }


def main():
    off_run, on_run = sys.argv[1], sys.argv[2]
    off_prefix, on_prefix = f"phase5b-final-{off_run}-cp4", f"phase5b-final-{on_run}-cp4e"
    pairs = {
        "exterior_shown": (
            f"{off_prefix}-living-night-lights-off-exterior.png",
            f"{on_prefix}-living-night-living-ceiling-exterior.png",
        ),
        "exterior_hidden": (
            f"{off_prefix}-living-night-lights-off-no-exterior.png",
            f"{on_prefix}-living-night-living-ceiling-no-exterior.png",
        ),
    }
    out = {
        "method": (
            "Rec. 709 mean luma and clipped share (luma >= 250) per fixed region; "
            "image brightness, not "
            "lux. "
        ),
        "pairs": {},
    }
    for label, (off_name, on_name) in pairs.items():
        off, on = load(off_name), load(on_name)
        out["pairs"][label] = {
            "off": off_name,
            "on": on_name,
            "regions": {
                region: {
                    "off": stats(off, box),
                    "on": stats(on, box),
                    "delta_mean": round(stats(on, box)["mean"] - stats(off, box)["mean"], 1),
                }
                for region, box in REGIONS.items()
            },
        }
    (DIR / f"{on_prefix}-measurements.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for label, pair in out["pairs"].items():
        print(label)
        for region, row in pair["regions"].items():
            print(
                f"  {region:22s} {row['off']['mean']:6.1f} -> {row['on']['mean']:6.1f}"
                f"  delta {row['delta_mean']:+6.1f}  clipped_on {row['on']['clipped_share_pct']}%"
            )


if __name__ == "__main__":
    main()
