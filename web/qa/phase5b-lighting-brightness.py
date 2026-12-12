"""Phase 5B image brightness of the lighting comparison captures.

Method (documented in V6_1_LIVING_DIGITAL_TWIN.md, section 18):
- Each capture is a canvas screenshot. Within a pair the camera, viewport,
  quality and time are the same.
- A pixel's luma is Rec. 709 weights applied to the sRGB values in the PNG
  (not linearised).
- A region's score is the mean luma of its pixels. Regions are fixed rectangles
  in canvas pixels.
- The score is image brightness on a 0-255 scale. It is NOT physical illuminance
  (lux) and says nothing about how much light a fixture emits.

Usage (from the repository root):
  python web/qa/phase5b-lighting-brightness.py <captures_dir> <prefix> <out_json>
      [--overlay <out_png>]
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# (x0, y0, x1, y1) in canvas pixels. Check them with --overlay before reporting.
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
REC709 = np.array([0.2126, 0.7152, 0.0722])


def region_luma(pixels: np.ndarray) -> float:
    return float((pixels[..., :3] @ REC709).mean())


def measure(path: Path, regions: dict) -> dict:
    image = np.asarray(Image.open(path).convert("RGB"), dtype=float)
    return {
        name: round(region_luma(image[y0:y1, x0:x1]), 1)
        for name, (x0, y0, x1, y1) in regions.items()
    }


def draw_overlay(path: Path, regions: dict, out: Path) -> None:
    image = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(image)
    for name, box in regions.items():
        draw.rectangle(box, outline=(255, 0, 0), width=2)
        draw.text((box[0] + 4, box[1] + 4), name, fill=(255, 0, 0))
    image.save(out)


def comparison(captures: Path, prefix: str, off_name: str, on_name: str, regions: dict) -> dict:
    off = measure(captures / f"{prefix}-{off_name}.png", regions)
    on = measure(captures / f"{prefix}-{on_name}.png", regions)
    return {
        "off_capture": f"{prefix}-{off_name}.png",
        "on_capture": f"{prefix}-{on_name}.png",
        "regions": {
            n: {"off": off[n], "on": on[n], "delta": round(on[n] - off[n], 1)} for n in regions
        },
    }


if __name__ == "__main__":
    captures, prefix, out_json = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    comparisons = {
        "living_noon_ceiling": (
            "living-noon-lights-off",
            "living-noon-living-ceiling-on",
            LIVING_REGIONS,
        ),
        "living_night_ceiling": (
            "living-night-lights-off",
            "living-night-living-ceiling-on",
            LIVING_REGIONS,
        ),
        "living_night_guest_bedside_leak": (
            "living-night-lights-off",
            "living-night-guest-bedside-only",
            LIVING_REGIONS,
        ),
        "guest_night_living_ceiling_leak": (
            "guest-night-lights-off",
            "guest-night-living-ceiling-only",
            GUEST_REGIONS,
        ),
        "guest_night_own_bedside": (
            "guest-night-lights-off",
            "guest-night-guest-bedside-only",
            GUEST_REGIONS,
        ),
    }
    report = {
        "method": "Mean Rec.709 luma (0-255) of fixed canvas regions. Image brightness only.",
        "comparisons": {k: comparison(captures, prefix, *v) for k, v in comparisons.items()},
    }
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if "--overlay" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--overlay") + 1])
        draw_overlay(captures / f"{prefix}-living-night-living-ceiling-on.png", LIVING_REGIONS, out)
        draw_overlay(
            captures / f"{prefix}-guest-night-guest-bedside-only.png",
            GUEST_REGIONS,
            out.with_name(out.stem + "-guest.png"),
        )
    for key, value in report["comparisons"].items():
        print(key, {n: (r["off"], r["on"], r["delta"]) for n, r in value["regions"].items()})
