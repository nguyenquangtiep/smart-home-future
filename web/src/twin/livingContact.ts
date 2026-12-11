// Contact shading for the Living House: soft dark decals under furniture that touches the floor or rug,
// and along the base of the living-room walls. They stand in for ambient occlusion, which is too costly to
// run on every frame in this scene. They are approximations, not computed light transport.

import type { Primitive } from "./livingFurniture";

export interface ContactDecal {
  /** Centre on the floor plan, in metres. */
  x: number;
  z: number;
  /** Half extents of the decal, in metres. */
  halfX: number;
  halfZ: number;
  /** Height of the surface the decal lies on (floor or rug), in metres. */
  y: number;
  /** Opacity of the decal, 0 to MAX_CONTACT_STRENGTH. */
  strength: number;
}

/** Largest gap between a piece and its surface that still casts contact shading. */
export const MAX_CONTACT_LIFT = 0.2;
/** Strongest opacity a contact decal may have, so the shading never reads as an outline. */
export const MAX_CONTACT_STRENGTH = 0.55;
/** Opacity of the shading along a wall base. */
export const WALL_BASE_STRENGTH = 0.3;

const RUG_ID = "rug";

/** Half extents on the floor plan and the bottom height of a primitive. */
function footprintOf(primitive: Primitive): { halfX: number; halfZ: number; bottom: number } | null {
  switch (primitive.shape) {
    case "box":
      return { halfX: primitive.size[0] / 2, halfZ: primitive.size[2] / 2, bottom: primitive.at[1] - primitive.size[1] / 2 };
    case "cylinder":
      return {
        halfX: primitive.radius * primitive.scale[0],
        halfZ: primitive.radius * primitive.scale[1],
        bottom: primitive.at[1] - primitive.height / 2,
      };
    case "sphere":
      return { halfX: primitive.radius, halfZ: primitive.radius, bottom: primitive.at[1] - primitive.radius };
    case "soft":
      return { halfX: primitive.halfSize[0], halfZ: primitive.halfSize[2], bottom: primitive.at[1] - primitive.halfSize[1] };
    case "curtain":
      return null;
  }
}

/** Top height of the rug under a point, or 0 for bare floor. */
function surfaceAt(x: number, z: number, furniture: readonly Primitive[]): number {
  const rug = furniture.find((p) => p.id === RUG_ID);
  if (rug === undefined || rug.shape !== "box") return 0;
  const inside =
    Math.abs(x - rug.at[0]) <= rug.size[0] / 2 && Math.abs(z - rug.at[2]) <= rug.size[2] / 2;
  return inside ? rug.at[1] + rug.size[1] / 2 : 0;
}

/**
 * Decals for every piece that stands on a surface within MAX_CONTACT_LIFT, with strength that fades as the
 * gap grows. Curtains and the rug itself are skipped: the curtain is hung, and the rug is the surface.
 */
export function furnitureContactDecals(furniture: readonly Primitive[]): ContactDecal[] {
  const decals: ContactDecal[] = [];
  for (const primitive of furniture) {
    if (primitive.id === RUG_ID) continue;
    const extent = footprintOf(primitive);
    if (extent === null) continue;
    const surface = surfaceAt(primitive.at[0], primitive.at[2], furniture);
    const lift = extent.bottom - surface;
    if (lift < -0.03 || lift > MAX_CONTACT_LIFT) continue;
    const strength = MAX_CONTACT_STRENGTH * (1 - Math.max(0, lift) / MAX_CONTACT_LIFT);
    decals.push({
      x: primitive.at[0],
      z: primitive.at[2],
      halfX: extent.halfX * 1.15,
      halfZ: extent.halfZ * 1.15,
      y: surface + 0.002,
      strength,
    });
  }
  return decals;
}

/** Thin shading strips along the four inner faces of a room footprint. */
export function wallBaseDecals(footprint: readonly [number, number, number, number], wallThickness: number): ContactDecal[] {
  const [x, z, w, d] = footprint;
  const band = 0.14;
  const inset = wallThickness;
  return [
    { x: x + w / 2, z: z + inset + band / 2, halfX: w / 2 - inset, halfZ: band / 2 },
    { x: x + w / 2, z: z + d - inset - band / 2, halfX: w / 2 - inset, halfZ: band / 2 },
    { x: x + inset + band / 2, z: z + d / 2, halfX: band / 2, halfZ: d / 2 - inset },
    { x: x + w - inset - band / 2, z: z + d / 2, halfX: band / 2, halfZ: d / 2 - inset },
  ].map((strip) => ({ ...strip, y: 0.002, strength: WALL_BASE_STRENGTH }));
}
