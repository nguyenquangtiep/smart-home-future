// Picture shown on the television screen while it is confirmed on. It is a procedural landscape (sky, sun, two ridges and
// a lake) drawn once on a canvas and cached, so it needs no image file, no licence check and no network request. The
// content is deterministic: the same code always draws the same picture. It is not a photograph and it is not a video.
//
// The screen never shows a picture when it is off (a dark screen) or unknown (a grey screen); livingAppliances.ts and
// LivingAppliances3D.tsx decide that from the confirmed state. Nothing here shows playback, a channel or a volume, because
// the device does not support them.
import { CanvasTexture, SRGBColorSpace, type Texture } from "three";

/** Width and height of the drawn television screen in metres (the plane in LivingAppliances3D.tsx). */
export const TELEVISION_SCREEN_SIZE: readonly [number, number] = [1.3, 0.7];

/** Canvas size in pixels. The aspect ratio matches the screen plane, so the picture is not stretched. */
export const SCREEN_TEXTURE_WIDTH = 1024;
export const SCREEN_TEXTURE_HEIGHT = Math.round((SCREEN_TEXTURE_WIDTH * TELEVISION_SCREEN_SIZE[1]) / TELEVISION_SCREEN_SIZE[0]);

const SKY_TOP = "#6fa8d8";
const SKY_HORIZON = "#e8f1f8";
const SUN_CORE = "#fff7dc";
const FAR_RIDGE = "#8aa3b5";
const NEAR_RIDGE = "#55804f";
const LAKE_NEAR = "#2c6a8f";
const LAKE_FAR = "#5ea3c6";
/** Fraction of the screen height where the sky ends and the far ridge starts. */
const HORIZON = 0.62;
/** Fraction of the screen height where the lake starts. */
const LAKE_TOP = 0.8;

/**
 * Height of a ridge line at horizontal position t (0 at the left edge, 1 at the right edge), as a fraction of the screen
 * height measured from the top. A fixed sum of sines, so the outline is stable. The result stays within base ± amplitude.
 */
export function ridgeHeight(t: number, base: number, amplitude: number, phase: number): number {
  const wave = 0.55 * Math.sin(t * 6.3 + phase) + 0.3 * Math.sin(t * 13.9 + phase * 1.7) + 0.15 * Math.sin(t * 29.1 + phase * 0.6);
  return base - amplitude * wave;
}

/** Minimal drawing surface used by the scene. A browser 2D context satisfies it. */
interface SceneContext {
  fillStyle: string | CanvasGradient | CanvasPattern;
  fillRect(x: number, y: number, width: number, height: number): void;
  beginPath(): void;
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  closePath(): void;
  fill(): void;
  ellipse(x: number, y: number, radiusX: number, radiusY: number, rotation: number, start: number, end: number): void;
  createLinearGradient(x0: number, y0: number, x1: number, y1: number): CanvasGradient;
  createRadialGradient(x0: number, y0: number, r0: number, x1: number, y1: number, r1: number): CanvasGradient;
}

const RIDGE_STEPS = 64;

function drawRidge(context: SceneContext, width: number, height: number, base: number, amplitude: number, phase: number, colour: string): void {
  context.beginPath();
  context.moveTo(0, height);
  for (let step = 0; step <= RIDGE_STEPS; step += 1) {
    const t = step / RIDGE_STEPS;
    context.lineTo(t * width, ridgeHeight(t, base, amplitude, phase) * height);
  }
  context.lineTo(width, height);
  context.closePath();
  context.fillStyle = colour;
  context.fill();
}

/** Draws the landscape onto a canvas context of the given size. Pure drawing: it reads no state. */
export function drawScreenScene(context: SceneContext, width: number, height: number): void {
  // The sky covers the whole canvas. The gradient reaches the horizon colour at HORIZON and stays there below it, so no
  // gap opens between the sky and a ridge that dips under the horizon line (a gap would show the canvas background).
  const sky = context.createLinearGradient(0, 0, 0, height * HORIZON);
  sky.addColorStop(0, SKY_TOP);
  sky.addColorStop(1, SKY_HORIZON);
  context.fillStyle = sky;
  context.fillRect(0, 0, width, height);

  // Sun: a soft radial glow with a bright core, upper right.
  const glow = context.createRadialGradient(width * 0.74, height * 0.26, 0, width * 0.74, height * 0.26, height * 0.36);
  glow.addColorStop(0, "rgba(255,247,220,0.9)");
  glow.addColorStop(1, "rgba(255,247,220,0)");
  context.fillStyle = glow;
  context.fillRect(0, 0, width, height * HORIZON);
  context.beginPath();
  context.ellipse(width * 0.74, height * 0.26, height * 0.06, height * 0.06, 0, 0, Math.PI * 2);
  context.fillStyle = SUN_CORE;
  context.fill();

  drawRidge(context, width, height, HORIZON, 0.1, 0.4, FAR_RIDGE);
  drawRidge(context, width, height, HORIZON + 0.08, 0.06, 2.1, NEAR_RIDGE);

  const lake = context.createLinearGradient(0, height * LAKE_TOP, 0, height);
  lake.addColorStop(0, LAKE_FAR);
  lake.addColorStop(1, LAKE_NEAR);
  context.fillStyle = lake;
  context.fillRect(0, height * LAKE_TOP, width, height * (1 - LAKE_TOP));
}

let cachedTexture: Texture | null = null;

/** The screen picture, drawn once and shared by every television. Never disposed per frame. */
export function screenTexture(): Texture {
  if (cachedTexture !== null) return cachedTexture;
  const canvas = document.createElement("canvas");
  canvas.width = SCREEN_TEXTURE_WIDTH;
  canvas.height = SCREEN_TEXTURE_HEIGHT;
  const context = canvas.getContext("2d");
  if (context !== null) drawScreenScene(context, canvas.width, canvas.height);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  cachedTexture = texture;
  return texture;
}
