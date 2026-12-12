// Procedural exterior seen through the living-room glass: a sky with distant buildings, then a near garden band
// with hedges, trees and lawn. Both are drawn once on canvases and cached, so they need no image file and no
// network request. Daylight and night are NOT separate textures: the material colour multiplies the texture by the
// exterior tint from environment.ts, so a time change never redraws a canvas.
//
// Approximation: the buildings and trees are flat cut-outs, not modelled volumes. They are placed on two depths so
// that moving the camera shifts the far layer less than the near layer (parallax).
import { CanvasTexture, SRGBColorSpace, type Texture } from "three";

export type ExteriorLayerId = "far" | "garden";

export interface ExteriorLayer {
  id: ExteriorLayerId;
  /** Centre height of the plane in metres. */
  y: number;
  /** Depth of the plane (z in metres). Negative is north, outside the living-room glass wall. */
  z: number;
  width: number;
  height: number;
  /** Whether the texture has transparency (the garden band), so the far layer and sky show through it. */
  transparent: boolean;
}

/** Two depths: distant architecture behind, garden in front. The garden stays within the view of the glass. */
export const EXTERIOR_LAYERS: readonly ExteriorLayer[] = [
  { id: "far", y: 5, z: -16, width: 70, height: 16, transparent: false },
  { id: "garden", y: 2.2, z: -7, width: 36, height: 6, transparent: true },
];

const SKY_TOP = "#E6ECEF";
const SKY_HORIZON = "#D5DEE3";
const BUILDING_LIGHT = "#BCC6CC";
const BUILDING_SHADE = "#A8B4BB";
const WINDOW_TINT = "#97A5AE";
const LAWN_LIGHT = "#B2C0A2";
const LAWN_DARK = "#A3B392";
const HEDGE_LIGHT = "#8FA083";
const HEDGE_DARK = "#7C906F";
const TREE_CANOPY = "#7E9A73";
const TREE_TRUNK = "#6B6A5C";

const textureCache = new Map<ExteriorLayerId, Texture>();

/** Small deterministic generator, so the skyline is the same on every load. */
function seededRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

function canvasContext(canvas: HTMLCanvasElement): CanvasRenderingContext2D | null {
  return canvas.getContext("2d");
}

function drawFar(context: CanvasRenderingContext2D, width: number, height: number): void {
  const sky = context.createLinearGradient(0, 0, 0, height);
  sky.addColorStop(0, SKY_TOP);
  sky.addColorStop(0.7, SKY_HORIZON);
  sky.addColorStop(1, SKY_HORIZON);
  context.fillStyle = sky;
  context.fillRect(0, 0, width, height);

  // Neighbouring houses and blocks: a row of flat-roofed volumes of varied height, with a grid of windows.
  const random = seededRandom(20260612);
  let x = -20;
  while (x < width + 20) {
    const blockWidth = 60 + random() * 90;
    const blockHeight = height * (0.3 + random() * 0.22);
    const top = height * 0.7 - blockHeight;
    context.fillStyle = random() > 0.5 ? BUILDING_LIGHT : BUILDING_SHADE;
    context.fillRect(x, top, blockWidth, height);
    context.fillStyle = WINDOW_TINT;
    for (let wy = top + 14; wy < height * 0.7 - 10; wy += 22) {
      for (let wx = x + 10; wx < x + blockWidth - 14; wx += 18) {
        context.fillRect(wx, wy, 8, 10);
      }
    }
    x += blockWidth + 8 + random() * 30;
  }
}

function drawGarden(context: CanvasRenderingContext2D, width: number, height: number): void {
  // Transparent above the garden: only the lawn, hedges and trees are painted over the far layer.
  context.clearRect(0, 0, width, height);
  const lawn = context.createLinearGradient(0, height * 0.72, 0, height);
  lawn.addColorStop(0, LAWN_LIGHT);
  lawn.addColorStop(1, LAWN_DARK);
  context.fillStyle = lawn;
  context.fillRect(0, height * 0.72, width, height * 0.28);

  const random = seededRandom(7);
  // Hedge line along the bottom third of the band.
  for (let x = -10; x < width + 10; x += 40 + random() * 30) {
    const radius = height * (0.1 + random() * 0.05);
    context.beginPath();
    context.ellipse(x, height * 0.72, radius * 2.2, radius * 1.4, 0, 0, Math.PI * 2);
    context.fillStyle = random() > 0.5 ? HEDGE_LIGHT : HEDGE_DARK;
    context.fill();
  }
  // Two garden trees: a trunk and a rounded canopy.
  for (const [tx, scale] of [
    [width * 0.18, 1],
    [width * 0.86, 0.8],
  ] as const) {
    context.fillStyle = TREE_TRUNK;
    context.fillRect(tx - 4, height * 0.45, 8, height * 0.3 * scale);
    context.beginPath();
    context.ellipse(tx, height * 0.36, height * 0.17 * scale, height * 0.2 * scale, 0, 0, Math.PI * 2);
    context.fillStyle = TREE_CANOPY;
    context.fill();
  }
}

/** Cached texture for one exterior layer. Shared by every room that shows the exterior; never disposed per room. */
export function exteriorTexture(id: ExteriorLayerId): Texture {
  const cached = textureCache.get(id);
  if (cached !== undefined) return cached;
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 512;
  const context = canvasContext(canvas);
  if (context !== null) {
    if (id === "far") drawFar(context, canvas.width, canvas.height);
    else drawGarden(context, canvas.width, canvas.height);
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  textureCache.set(id, texture);
  return texture;
}
