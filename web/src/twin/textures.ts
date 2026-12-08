// Floor materials drawn at runtime on a canvas. No image files: nothing to license or download.
import { CanvasTexture, RepeatWrapping, SRGBColorSpace, type Texture } from "three";

function canvasTexture(size: number, draw: (ctx: CanvasRenderingContext2D) => void): Texture {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (ctx !== null) draw(ctx);
  const texture = new CanvasTexture(canvas);
  texture.wrapS = RepeatWrapping;
  texture.wrapT = RepeatWrapping;
  texture.colorSpace = SRGBColorSpace;
  return texture;
}

/** Light oak planks with slight tone changes between boards. */
export function woodFloorTexture(): Texture {
  return canvasTexture(512, (ctx) => {
    const planks = 8;
    const h = 512 / planks;
    for (let i = 0; i < planks; i++) {
      const tone = 200 + ((i * 37) % 17) - 8;
      ctx.fillStyle = `rgb(${tone}, ${tone - 38}, ${tone - 80})`;
      ctx.fillRect(0, i * h, 512, h);
      ctx.fillStyle = "rgba(90, 60, 30, 0.35)";
      ctx.fillRect(0, i * h, 512, 2);
      // Staggered butt joints, so the seams do not line up.
      const joint = ((i * 173) % 400) + 40;
      ctx.fillRect(joint, i * h, 2, h);
    }
  });
}

/** Soft, even carpet with fine speckle. */
export function carpetTexture(): Texture {
  return canvasTexture(256, (ctx) => {
    ctx.fillStyle = "#d9d2c5";
    ctx.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1600; i++) {
      const v = 200 + ((i * 53) % 40);
      ctx.fillStyle = `rgba(${v}, ${v - 10}, ${v - 22}, 0.45)`;
      ctx.fillRect((i * 97) % 256, (i * 31) % 256, 2, 2);
    }
  });
}
