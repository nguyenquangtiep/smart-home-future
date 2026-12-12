"""Phase 5B checkpoint 4 image measurement (kitchen, dining, adjacency, exterior window).

Same method as phase5b-lighting-brightness.py: Rec. 709 luma of sRGB pixels, mean per fixed
rectangle, image brightness
on a 0-255 scale (NOT lux). Also reports the share of pixels at or above 250 (clipping) inside
each region.
Overlays draw every region on its image so the rectangles can be checked against the geometry.

Usage (from the repository root):
  python web/qa/phase5b-final-lighting-cp4-measure.py <run_id>
Writes:
docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-final-<run_id>-cp4-measurements.json and
overlay PNGs.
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

# (x0, y0, x1, y1) in canvas pixels (canvas 1140 x 593). Checked with overlays before use.
DINING = {
    "table_top": (480, 320, 660, 370),
    "back_wall_right": (700, 200, 1040, 260),
    "floor_left": (200, 460, 420, 560),
    "chair_left_seat": (320, 430, 440, 470),
    "window_glass_left": (255, 40, 520, 170),
    "window_glass_right": (700, 10, 1100, 170),
}
KITCHEN = {
    "left_wall": (60, 60, 280, 330),
    "counter_top": (560, 255, 900, 285),
    "cabinet_front": (560, 320, 740, 400),
    "floor": (120, 420, 500, 560),
    "window_glass": (680, 60, 940, 240),
}
# The living-room camera regions from the earlier closeout (phase5b-lighting-brightness.py), for
# adjacency checks.
LIVING = {
    "wall_above_painting": (430, 60, 580, 140),
    "floor_right_of_sofa": (860, 470, 1000, 560),
    "sofa_seat": (260, 330, 500, 400),
    "exterior_window": (880, 250, 990, 330),
}


def luma(pixels: np.ndarray) -> np.ndarray:
    return pixels[..., :3] @ REC709


def region_stats(image: np.ndarray, box: tuple[int, int, int, int]) -> dict:
    x0, y0, x1, y1 = box
    values = luma(image[y0:y1, x0:x1])
    return {
        "mean": round(float(values.mean()), 1),
        "clipped_share_pct": round(float((values >= 250).mean() * 100), 2),
    }


def load(name: str) -> np.ndarray:
    return np.asarray(Image.open(DIR / name).convert("RGB"), dtype=float)


def overlay(name: str, regions: dict, out: str) -> None:
    image = Image.open(DIR / name).convert("RGB")
    draw = ImageDraw.Draw(image)
    for label, box in regions.items():
        draw.rectangle(box, outline=(255, 0, 0), width=2)
        draw.text((box[0] + 3, box[1] + 3), label, fill=(255, 0, 0))
    image.save(DIR / out)


def main() -> None:
    run_id = sys.argv[1]
    prefix = f"phase5b-final-{run_id}-cp4"
    pairs = {
        "kitchen": (
            f"{prefix}-kitchen-night-lights-off.png",
            f"{prefix}-kitchen-night-kitchen-ceiling-on.png",
            KITCHEN,
        ),
        "dining": (
            f"{prefix}-dining-night-lights-off.png",
            f"{prefix}-dining-night-pendant-on.png",
            DINING,
        ),
    }
    result = {
        "runId": run_id,
        "method": (
            "Rec. 709 mean luma per region on sRGB pixels; clipped share = pixels with luma "
            ">= 250. "
            "Image brightness, not lux. "
        ),
        "pairs": {},
    }
    for room, (off_name, on_name, regions) in pairs.items():
        off, on = load(off_name), load(on_name)
        rows = {}
        for label, box in regions.items():
            a, b = region_stats(off, box), region_stats(on, box)
            rows[label] = {"off": a, "on": b, "delta_mean": round(b["mean"] - a["mean"], 1)}
        result["pairs"][room] = {"off": off_name, "on": on_name, "regions": rows}
        overlay(on_name, regions, f"{prefix}-{room}-overlay.png")

    # Adjacency: the living room at night with only the kitchen or only the dining light on, against
    # all-off.
    base = f"{prefix}-living-night-lights-off-exterior.png"
    base_img = load(base)
    adjacency = {}
    for source in ("kitchen-only", "dining-only"):
        other = load(f"{prefix}-living-night-{source}.png")
        adjacency[source] = {
            label: round(region_stats(other, box)["mean"] - region_stats(base_img, box)["mean"], 1)
            for label, box in LIVING.items()
        }
    result["adjacency_living_delta_mean"] = adjacency
    overlay(base, LIVING, f"{prefix}-living-overlay.png")

    # Exterior-window ablation: the same living view at night with and without the exterior scene
    # (lights off).
    no_ext = load(f"{prefix}-living-night-lights-off-no-exterior.png")
    ext = base_img
    result["exterior_ablation_window_mean"] = {
        label: {
            "no_exterior": region_stats(no_ext, box)["mean"],
            "exterior": region_stats(ext, box)["mean"],
        }
        for label, box in {"exterior_window": LIVING["exterior_window"]}.items()
    }
    (DIR / f"{prefix}-cp4-measurements.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in result.items() if k != "method"}, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    main()
