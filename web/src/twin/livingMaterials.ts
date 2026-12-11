// Material roles and pure geometry helpers for the Living House. Nothing here touches WebGL, so the
// rules can be tested in Vitest. The renderer (LivingFurniture3D.tsx, LivingHouse3D.tsx) maps roles
// to three.js materials and textures.

/** What a surface is made of. Each role maps to one set of PBR values below. */
export type MaterialRole = "fabric" | "wood" | "metal" | "plain" | "glass";

export interface MaterialSpec {
  /** 0 = mirror, 1 = fully matte. */
  roughness: number;
  /** 0 = dielectric (paint, fabric), 1 = bare metal. */
  metalness: number;
  /** Opacity for transparent roles; 1 for opaque ones. */
  opacity: number;
}

/**
 * PBR values per role. Fabric is matte with no metal reflection; metal keeps a moderate metalness so it
 * reads as graphite without turning black when there is no environment map to reflect.
 */
export const MATERIAL_SPECS: Readonly<Record<MaterialRole, MaterialSpec>> = {
  fabric: { roughness: 0.92, metalness: 0, opacity: 1 },
  wood: { roughness: 0.6, metalness: 0, opacity: 1 },
  metal: { roughness: 0.34, metalness: 0.45, opacity: 1 },
  plain: { roughness: 0.85, metalness: 0, opacity: 1 },
  glass: { roughness: 0.06, metalness: 0, opacity: 0.32 },
};

/**
 * Vertical offsets (metres, toward the room) of a curtain panel across its width, for `folds` pleats.
 * Each pleat is a smooth bump from 0 to `amplitude`, so the panel has visible folds and no flat plane.
 * The profile is evaluated at `samples` evenly spaced points from the left edge to the right edge.
 */
export function curtainFoldProfile(folds: number, amplitude: number, samples: number): number[] {
  return Array.from({ length: samples }, (_, i) => {
    const t = samples === 1 ? 0 : i / (samples - 1);
    return (amplitude * (1 - Math.cos(2 * Math.PI * folds * t))) / 2;
  });
}

export interface LeafPlacement {
  /** Angle around the stem, in radians. */
  angle: number;
  /** Height of the leaf cluster above the pot rim, in metres. */
  height: number;
  /** Distance from the stem, in metres. */
  reach: number;
  /** Leaf radius, in metres. */
  radius: number;
}

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));

/**
 * Deterministic foliage layout for a tall plant: leaves spiral up the stem with the golden angle so
 * they spread evenly with no two on the same bearing. Heights run from `baseHeight` to `topHeight`.
 */
export function plantLeafLayout(count: number, baseHeight: number, topHeight: number, maxReach: number): LeafPlacement[] {
  return Array.from({ length: count }, (_, i) => {
    const t = count === 1 ? 1 : i / (count - 1);
    const reachShape = Math.sin(Math.PI * Math.min(1, t * 0.9 + 0.1));
    return {
      angle: i * GOLDEN_ANGLE,
      height: baseHeight + (topHeight - baseHeight) * t,
      reach: maxReach * (0.25 + 0.75 * reachShape),
      radius: 0.075 + 0.035 * (1 - t),
    };
  });
}
