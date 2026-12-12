"""Phase 5A image brightness measurement for the Living House captures.

Method (documented in V6_1_LIVING_DIGITAL_TWIN.md):
- Each capture is a 1140 x 592 canvas screenshot, taken with the same camera, viewport,
  quality and device states.
- Luma per pixel is Rec. 709 weights applied to the sRGB values stored in the PNG (not linearised).
- The score of a region is the mean luma of its pixels. A region is a fixed rectangle
  chosen on the reference composition; the same rectangle is used for every time of day.
- The result is image brightness on a 0-255 scale. It is NOT physical illuminance,
  not lux, and not a claim about real daylight.

Usage (from the repository root):
  python web/qa/phase5a-brightness.py <prefix> <out_dir>
where <prefix> matches the PNG names, e.g. phase5a-00-before, and <out_dir> is the evidence folder.
It writes <prefix>-brightness.json and <prefix>-roi-overlay.png (regions drawn on the noon capture).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Rectangles as (left, top, right, bottom) in pixels of the 1140 x 592 canvas.
ROOM_REGIONS: dict[str, tuple[int, int, int, int]] = {
    "interior_wall": (200, 90, 400, 200),
    "furniture_surface": (260, 372, 460, 410),
    "interior_floor": (860, 470, 1000, 560),
    "exterior_window": (880, 250, 990, 330),
}
WINDOW_REGIONS: dict[str, tuple[int, int, int, int]] = {
    "exterior_window": (575, 130, 700, 260),
    "interior_wall": (930, 150, 1120, 300),
    "furniture_surface": (330, 400, 500, 440),
}
TIMES = ("morning", "noon", "sunset", "night")
SHOTS: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "room": ROOM_REGIONS,
    "window": WINDOW_REGIONS,
}
# Window shots exist only at noon and night (see phase5a-day-night-shots.mjs).
AVAILABLE_TIMES: dict[str, tuple[str, ...]] = {"room": TIMES, "window": ("noon", "night")}


def region_luma(image: np.ndarray, box: tuple[int, int, int, int]) -> float:
    left, top, right, bottom = box
    crop = image[top:bottom, left:right, :3].astype(np.float64)
    luma = 0.2126 * crop[..., 0] + 0.7152 * crop[..., 1] + 0.0722 * crop[..., 2]
    return float(luma.mean())


def measure(prefix: str, out_dir: Path) -> dict:
    result: dict[str, dict] = {
        "method": "mean Rec.709 luma of sRGB pixels, 0-255, not illuminance",
        "prefix": prefix,
        "shots": {},
    }
    for shot, regions in SHOTS.items():
        for time in AVAILABLE_TIMES[shot]:
            path = out_dir / f"{prefix}-{shot}-{time}.png"
            if not path.exists():
                continue
            image = np.asarray(Image.open(path).convert("RGB"))
            result["shots"][f"{shot}-{time}"] = {
                "size": [int(image.shape[1]), int(image.shape[0])],
                **{name: round(region_luma(image, box), 1) for name, box in regions.items()},
            }
    return result


def overlay(prefix: str, out_dir: Path) -> None:
    source = out_dir / f"{prefix}-room-noon.png"
    if not source.exists():
        return
    image = Image.open(source).convert("RGB")
    draw = ImageDraw.Draw(image)
    for name, (left, top, right, bottom) in ROOM_REGIONS.items():
        draw.rectangle((left, top, right, bottom), outline=(255, 0, 0), width=2)
        draw.text((left + 4, top + 4), name, fill=(255, 0, 0))
    image.save(out_dir / f"{prefix}-roi-overlay.png")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    prefix, out_dir = argv[1], Path(argv[2])
    result = measure(prefix, out_dir)
    if not result["shots"]:
        print(f"no captures found for prefix {prefix} in {out_dir}")
        return 1
    (out_dir / f"{prefix}-brightness.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    overlay(prefix, out_dir)
    print(json.dumps(result["shots"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
