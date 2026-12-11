// Furniture for the Living House, as data. Each entry is a primitive with a position, a size in metres,
// a material role (livingMaterials.ts) and a colour from livingPalette.ts. The 3D renderer draws these
// primitives; the tests check the placement. Coordinates: x and z are the house plan; y is height
// above the floor surface.
//
// Phase 3 scope: the living room. Other rooms get their own lists in later steps.

import { NEUTRAL, PLANT_GREEN } from "./livingPalette";
import { WALL_HEIGHT } from "./livingGeometry";
import { plantLeafLayout, type MaterialRole } from "./livingMaterials";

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
  /** Emits light (recessed strip lights). Visual only; not connected to any device. */
  glow?: boolean;
}

export type Primitive =
  | (PrimitiveBase & { shape: "box"; size: Vec3; /** Edge rounding in metres; 0 for a sharp box. */ radius: number })
  | (PrimitiveBase & { shape: "cylinder"; radius: number; height: number; /** Horizontal scale: [x, z]. Oval when unequal. */ scale: readonly [number, number] })
  | (PrimitiveBase & { shape: "sphere"; radius: number; /** Per-axis scale; flattens a sphere into a leaf. */ squash?: Vec3 })
  | (PrimitiveBase & { shape: "curtain"; width: number; height: number; folds: number; amplitude: number });

const LIVING = "lh-living";

/** A rounded box, the common primitive for upholstery and cushions. */
function rounded(id: string, at: Vec3, size: Vec3, color: string, material: MaterialRole, radius = 0.08): Primitive {
  return { id, roomId: LIVING, shape: "box", at, size, color, material, radius };
}

function sharp(id: string, at: Vec3, size: Vec3, color: string, material: MaterialRole): Primitive {
  return { id, roomId: LIVING, shape: "box", at, size, color, material, radius: 0 };
}

function cylinder(
  id: string,
  at: Vec3,
  radius: number,
  height: number,
  color: string,
  material: MaterialRole,
  scale: readonly [number, number] = [1, 1],
): Primitive {
  return { id, roomId: LIVING, shape: "cylinder", at, radius, height, color, material, scale };
}

function sphere(id: string, at: Vec3, radius: number, color: string, material: MaterialRole, squash?: Vec3): Primitive {
  return { id, roomId: LIVING, shape: "sphere", at, radius, color, material, squash };
}

const SOFA = {
  upholstery: NEUTRAL.textileGrey,
  cushion: NEUTRAL.stoneGrey,
  legs: NEUTRAL.graphite,
};

/** Plan positions [x, z] of the six sofa legs. */
const SOFA_LEG_POSITIONS: readonly (readonly [number, number])[] = [
  [3.72, 1.12],
  [4.68, 1.12],
  [3.72, 3.38],
  [4.68, 3.38],
  [3.72, 4.48],
  [4.68, 4.48],
];

/** Light silver-grey L-shaped sectional against the west wall, with a chaise toward the south wall. */
function sofa(): Primitive[] {
  return [
    rounded("sofa-base", [4.2, 0.35, 2.25], [1.1, 0.5, 2.4], SOFA.upholstery, "fabric", 0.14),
    rounded("sofa-back", [3.9, 0.7, 2.25], [0.32, 0.8, 2.4], SOFA.upholstery, "fabric", 0.12),
    rounded("sofa-arm-north", [4.2, 0.85, 1.15], [1.1, 0.3, 0.22], SOFA.upholstery, "fabric", 0.1),
    rounded("sofa-arm-south", [4.2, 0.85, 3.35], [1.1, 0.3, 0.22], SOFA.upholstery, "fabric", 0.1),
    rounded("sofa-seat-1", [4.3, 0.7, 1.7], [0.92, 0.2, 1.05], SOFA.cushion, "fabric", 0.08),
    rounded("sofa-seat-2", [4.3, 0.7, 2.85], [0.92, 0.2, 1.05], SOFA.cushion, "fabric", 0.08),
    rounded("sofa-back-cushion-1", [4.0, 1.0, 1.7], [0.2, 0.6, 1.0], SOFA.cushion, "fabric", 0.09),
    rounded("sofa-back-cushion-2", [4.0, 1.0, 2.85], [0.2, 0.6, 1.0], SOFA.cushion, "fabric", 0.09),
    rounded("sofa-chaise-base", [4.2, 0.35, 4.0], [1.1, 0.5, 1.1], SOFA.upholstery, "fabric", 0.14),
    rounded("sofa-chaise-seat", [4.3, 0.7, 4.0], [0.92, 0.2, 1.0], SOFA.cushion, "fabric", 0.08),
    // Decorative pillows resting on the seat, in front of the back cushions.
    rounded("sofa-pillow-1", [4.2, 1.0, 1.3], [0.16, 0.42, 0.42], NEUTRAL.stoneGrey, "fabric", 0.13),
    rounded("sofa-pillow-2", [4.2, 1.0, 2.25], [0.16, 0.42, 0.42], NEUTRAL.ceilingWhite, "fabric", 0.13),
    rounded("sofa-pillow-3", [4.2, 1.0, 3.2], [0.16, 0.42, 0.42], NEUTRAL.stoneGrey, "fabric", 0.13),
    ...SOFA_LEG_POSITIONS.map(([x, z], i) => cylinder(`sofa-leg-${i}`, [x, 0.06, z], 0.018, 0.12, SOFA.legs, "metal")),
  ];
}

/** Plan positions [x, z] of the four table legs. */
const TABLE_LEG_POSITIONS: readonly (readonly [number, number])[] = [
  [5.3, 2.4],
  [5.9, 2.4],
  [5.3, 2.8],
  [5.9, 2.8],
];

/** Low oval top on a thin graphite frame. */
function coffeeTable(): Primitive[] {
  return [
    cylinder("table-top", [5.6, 0.42, 2.6], 0.55, 0.035, NEUTRAL.stoneGrey, "plain", [1, 0.7]),
    cylinder("table-rim", [5.6, 0.4, 2.6], 0.56, 0.012, NEUTRAL.graphite, "metal", [1, 0.7]),
    ...TABLE_LEG_POSITIONS.map(([x, z], i) => cylinder(`table-leg-${i}`, [x, 0.2, z], 0.012, 0.4, NEUTRAL.graphite, "metal")),
  ];
}

function rug(): Primitive[] {
  return [rounded("rug", [5.8, 0.012, 2.6], [3.0, 0.024, 2.6], NEUTRAL.stoneGrey, "fabric", 0.01)];
}

function floorLamp(): Primitive[] {
  return [
    cylinder("lamp-base", [3.45, 0.01, 0.75], 0.17, 0.02, NEUTRAL.graphite, "metal"),
    cylinder("lamp-pole", [3.45, 0.74, 0.75], 0.012, 1.45, NEUTRAL.graphite, "metal"),
    sphere("lamp-shade", [3.45, 1.5, 0.75], 0.13, NEUTRAL.textileGrey, "metal"),
  ];
}

/** Plant position: beside the north glass wall, away from the eye-level camera. */
const PLANT_CENTRE = { x: 4.9, z: 0.7 } as const;
const PLANT_LEAVES = 64;
const PLANT_REACH = 0.36;

/** A tall plant in a light pot: a thin stem with leaves spiralling up it. */
function tallPlant(): Primitive[] {
  const leaves = plantLeafLayout(PLANT_LEAVES, 0.85, 2.15, PLANT_REACH).map((leaf, i) =>
    sphere(
      `plant-leaf-${i}`,
      [PLANT_CENTRE.x + leaf.reach * Math.cos(leaf.angle), leaf.height, PLANT_CENTRE.z + leaf.reach * Math.sin(leaf.angle)],
      leaf.radius,
      PLANT_GREEN,
      "plain",
      [1, 0.3, 0.55],
    ),
  );
  return [
    cylinder("plant-pot", [PLANT_CENTRE.x, 0.225, PLANT_CENTRE.z], 0.2, 0.45, NEUTRAL.wallGrey, "plain"),
    cylinder("plant-stem", [PLANT_CENTRE.x, 1.0, PLANT_CENTRE.z], 0.012, 1.5, NEUTRAL.graphite, "metal"),
    ...leaves,
  ];
}

const CURTAIN_TOP = WALL_HEIGHT - 0.06;

/** Floor-to-ceiling curtain panels on the north glass wall, with pleats that cast shade. */
function curtains(): Primitive[] {
  const panel = (id: string, centreX: number): Primitive => ({
    id,
    roomId: LIVING,
    shape: "curtain",
    at: [centreX, CURTAIN_TOP / 2, 0.24],
    width: 0.5,
    height: CURTAIN_TOP,
    folds: 4,
    amplitude: 0.07,
    color: NEUTRAL.upholsteryGrey,
    material: "fabric",
  });
  return [
    panel("curtain-west", 3.4),
    panel("curtain-east", 7.6),
    // Ceiling-mounted track above both panels.
    sharp("curtain-track", [5.5, 2.74, 0.22], [4.8, 0.03, 0.04], NEUTRAL.graphite, "metal"),
  ];
}

/** Framed monochrome print on the west wall, centred above the sofa. */
function artwork(): Primitive[] {
  return [
    // The west wall face is at x = 3.14; the frame sits just in front of it.
    sharp("art-frame", [3.19, 1.6, 2.4], [0.04, 0.95, 1.35], NEUTRAL.graphite, "metal"),
    sharp("art-canvas", [3.215, 1.6, 2.4], [0.01, 0.86, 1.26], NEUTRAL.ceilingWhite, "plain"),
  ];
}

/** Wall-mounted flat screen on the east wall (behind the eye-level camera) with a low console. */
function television(): Primitive[] {
  return [
    sharp("tv-screen", [7.9, 1.3, 3.4], [0.05, 0.8, 1.4], NEUTRAL.graphite, "plain"),
    rounded("tv-console", [7.62, 0.25, 3.4], [0.45, 0.45, 1.8], NEUTRAL.wallGrey, "plain", 0.03),
  ];
}

/** Recessed linear ceiling light, drawn as a glowing strip just under the ceiling plane. */
function ceilingLight(): Primitive[] {
  return [{ ...sharp("ceiling-strip", [5.5, WALL_HEIGHT - 0.012, 2.5], [3.8, 0.02, 0.07], NEUTRAL.ceilingWhite, "plain"), glow: true }];
}

/** Every primitive of the living room, in drawing order. */
export const LIVING_ROOM_FURNITURE: readonly Primitive[] = [
  ...rug(),
  ...sofa(),
  ...coffeeTable(),
  ...floorLamp(),
  ...tallPlant(),
  ...curtains(),
  ...artwork(),
  ...television(),
  ...ceilingLight(),
];
