"""Phase 5B image brightness of the lighting comparison captures.

Method (documented in V6_1_LIVING_DIGITAL_TWIN.md, section 18):
- Each capture is a canvas screenshot (1140 x 593) taken with the same camera, viewport, quality and time for a pair.
- The luma of a pixel is Rec. 709 applied to the sRGB values stored in the PNG (not linearised).
- A region's score is the mean luma of its pixels. Regions are fixed rectangles chosen on the reference composition.
- The result is image brightness on a 0-255 scale. It is NOT physical illuminance, not lux, and not a measure of how
  much light a fixture emits.

Usage (from the repository root):
  python web/qa/phase5b-lighting-brightness.py <captures_dir> <prefix> <out_json> [--overlay <out_png>]
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# (x0, y0, x1, y1) in canvas pixels.
LIVING_REGIONS = {
    "wall_above_painting": (430, 60, 580, 140),
    "floor_right_of_sofa": (860, 470, 1000, 560),
    "sofa_seat": (260, 330, 500, 400),
    "exterior_window": (880, 250, 990, 330),
}
GUEST_REGIONS = {
    "wall_left": (20, 40, 260, 280),
    "nightstand_and_lamp": (280, 330, 400, 500),
    "bed": (450, 300, 840, 450),
    "exterior_window": (680, 60, 940, 200),
}


def luma(region_pixels: np.ndarray) -> float:
    weights = np.array([0.2126, 0.7152, 0.0722])
    return float((region_pixels[..., :3] @ weights).mean())


def measure(path: Path, regions: dict) -> dict:
    image = np.asarray(Image.open(path).convert("RGB"), dtype=float)
    result = {}
    for name, (x0, y0, x1, y1) in regions.items():
        result[name] = round(luma(image[y0:y1, x0:x1]), 1)
    return result


def overlay(path: Path, regions: dict, out: Path) -> None:
    image = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(image)
    for name, box in regions.items():
        draw.rectangle(box, outline=(255, 0, 0), width=2)
        draw.text((box[0] + 4, box[1] + 4), name, fill=(255, 0, 0))
    image.save(out)


if __name__ == "__main__":
    captures = Path(sys.argv[1])
    prefix = sys.argv[2]
    out_json = Path(sys.argv[3])
    comparisons = {
        "living_noon": ("living-noon-lights-off", "living-noon-living-ceiling-on", LIVING_REGIONS),
        "living_night": ("living-night-lights-off", "living-night-living-ceiling-on", LIVING_REGIONS),
        "living_night_adjacent_guest_bedside": ("living-night-lights-off", "living-night-guest-bedside-only", LIVING_REGIONS),
        "guest_night_adjacent_living_ceiling": ("guest-night-lights-off", "guest-night-living-ceiling-only", GUEST_REGIONS),
        "guest_night_own_bedside": ("guest-night-lights-off", "guest-night-guest-bedside-only", GUEST_REGIONS),
    }
    report = {"method": "Mean Rec.709 luma (0-255) of fixed regions; image brightness, not illuminance.", "comparisons": {}}
    for label, (off_name, on_name, regions) in comparisons.items():
        off = measure(captures / f"{prefix}-{off_name}.png", regions)
        on = measure(captures / f"{prefix}-{on_name}.png", regions)
        report["comparisons"][label] = {
            "off_capture": f"{prefix}-{off_name}.png",
            "on_capture": f"{prefix}-{on_name}.png",
            "regions": {name: {"off": off[name], "on": on[name], "delta": round(on[name] - off[name], 1)} for name in regions},
        }
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if "--overlay" in sys.argv:
        overlay_out = Path(sys.argv[sys.argv.index("--overlay") + 1])
        overlay(captures / f"{prefix}-living-night-living-ceiling-on.png", LIVING_REGIONS, overlay_out)
        overlay(captures / f"{prefix}-guest-night-guest-bedside-only.png", GUEST_REGIONS, overlay_out.with_name(overlay_out.stem + "-guest.png"))
    print(json.dumps({k: v["regions"] for k, v in report["comparisons"].items()}, ensure_ascii=False, indent=1))
