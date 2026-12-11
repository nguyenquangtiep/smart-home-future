// Furniture for the living room, as data. Each entry is a furniture item: one piece of furniture made of
// primitives (livingPrimitives.ts), with a placement kind that says whether it stands on the floor, hangs on
// a wall or from the ceiling, or lies flat. The 3D renderer draws the primitives; the 2D plan draws the
// floor items' footprints; livingLayout.ts checks the placement. Coordinates: x and z are the house plan;
// y is height above the floor surface.
//
// Other rooms have their own item lists in livingInterior.ts.

import { NEUTRAL, PLANT_GREEN } from "./livingPalette";
import { WALL_HEIGHT } from "./livingGeometry";
import { plantLeafLayout } from "./livingMaterials";
import { boxAt, cylinderAt, softAt, sphereAt, type Primitive } from "./livingPrimitives";

export type { Primitive, Vec3 } from "./livingPrimitives";

/**
 * How a furniture item is fixed in the room. Only `floor` items occupy floor space: they are checked for
 * overlap, room boundaries and door clearance. `wall` and `ceiling` items hang in the air; `flat` items
 * (rugs, stair handrails, guard rails) lie on the floor or sit on an edge and are drawn without a footprint.
 */
export type Placement = "floor" | "wall" | "ceiling" | "flat";

/** One piece of furniture or fixture: its primitives form one object for the layout rules. */
export interface FurnitureItem {
  id: string;
  roomId: string;
  placement: Placement;
  primitives: readonly Primitive[];
  /**
   * Plan footprint [x, z, width, depth] when the primitives' bounding box overstates the floor area (a plant
   * whose leaves reach beyond its pot). Optional.
   */
  footprint?: readonly [number, number, number, number];
}

const LIVING = "lh-living";
const SOFA = {
  upholstery: NEUTRAL.textileGrey,
  cushion: NEUTRAL.stoneGrey,
  legs: NEUTRAL.graphite,
};
/**
 * The sofa, table, rug and TV sit 0.9 m and 0.3 m east of their first-draft positions. The sofa's back used to
 * stand on the west wall, in front of the foyer door and the dining door, and blocked both (see
 * livingLayout.test.ts).
 */
const SOFA_DX = 0.9;

/** Plan positions [x, z] of the six sofa legs. */
const SOFA_LEG_POSITIONS: readonly (readonly [number, number])[] = [
  [3.72 + SOFA_DX, 1.12],
  [4.68 + SOFA_DX, 1.12],
  [3.72 + SOFA_DX, 3.38],
  [4.68 + SOFA_DX, 3.38],
  [3.72 + SOFA_DX, 4.48],
  [4.68 + SOFA_DX, 4.48],
];

/**
 * Light silver-grey L-shaped sectional, floating 1.5 m from the west wall so both west doors stay clear, with a
 * chaise toward the south wall. Every upholstered part is a curved block: crowned seat cushions with piping, a
 * leaning back, and soft arms.
 */
function sofaParts(): Primitive[] {
  return [
    softAt(LIVING, "sofa-base", [4.2 + SOFA_DX, 0.35, 2.25], [1.1, 0.5, 2.4], SOFA.upholstery, { exponent: 0.22 }),
    softAt(LIVING, "sofa-back", [3.9 + SOFA_DX, 0.7, 2.25], [0.32, 0.8, 2.4], SOFA.upholstery, { exponent: 0.28, lean: -0.08 }),
    softAt(LIVING, "sofa-arm-north", [4.2 + SOFA_DX, 0.85, 1.15], [1.1, 0.3, 0.22], SOFA.upholstery, { exponent: 0.3, crown: 0.06 }),
    softAt(LIVING, "sofa-arm-south", [4.2 + SOFA_DX, 0.85, 3.35], [1.1, 0.3, 0.22], SOFA.upholstery, { exponent: 0.3, crown: 0.06 }),
    softAt(LIVING, "sofa-seat-1", [4.3 + SOFA_DX, 0.7, 1.7], [0.92, 0.2, 1.05], SOFA.cushion, { exponent: 0.36, crown: 0.14, piped: true }),
    softAt(LIVING, "sofa-seat-2", [4.3 + SOFA_DX, 0.7, 2.85], [0.92, 0.2, 1.05], SOFA.cushion, { exponent: 0.36, crown: 0.14, piped: true }),
    softAt(LIVING, "sofa-back-cushion-1", [4.0 + SOFA_DX, 1.0, 1.7], [0.2, 0.6, 1.0], SOFA.cushion, { exponent: 0.4, crown: 0.22, lean: -0.1 }),
    softAt(LIVING, "sofa-back-cushion-2", [4.0 + SOFA_DX, 1.0, 2.85], [0.2, 0.6, 1.0], SOFA.cushion, { exponent: 0.4, crown: 0.22, lean: -0.1 }),
    softAt(LIVING, "sofa-chaise-base", [4.2 + SOFA_DX, 0.35, 4.0], [1.1, 0.5, 1.1], SOFA.upholstery, { exponent: 0.22 }),
    softAt(LIVING, "sofa-chaise-seat", [4.3 + SOFA_DX, 0.7, 4.0], [0.92, 0.2, 1.0], SOFA.cushion, { exponent: 0.36, crown: 0.14, piped: true }),
    // Decorative pillows resting on the seat, in front of the back cushions.
    softAt(LIVING, "sofa-pillow-1", [4.2 + SOFA_DX, 1.0, 1.3], [0.16, 0.42, 0.42], NEUTRAL.stoneGrey, { exponent: 0.42, crown: 0.3 }),
    softAt(LIVING, "sofa-pillow-2", [4.2 + SOFA_DX, 1.0, 2.25], [0.16, 0.42, 0.42], NEUTRAL.ceilingWhite, { exponent: 0.42, crown: 0.3 }),
    softAt(LIVING, "sofa-pillow-3", [4.2 + SOFA_DX, 1.0, 3.2], [0.16, 0.42, 0.42], NEUTRAL.stoneGrey, { exponent: 0.42, crown: 0.3 }),
    ...SOFA_LEG_POSITIONS.map(([x, z], i) => cylinderAt(LIVING, `sofa-leg-${i}`, [x, 0.06, z], 0.018, 0.12, SOFA.legs, "metal")),
  ];
}

/** Plan positions [x, z] of the four table legs. */
const TABLE_CENTRE_X = 6.5;
const TABLE_LEG_POSITIONS: readonly (readonly [number, number])[] = [
  [TABLE_CENTRE_X - 0.3, 2.4],
  [TABLE_CENTRE_X + 0.3, 2.4],
  [TABLE_CENTRE_X - 0.3, 2.8],
  [TABLE_CENTRE_X + 0.3, 2.8],
];
/** Top surface height of the coffee table (its top centre plus half its thickness). */
const TABLE_TOP = 0.42 + 0.035 / 2;

/** Low oval top on a thin graphite frame, with two books and a vase on the top. */
function coffeeTable(): Primitive[] {
  return [
    cylinderAt(LIVING, "table-top", [TABLE_CENTRE_X, 0.42, 2.6], 0.55, 0.035, NEUTRAL.stoneGrey, "plain", { scale: [1, 0.7] }),
    cylinderAt(LIVING, "table-rim", [TABLE_CENTRE_X, 0.4, 2.6], 0.56, 0.012, NEUTRAL.graphite, "metal", { scale: [1, 0.7] }),
    ...TABLE_LEG_POSITIONS.map(([x, z], i) => cylinderAt(LIVING, `table-leg-${i}`, [x, 0.2, z], 0.012, 0.4, NEUTRAL.graphite, "metal")),
    boxAt(LIVING, "table-book-1", [TABLE_CENTRE_X - 0.18, TABLE_TOP + 0.015, 2.55], [0.22, 0.03, 0.16], NEUTRAL.graphite, "plain"),
    boxAt(LIVING, "table-book-2", [TABLE_CENTRE_X - 0.16, TABLE_TOP + 0.045, 2.56], [0.2, 0.025, 0.15], NEUTRAL.ceilingWhite, "plain"),
    cylinderAt(LIVING, "table-vase", [TABLE_CENTRE_X + 0.26, TABLE_TOP + 0.08, 2.72], 0.03, 0.16, NEUTRAL.ceilingWhite, "plain", { topRadius: 0.045 }),
  ];
}

function rug(): Primitive[] {
  return [boxAt(LIVING, "rug", [6.4, 0.012, 2.6], [3.0, 0.024, 2.6], NEUTRAL.stoneGrey, "fabric", { radius: 0.01 })];
}

/** Slim metal floor lamp with a conical shade (wider at the bottom, the way a shade hangs). */
function floorLamp(): Primitive[] {
  return [
    cylinderAt(LIVING, "lamp-base", [3.45, 0.01, 0.75], 0.17, 0.02, NEUTRAL.graphite, "metal"),
    cylinderAt(LIVING, "lamp-pole", [3.45, 0.74, 0.75], 0.012, 1.45, NEUTRAL.graphite, "metal"),
    cylinderAt(LIVING, "lamp-shade", [3.45, 1.5, 0.75], 0.14, 0.2, NEUTRAL.textileGrey, "metal", { topRadius: 0.06 }),
  ];
}

/** Plant position: beside the north glass wall, away from the eye-level camera. */
const PLANT_CENTRE = { x: 4.9, z: 0.7 } as const;
const PLANT_LEAVES = 64;
const PLANT_REACH = 0.36;
const PLANT_POT_RADIUS = 0.21;

/** A tall plant in a tapered planter: a thin stem with leaves spiralling up it. */
function tallPlant(): Primitive[] {
  const leaves = plantLeafLayout(PLANT_LEAVES, 0.85, 2.15, PLANT_REACH).map((leaf, i) =>
    sphereAt(
      LIVING,
      `plant-leaf-${i}`,
      [PLANT_CENTRE.x + leaf.reach * Math.cos(leaf.angle), leaf.height, PLANT_CENTRE.z + leaf.reach * Math.sin(leaf.angle)],
      leaf.radius,
      PLANT_GREEN,
      "plain",
      [1, 0.3, 0.55],
    ),
  );
  return [
    // Planter: narrower at the base, wider at the rim.
    cylinderAt(LIVING, "plant-pot", [PLANT_CENTRE.x, 0.225, PLANT_CENTRE.z], 0.17, 0.45, NEUTRAL.wallGrey, "plain", { topRadius: PLANT_POT_RADIUS }),
    cylinderAt(LIVING, "plant-stem", [PLANT_CENTRE.x, 1.0, PLANT_CENTRE.z], 0.012, 1.5, NEUTRAL.graphite, "metal"),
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
    boxAt(LIVING, "curtain-track", [5.5, 2.74, 0.22], [4.8, 0.03, 0.04], NEUTRAL.graphite, "metal"),
  ];
}

/** Framed monochrome print on the west wall, centred above the sofa. */
function artwork(): Primitive[] {
  return [
    // The west wall face is at x = 3.14; the frame sits just in front of it.
    boxAt(LIVING, "art-frame", [3.19, 1.6, 2.4], [0.04, 0.95, 1.35], NEUTRAL.graphite, "metal"),
    boxAt(LIVING, "art-canvas", [3.215, 1.6, 2.4], [0.01, 0.86, 1.26], NEUTRAL.ceilingWhite, "plain", { texture: "artwork" }),
  ];
}

/** Wall-mounted flat screen on the east wall with a low console. The screen sits above the console. */
const TV_Z = 3.6;
function television(): Primitive[] {
  return [
    boxAt(LIVING, "tv-screen", [7.83, 1.3, TV_Z], [0.05, 0.8, 1.4], NEUTRAL.graphite, "plain"),
    boxAt(LIVING, "tv-console", [7.55, 0.25, TV_Z], [0.45, 0.45, 1.8], NEUTRAL.wallGrey, "plain", { radius: 0.03 }),
  ];
}

/** Recessed linear ceiling light, drawn as a glowing strip just under the ceiling plane. */
function ceilingLight(): Primitive[] {
  return [boxAt(LIVING, "ceiling-strip", [5.5, WALL_HEIGHT - 0.012, 2.5], [3.8, 0.02, 0.07], NEUTRAL.ceilingWhite, "plain", { glow: true })];
}

/** Wall-mounted air conditioner on the east wall, above the television console. Visual only. */
function airConditioner(): Primitive[] {
  return [boxAt(LIVING, "ac-body", [7.74, 2.42, 4.45], [0.22, 0.26, 0.9], NEUTRAL.ceilingWhite, "plain", { radius: 0.03 })];
}

/** The living room's items, in drawing order. */
export const LIVING_ROOM_ITEMS: readonly FurnitureItem[] = [
  { id: "rug", roomId: LIVING, placement: "flat", primitives: rug() },
  { id: "sofa", roomId: LIVING, placement: "floor", primitives: sofaParts() },
  { id: "coffee-table", roomId: LIVING, placement: "floor", primitives: coffeeTable() },
  { id: "floor-lamp", roomId: LIVING, placement: "floor", primitives: floorLamp() },
  {
    id: "plant",
    roomId: LIVING,
    placement: "floor",
    primitives: tallPlant(),
    footprint: [PLANT_CENTRE.x - PLANT_POT_RADIUS, PLANT_CENTRE.z - PLANT_POT_RADIUS, 2 * PLANT_POT_RADIUS, 2 * PLANT_POT_RADIUS],
  },
  { id: "curtains", roomId: LIVING, placement: "wall", primitives: curtains() },
  { id: "artwork", roomId: LIVING, placement: "wall", primitives: artwork() },
  { id: "television", roomId: LIVING, placement: "floor", primitives: television() },
  { id: "air-conditioner", roomId: LIVING, placement: "wall", primitives: airConditioner() },
  { id: "ceiling-light", roomId: LIVING, placement: "ceiling", primitives: ceilingLight() },
];

/** Every primitive of the living room, in drawing order. */
export const LIVING_ROOM_FURNITURE: readonly Primitive[] = LIVING_ROOM_ITEMS.flatMap((item) => item.primitives);
