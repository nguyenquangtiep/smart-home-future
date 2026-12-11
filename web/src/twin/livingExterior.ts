// Procedural exterior seen through the living-room glass: a bright sky over a muted hedge line.
// Drawn once on a canvas, so it needs no image file and no network request.
import { CanvasTexture, SRGBColorSpace, type Texture } from "three";

const SKY_TOP = "#EEF2F2";
const SKY_HORIZON = "#DCE3DF";
const HEDGE = "#A9B5A3";
const HEDGE_DARK = "#93A08D";

let cache: Texture | null = null;

/** Canvas gradient plus a few soft hedge shapes along the bottom third. */
export function exteriorBackdropTexture(): Texture {
  if (cache !== null) return cache;
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 512;
  const context = canvas.getContext("2d");
  if (context !== null) {
    const sky = context.createLinearGradient(0, 0, 0, canvas.height);
    sky.addColorStop(0, SKY_TOP);
    sky.addColorStop(0.6, SKY_HORIZON);
    sky.addColorStop(1, HEDGE);
    context.fillStyle = sky;
    context.fillRect(0, 0, canvas.width, canvas.height);

    const shrubs: [number, number, number, string][] = [
      [0.1, 0.8, 0.12, HEDGE_DARK],
      [0.35, 0.78, 0.16, HEDGE],
      [0.6, 0.82, 0.14, HEDGE_DARK],
      [0.85, 0.79, 0.12, HEDGE],
    ];
    for (const [x, y, radius, color] of shrubs) {
      context.beginPath();
      context.ellipse(x * canvas.width, y * canvas.height, radius * canvas.width, radius * canvas.height * 0.5, 0, 0, Math.PI * 2);
      context.fillStyle = color;
      context.fill();
    }
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  cache = texture;
  return texture;
}
