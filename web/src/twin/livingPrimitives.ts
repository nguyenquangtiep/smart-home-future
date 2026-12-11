// Primitive types and builders shared by every room's furniture list. A primitive is one drawable part
// (a box, a cylinder, a curved upholstery block, a sphere or a curtain) with a position, a size in metres,
// a material role (livingMaterials.ts) and a colour from livingPalette.ts. Builders take the room id, so
// the same helpers serve the living room and the other rooms. Coordinates: x and z are the house plan; y
// is height above the floor surface of the primitive's floor.

import type { MaterialRole } from "./livingMaterials";
// Type-only: the curtain module builds these primitives, so the cycle exists only at compile time.
import type { CurtainPanelSource } from "./livingCurtains";

export type Vec3 = readonly [number, number, number];

interface PrimitiveBase {
  id: string;
  roomId: string;
  /** Centre of the primitive (metres). */
  at: Vec3;
  color: string;
  material: MaterialRole;
  /** Rotation around the vertical axis, in radians. Optional. */
  rotationY?: number;
  /** Emits light (strip lights, lamps). Visual only; not connected to any device. */
  glow?: boolean;
  /**
   * A glass screen that is not drawn while its own room is inspected. A shower screen is 1.9 m tall and fills the
   * eye-level frame of a 3 m bathroom. This is a view setting: the screen stays in the house model and in the 2D plan.
   */
  inspectionHidden?: boolean;
}

export type Primitive =
  | (PrimitiveBase & {
      shape: "box";
      size: Vec3;
      /** Edge rounding in metres; 0 for a sharp box. */
      radius: number;
      /** Paints the procedural artwork onto the front face. */
      texture?: "artwork";
    })
  | (PrimitiveBase & {
      shape: "cylinder";
      radius: number;
      height: number;
      /** Horizontal scale: [x, z]. Oval when unequal. */
      scale: readonly [number, number];
      /** Radius at the top, when it differs from the bottom (a tapered pot or lamp shade). */
      topRadius?: number;
    })
  | (PrimitiveBase & { shape: "sphere"; radius: number; /** Per-axis scale; flattens a sphere into a leaf. */ squash?: Vec3 })
  | (PrimitiveBase & {
      shape: "soft";
      /** Half extents in metres. */
      halfSize: Vec3;
      /** Edge squareness (see livingShapes.ts). */
      exponent: number;
      /** Top-face bulge; cushions are crowned. */
      crown: number;
      /** Backrest lean; negative leans toward -x. */
      lean: number;
      /** Adds a piping seam around the equator. */
      piped: boolean;
    })
  | CurtainPrimitive;

/** A curtain panel. `curtain` names its window, so the panel can be redrawn at another closure. */
export type CurtainPrimitive = PrimitiveBase & {
  shape: "curtain";
  width: number;
  height: number;
  folds: number;
  amplitude: number;
  curtain: CurtainPanelSource;
};

export interface BoxOptions {
  radius?: number;
  texture?: "artwork";
  rotationY?: number;
  glow?: boolean;
  inspectionHidden?: boolean;
}

/** A box with sharp edges unless `radius` says otherwise. */
export function boxAt(roomId: string, id: string, at: Vec3, size: Vec3, color: string, material: MaterialRole, options: BoxOptions = {}): Primitive {
  return {
    id,
    roomId,
    shape: "box",
    at,
    size,
    color,
    material,
    radius: options.radius ?? 0,
    ...(options.texture ? { texture: options.texture } : {}),
    ...(options.rotationY !== undefined ? { rotationY: options.rotationY } : {}),
    ...(options.glow ? { glow: true } : {}),
    ...(options.inspectionHidden ? { inspectionHidden: true } : {}),
  };
}

export interface SoftOptions {
  material?: MaterialRole;
  exponent?: number;
  crown?: number;
  lean?: number;
  piped?: boolean;
  rotationY?: number;
}

/**
 * A curved upholstery block. `size` is the full size in metres; the renderer uses half of it. Exponent and
 * crown default to a firm, slightly domed block.
 */
export function softAt(roomId: string, id: string, at: Vec3, size: Vec3, color: string, options: SoftOptions = {}): Primitive {
  return {
    id,
    roomId,
    shape: "soft",
    at,
    halfSize: [size[0] / 2, size[1] / 2, size[2] / 2],
    color,
    material: options.material ?? "fabric",
    exponent: options.exponent ?? 0.3,
    crown: options.crown ?? 0,
    lean: options.lean ?? 0,
    piped: options.piped ?? false,
    ...(options.rotationY !== undefined ? { rotationY: options.rotationY } : {}),
  };
}

export interface CylinderOptions {
  scale?: readonly [number, number];
  topRadius?: number;
  rotationY?: number;
  glow?: boolean;
}

export function cylinderAt(
  roomId: string,
  id: string,
  at: Vec3,
  radius: number,
  height: number,
  color: string,
  material: MaterialRole,
  options: CylinderOptions = {},
): Primitive {
  return {
    id,
    roomId,
    shape: "cylinder",
    at,
    radius,
    height,
    color,
    material,
    scale: options.scale ?? [1, 1],
    ...(options.topRadius !== undefined ? { topRadius: options.topRadius } : {}),
    ...(options.rotationY !== undefined ? { rotationY: options.rotationY } : {}),
    ...(options.glow ? { glow: true } : {}),
  };
}

export function sphereAt(roomId: string, id: string, at: Vec3, radius: number, color: string, material: MaterialRole, squash?: Vec3): Primitive {
  return { id, roomId, shape: "sphere", at, radius, color, material, squash };
}
