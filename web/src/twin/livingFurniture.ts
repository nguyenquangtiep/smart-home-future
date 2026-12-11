// Furniture for the Living House, as data. Each entry is a primitive with a position and size in metres,
// placed inside a room of the canonical house model (houseModel.ts). The 3D renderer draws these
// primitives; the tests check the placement. Colours come from livingPalette.ts only.
//
// Coordinates: x and z are the house plan (metres); y is height above the floor surface.
// Phase 3 scope: the living room. Other rooms get their own lists in later steps.

import { NEUTRAL, PLANT_GREEN } from "./livingPalette";
import { WALL_HEIGHT } from "./livingGeometry";

export type Vec3 = readonly [number, number, number];

interface PrimitiveBase {
  id: string;
  roomId: string;
  at: Vec3;
  color: string;
}

export type Primitive =
  | (PrimitiveBase & { shape: "box"; size: Vec3; /** Edge rounding in metres; 0 for a sharp box. */ radius: number })
  | (PrimitiveBase & { shape: "cylinder"; radius: number; height: number; /** Horizontal scale: [x, z]. Oval when unequal. */ scale: readonly [number, number] })
  | (PrimitiveBase & { shape: "sphere"; radius: number });

const LIVING = "lh-living";

/** A rounded box, the common primitive for upholstery and cushions. */
function rounded(id: string, at: Vec3, size: Vec3, color: string, radius = 0.08): Primitive {
  return { id, roomId: LIVING, shape: "box", at, size, color, radius };
}

function sharp(id: string, at: Vec3, size: Vec3, color: string): Primitive {
  return { id, roomId: LIVING, shape: "box", at, size, color, radius: 0 };
}

function cylinder(id: string, at: Vec3, radius: number, height: number, color: string, scale: readonly [number, number] = [1, 1]): Primitive {
  return { id, roomId: LIVING, shape: "cylinder", at, radius, height, color, scale };
}

function sphere(id: string, at: Vec3, radius: number, color: string): Primitive {
  return { id, roomId: LIVING, shape: "sphere", at, radius, color };
}

/** Light silver-grey L-shaped sectional: main run along z, chaise toward the south wall. */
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

function sofa(): Primitive[] {
  return [
    // Main base, back and arms (x 3.65-4.75, z 1.05-3.45).
    rounded("sofa-base", [4.2, 0.35, 2.25], [1.1, 0.5, 2.4], SOFA.upholstery, 0.14),
    rounded("sofa-back", [3.9, 0.7, 2.25], [0.32, 0.8, 2.4], SOFA.upholstery, 0.12),
    rounded("sofa-arm-north", [4.2, 0.85, 1.15], [1.1, 0.3, 0.22], SOFA.upholstery, 0.1),
    rounded("sofa-arm-south", [4.2, 0.85, 3.35], [1.1, 0.3, 0.22], SOFA.upholstery, 0.1),
    // Seat cushions and back cushions are separate rounded pieces.
    rounded("sofa-seat-1", [4.3, 0.7, 1.7], [0.92, 0.2, 1.05], SOFA.cushion, 0.08),
    rounded("sofa-seat-2", [4.3, 0.7, 2.85], [0.92, 0.2, 1.05], SOFA.cushion, 0.08),
    rounded("sofa-back-cushion-1", [4.0, 1.0, 1.7], [0.2, 0.6, 1.0], SOFA.cushion, 0.09),
    rounded("sofa-back-cushion-2", [4.0, 1.0, 2.85], [0.2, 0.6, 1.0], SOFA.cushion, 0.09),
    // Chaise along the south end.
    rounded("sofa-chaise-base", [4.2, 0.35, 4.0], [1.1, 0.5, 1.1], SOFA.upholstery, 0.14),
    rounded("sofa-chaise-seat", [4.3, 0.7, 4.0], [0.92, 0.2, 1.0], SOFA.cushion, 0.08),
    // Slim metal legs under the base.
    ...SOFA_LEG_POSITIONS.map(([x, z], i) => cylinder(`sofa-leg-${i}`, [x, 0.06, z], 0.018, 0.12, SOFA.legs)),
  ];
}

/** Plan positions [x, z] of the four table legs. */
const TABLE_LEG_POSITIONS: readonly (readonly [number, number])[] = [
  [5.3, 2.4],
  [5.9, 2.4],
  [5.3, 2.8],
  [5.9, 2.8],
];

function coffeeTable(): Primitive[] {
  // Low oval top on a thin graphite frame.
  const top: Primitive = cylinder("table-top", [5.6, 0.42, 2.6], 0.55, 0.035, NEUTRAL.stoneGrey, [1, 0.7]);
  const legs = TABLE_LEG_POSITIONS.map(([x, z], i) => cylinder(`table-leg-${i}`, [x, 0.2, z], 0.012, 0.4, NEUTRAL.graphite));
  return [top, ...legs];
}

function rug(): Primitive[] {
  return [sharp("rug", [5.8, 0.01, 2.6], [3.0, 0.02, 2.6], NEUTRAL.stoneGrey)];
}

function floorLamp(): Primitive[] {
  return [
    cylinder("lamp-base", [3.45, 0.01, 0.75], 0.17, 0.02, NEUTRAL.graphite),
    cylinder("lamp-pole", [3.45, 0.74, 0.75], 0.012, 1.45, NEUTRAL.graphite),
    sphere("lamp-shade", [3.45, 1.5, 0.75], 0.13, NEUTRAL.textileGrey),
  ];
}

function tallPlant(): Primitive[] {
  const leaves: [number, number, number, number][] = [
    [7.45, 1.5, 1.2, 0.16],
    [7.3, 1.25, 1.12, 0.14],
    [7.6, 1.2, 1.28, 0.14],
    [7.4, 1.85, 1.3, 0.13],
    [7.5, 1.95, 1.05, 0.12],
  ];
  return [
    cylinder("plant-pot", [7.45, 0.225, 1.2], 0.2, 0.45, NEUTRAL.wallGrey),
    cylinder("plant-stem", [7.45, 1.0, 1.2], 0.012, 1.5, NEUTRAL.graphite),
    ...leaves.map(([x, y, z, r], i) => sphere(`plant-leaf-${i}`, [x, y, z], r, PLANT_GREEN)),
  ];
}

/** Floor-to-ceiling curtain panel made of folds, on the north glass wall. */
function curtainPanel(id: string, fromX: number, toX: number): Primitive[] {
  const folds = 4;
  const step = (toX - fromX) / folds;
  const height = WALL_HEIGHT - 0.02;
  return Array.from({ length: folds }, (_, i) =>
    rounded(`${id}-fold-${i}`, [fromX + step * (i + 0.5), height / 2, 0.22], [step * 0.9, height, 0.14], NEUTRAL.upholsteryGrey, 0.04),
  );
}

function curtains(): Primitive[] {
  return [
    ...curtainPanel("curtain-west", 3.15, 3.6),
    ...curtainPanel("curtain-east", 7.4, 7.85),
    // Ceiling-mounted track above both panels.
    sharp("curtain-track", [5.5, 2.74, 0.22], [4.8, 0.03, 0.04], NEUTRAL.graphite),
  ];
}

function artwork(): Primitive[] {
  // Framed monochrome print on the west wall, above the sofa.
  return [
    sharp("art-frame", [3.12, 1.6, 2.4], [0.03, 0.95, 1.35], NEUTRAL.graphite),
    sharp("art-canvas", [3.14, 1.6, 2.4], [0.01, 0.86, 1.26], NEUTRAL.ceilingWhite),
  ];
}

function television(): Primitive[] {
  // Wall-mounted flat screen on the east wall, outside the reference camera framing,
  // with a low console below it.
  return [
    sharp("tv-screen", [7.9, 1.3, 3.4], [0.05, 0.8, 1.4], NEUTRAL.graphite),
    rounded("tv-console", [7.62, 0.25, 3.4], [0.45, 0.45, 1.8], NEUTRAL.wallGrey, 0.03),
  ];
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
];

