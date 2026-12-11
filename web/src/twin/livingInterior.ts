// Furniture for the rooms other than the living room, as data. Positions come from the canonical house in
// houseModel.ts and the openings produced by livingGeometry.ts; livingLayout.test.ts checks every item against
// the walls, the doors and the stairwells. The style is the Soft Monochrome palette: pale walls, silver-grey
// textiles, graphite metal, ash wood and a few olive plants.
//
// Helpers take a direction `dir` (a unit vector in plan coordinates) for the front or head of a piece, so
// beds and chairs are built from the same local parts whichever way they face.

import { GLASS_COLOR, NEUTRAL, PLANT_GREEN, WOOD_FLOOR } from "./livingPalette";
import { boxAt, cylinderAt, softAt, sphereAt, type Primitive } from "./livingPrimitives";
import type { FurnitureItem } from "./livingFurniture";
import { CURTAIN_HEIGHT, curtainSet } from "./livingCurtains";

type Dir = readonly [number, number];
type Plan = readonly [number, number];

const EAST: Dir = [1, 0];
const WEST: Dir = [-1, 0];
const NORTH: Dir = [0, -1];
const SOUTH: Dir = [0, 1];

/** Size for a part that is `along` long in the direction `dir` and `across` wide, `height` tall. */
function sized(dir: Dir, along: number, across: number, height: number): [number, number, number] {
  return dir[0] === 0 ? [across, height, along] : [along, height, across];
}

/** Plan point `u` metres along `dir` and `v` metres across it, from the centre `c`. */
function offset(c: Plan, dir: Dir, u: number, v: number): Plan {
  return [c[0] + u * dir[0] - v * dir[1], c[1] + u * dir[1] + v * dir[0]];
}

/** Upholstered or wooden bed: frame, mattress, duvet, two pillows and a headboard. `dir` points at the head. */
function bed(roomId: string, id: string, c: Plan, dir: Dir, length: number, width: number, upholstered: boolean): Primitive[] {
  const head = length / 2;
  const frame = offset(c, dir, 0, 0);
  const pillowAt = (v: number): Plan => offset(c, dir, head - 0.32, v);
  return [
    boxAt(roomId, `${id}-frame`, [frame[0], 0.2, frame[1]], sized(dir, length, width, 0.4), NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
    softAt(roomId, `${id}-mattress`, [frame[0], 0.5, frame[1]], sized(dir, length - 0.08, width - 0.06, 0.2), NEUTRAL.ceilingWhite, { exponent: 0.2, crown: 0.06 }),
    softAt(roomId, `${id}-duvet`, [offset(c, dir, -length * 0.14, 0)[0], 0.66, offset(c, dir, -length * 0.14, 0)[1]], sized(dir, length * 0.62, width - 0.02, 0.12), NEUTRAL.stoneGrey, { exponent: 0.26, crown: 0.1 }),
    softAt(roomId, `${id}-pillow-1`, [pillowAt(-width / 4)[0], 0.76, pillowAt(-width / 4)[1]], sized(dir, 0.5, 0.34, 0.14), NEUTRAL.ceilingWhite, { exponent: 0.42, crown: 0.3 }),
    softAt(roomId, `${id}-pillow-2`, [pillowAt(width / 4)[0], 0.76, pillowAt(width / 4)[1]], sized(dir, 0.5, 0.34, 0.14), NEUTRAL.stoneGrey, { exponent: 0.42, crown: 0.3 }),
    upholstered
      ? softAt(roomId, `${id}-headboard`, [offset(c, dir, head - 0.05, 0)[0], 0.55, offset(c, dir, head - 0.05, 0)[1]], sized(dir, 0.1, width, 1.0), NEUTRAL.textileGrey, { exponent: 0.3, crown: 0.08 })
      : boxAt(roomId, `${id}-headboard`, [offset(c, dir, head - 0.05, 0)[0], 0.5, offset(c, dir, head - 0.05, 0)[1]], sized(dir, 0.06, width, 1.0), NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
  ];
}

/** A chair with a seat, a back and four legs. `facing` is the way the sitter looks. */
function chair(roomId: string, id: string, c: Plan, facing: Dir): Primitive[] {
  const backAt = offset(c, facing, -0.23, 0);
  return [
    softAt(roomId, `${id}-seat`, [c[0], 0.45, c[1]], sized(facing, 0.46, 0.46, 0.1), NEUTRAL.textileGrey, { exponent: 0.3, crown: 0.06 }),
    softAt(roomId, `${id}-back`, [backAt[0], 0.72, backAt[1]], sized(facing, 0.06, 0.46, 0.46), NEUTRAL.textileGrey, { exponent: 0.3, crown: 0.06 }),
    ...[-0.18, 0.18].flatMap((u) =>
      [-0.18, 0.18].map((v, k) => {
        const p = offset(c, facing, u, v);
        return cylinderAt(roomId, `${id}-leg-${u < 0 ? "a" : "b"}${k}`, [p[0], 0.21, p[1]], 0.012, 0.42, NEUTRAL.graphite, "metal");
      }),
    ),
  ];
}

/** A low planter with a cluster of olive leaves. The leaves use the `shrub` prefix, so no GLB replaces them. */
function planter(roomId: string, id: string, c: Plan, radius: number, height: number, leaves: number): Primitive[] {
  const cluster = Array.from({ length: leaves }, (_, i) => {
    const angle = (i / leaves) * Math.PI * 2;
    const r = radius * 0.55;
    return sphereAt(roomId, `${id}-shrub-${i}`, [c[0] + r * Math.cos(angle), height + 0.22 + (i % 3) * 0.1, c[1] + r * Math.sin(angle)], radius * 0.5, PLANT_GREEN, "plain");
  });
  return [cylinderAt(roomId, `${id}-pot`, [c[0], height / 2, c[1]], radius, height, NEUTRAL.wallGrey, "plain", { topRadius: radius * 1.08 }), ...cluster];
}

/** A ceiling strip light: visual only, not connected to any device. */
function ceilingStrip(roomId: string, id: string, c: Plan, length: number): Primitive[] {
  return [boxAt(roomId, id, [c[0], 2.788, c[1]], [length, 0.02, 0.07], NEUTRAL.ceilingWhite, "plain", { glow: true })];
}

// ---------------------------------------------------------------------------------------------------------------
// Ground floor
// ---------------------------------------------------------------------------------------------------------------

/**
 * Slim entrance bench: an ash-wood top with a fabric seat cushion on four graphite legs. `c` is the centre, `dir`
 * runs along the bench, and `depth` is its width across.
 */
function bench(roomId: string, id: string, c: Plan, dir: Dir, length: number, depth: number): Primitive[] {
  const legs = [-length / 2 + 0.06, length / 2 - 0.06].flatMap((u) =>
    [-depth / 2 + 0.05, depth / 2 - 0.05].map((v, k) => {
      const p = offset(c, dir, u, v);
      return cylinderAt(roomId, `${id}-leg-${u < 0 ? "a" : "b"}${k}`, [p[0], 0.2, p[1]], 0.018, 0.4, NEUTRAL.graphite, "metal");
    }),
  );
  const top = offset(c, dir, 0, 0);
  return [
    boxAt(roomId, `${id}-top`, [top[0], 0.41, top[1]], sized(dir, length, depth, 0.04), WOOD_FLOOR, "wood"),
    softAt(roomId, `${id}-cushion`, [top[0], 0.46, top[1]], sized(dir, length - 0.1, depth - 0.06, 0.08), NEUTRAL.textileGrey, { exponent: 0.3, crown: 0.05 }),
    ...legs,
  ];
}

/**
 * Open wall shelving: a back panel, two uprights, four shelves, and a few books and a vase on the shelves. `dir`
 * points out from the wall into the room, so `depth` runs across the room and `length` runs along the wall.
 */
function shelving(roomId: string, id: string, c: Plan, dir: Dir, length: number, depth: number, height: number): Primitive[] {
  const at = (u: number, v: number, y: number): [number, number, number] => {
    const p = offset(c, dir, u, v);
    return [p[0], y, p[1]];
  };
  const shelfHeights = [0.02, 0.6, 1.2, height - 0.02];
  return [
    boxAt(roomId, `${id}-back`, at(-depth / 2 + 0.01, 0, height / 2), sized(dir, 0.02, length, height), NEUTRAL.ceilingWhite, "plain"),
    ...[-length / 2 + 0.01, length / 2 - 0.01].map((v, k) => boxAt(roomId, `${id}-upright-${k}`, at(0, v, height / 2), sized(dir, depth, 0.02, height), NEUTRAL.wallGrey, "plain")),
    ...shelfHeights.map((y, k) => boxAt(roomId, `${id}-shelf-${k}`, at(0, 0, y), sized(dir, depth, length - 0.04, 0.02), NEUTRAL.wallGrey, "plain")),
    boxAt(roomId, `${id}-book-tall`, at(0.02, -0.3, 0.73), sized(dir, 0.22, 0.05, 0.24), NEUTRAL.stoneGrey, "fabric"),
    boxAt(roomId, `${id}-book-slim`, at(-0.02, -0.25, 0.72), sized(dir, 0.2, 0.04, 0.22), NEUTRAL.graphite, "plain"),
    cylinderAt(roomId, `${id}-vase`, at(0, 0.3, 1.3), 0.05, 0.18, NEUTRAL.ceilingWhite, "plain"),
  ];
}

const FOYER = "lh-foyer";
const foyerItems: FurnitureItem[] = [
  { id: "foyer-shoe-cabinet", roomId: FOYER, placement: "floor", primitives: [boxAt(FOYER, "foyer-shoe-cabinet-body", [1.9, 0.3, 0.32], [1.4, 0.6, 0.36], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  {
    id: "foyer-coat-rack",
    roomId: FOYER,
    placement: "floor",
    primitives: [
      cylinderAt(FOYER, "foyer-coat-base", [0.45, 0.01, 0.45], 0.2, 0.02, NEUTRAL.graphite, "metal"),
      cylinderAt(FOYER, "foyer-coat-pole", [0.45, 0.9, 0.45], 0.012, 1.8, NEUTRAL.graphite, "metal"),
      softAt(FOYER, "foyer-coat", [0.45, 1.15, 0.47], [0.36, 0.8, 0.16], NEUTRAL.textileGrey, { exponent: 0.3, crown: 0.04 }),
    ],
  },
  {
    id: "foyer-planter",
    roomId: FOYER,
    placement: "floor",
    primitives: planter(FOYER, "foyer-planter", [2.5, 2.5], 0.18, 0.5, 9),
    footprint: [2.3, 2.3, 0.4, 0.4],
  },
  { id: "foyer-mirror", roomId: FOYER, placement: "wall", primitives: [boxAt(FOYER, "foyer-mirror-frame", [2.9, 1.5, 0.5], [0.02, 0.98, 0.66], NEUTRAL.graphite, "metal"), boxAt(FOYER, "foyer-mirror-glass", [2.88, 1.5, 0.5], [0.02, 0.9, 0.58], GLASS_COLOR, "glass")] },
  { id: "foyer-ceiling", roomId: FOYER, placement: "ceiling", primitives: ceilingStrip(FOYER, "foyer-ceiling-strip", [1.5, 1.5], 1.2) },
  // Bench in front of the shoe cabinet, clear of the west and east door zones (x < 0.87 and x > 2.13 at z 0.95+).
  { id: "foyer-bench", roomId: FOYER, placement: "floor", primitives: bench(FOYER, "foyer-bench", [1.9, 0.74], EAST, 1.0, 0.38) },
];

const KITCHEN = "lh-kitchen";
const kitchenItems: FurnitureItem[] = [
  {
    id: "kitchen-run",
    roomId: KITCHEN,
    placement: "floor",
    primitives: [
      boxAt(KITCHEN, "kitchen-base", [9.65, 0.43, 0.44], [2.9, 0.86, 0.6], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      boxAt(KITCHEN, "kitchen-counter", [9.65, 0.88, 0.46], [2.94, 0.04, 0.64], NEUTRAL.stoneGrey, "plain", { radius: 0.01 }),
      boxAt(KITCHEN, "kitchen-sink", [8.95, 0.91, 0.46], [0.5, 0.02, 0.36], NEUTRAL.graphite, "metal"),
      cylinderAt(KITCHEN, "kitchen-faucet", [8.95, 1.05, 0.2], 0.015, 0.3, NEUTRAL.graphite, "metal"),
      boxAt(KITCHEN, "kitchen-cooktop", [9.8, 0.91, 0.46], [0.6, 0.01, 0.5], NEUTRAL.graphite, "plain"),
      boxAt(KITCHEN, "kitchen-oven-front", [10.55, 0.44, 0.755], [0.56, 0.5, 0.02], NEUTRAL.graphite, "metal"),
    ],
  },
  { id: "kitchen-fridge", roomId: KITCHEN, placement: "floor", primitives: [boxAt(KITCHEN, "kitchen-fridge-body", [11.5, 0.95, 0.45], [0.6, 1.9, 0.62], NEUTRAL.ceilingWhite, "plain", { radius: 0.03 })] },
  { id: "kitchen-hood", roomId: KITCHEN, placement: "wall", primitives: [boxAt(KITCHEN, "kitchen-hood-body", [9.8, 2.25, 0.3], [0.7, 0.14, 0.5], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  {
    id: "kitchen-wall-cabinet",
    roomId: KITCHEN,
    placement: "wall",
    primitives: [
      boxAt(KITCHEN, "kitchen-wall-cabinet-body", [8.55, 1.75, 0.3], [0.7, 0.4, 0.34], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      boxAt(KITCHEN, "kitchen-underglow", [8.55, 1.53, 0.3], [0.66, 0.01, 0.3], NEUTRAL.ceilingWhite, "plain", { glow: true }),
    ],
  },
  { id: "kitchen-ceiling", roomId: KITCHEN, placement: "ceiling", primitives: ceilingStrip(KITCHEN, "kitchen-ceiling-strip", [9.8, 2.0], 2.2) },
];

const DINING = "lh-dining";
const diningItems: FurnitureItem[] = [
  {
    id: "dining-table",
    roomId: DINING,
    placement: "floor",
    primitives: [
      cylinderAt(DINING, "dining-table-base", [1.3, 0.01, 5.2], 0.3, 0.02, NEUTRAL.graphite, "metal"),
      cylinderAt(DINING, "dining-table-pedestal", [1.3, 0.37, 5.2], 0.07, 0.7, NEUTRAL.graphite, "metal"),
      cylinderAt(DINING, "dining-table-top", [1.3, 0.73, 5.2], 0.6, 0.04, WOOD_FLOOR, "wood", { scale: [1, 0.7] }),
    ],
  },
  { id: "dining-chair-north", roomId: DINING, placement: "floor", primitives: chair(DINING, "dining-chair-north", [1.3, 4.25], SOUTH) },
  { id: "dining-chair-south", roomId: DINING, placement: "floor", primitives: chair(DINING, "dining-chair-south", [1.3, 6.15], NORTH) },
  { id: "dining-chair-west", roomId: DINING, placement: "floor", primitives: chair(DINING, "dining-chair-west", [0.45, 5.2], EAST) },
  { id: "dining-chair-east", roomId: DINING, placement: "floor", primitives: chair(DINING, "dining-chair-east", [2.15, 5.2], WEST) },
  {
    id: "dining-pendant",
    roomId: DINING,
    placement: "ceiling",
    primitives: [
      cylinderAt(DINING, "dining-pendant-cord", [1.3, 2.37, 5.2], 0.006, 0.85, NEUTRAL.graphite, "metal"),
      cylinderAt(DINING, "dining-pendant-shade", [1.3, 1.85, 5.2], 0.22, 0.2, NEUTRAL.graphite, "metal", { topRadius: 0.12, glow: true }),
    ],
  },
  { id: "dining-sideboard", roomId: DINING, placement: "floor", primitives: [boxAt(DINING, "dining-sideboard-body", [0.34, 0.4, 3.5], [0.4, 0.8, 0.6], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  { id: "dining-planter", roomId: DINING, placement: "floor", primitives: planter(DINING, "dining-planter", [0.35, 6.55], 0.15, 0.4, 6), footprint: [0.2, 6.4, 0.3, 0.3] },
];

const GUEST = "lh-guest";
const guestItems: FurnitureItem[] = [
  { id: "guest-bed", roomId: GUEST, placement: "floor", primitives: bed(GUEST, "guest-bed", [10.8, 6.0], EAST, 2.0, 1.6, false) },
  {
    id: "guest-nightstand",
    roomId: GUEST,
    placement: "floor",
    primitives: [
      boxAt(GUEST, "guest-nightstand-body", [9.3, 0.25, 5.1], [0.4, 0.5, 0.4], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(GUEST, "guest-bedside-lamp", [9.3, 0.62, 5.1], 0.07, 0.24, NEUTRAL.textileGrey, "plain"),
    ],
  },
  { id: "guest-wardrobe", roomId: GUEST, placement: "floor", primitives: [boxAt(GUEST, "guest-wardrobe-body", [11.58, 1.05, 4.55], [0.56, 2.1, 0.8], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  { id: "guest-ceiling", roomId: GUEST, placement: "ceiling", primitives: ceilingStrip(GUEST, "guest-ceiling-strip", [10.0, 6.5], 2.0) },
  // Curtains on the south window (glass x 9.3 to 10.7, wall z 7.93), hung 0.17 m inside the wall.
  {
    id: "guest-curtains",
    roomId: GUEST,
    placement: "wall",
    primitives: curtainSet({ roomId: GUEST, idPrefix: "guest-curtain", wallLine: 7.93, inward: -0.17, windowFrom: 9.3, windowTo: 10.7, height: CURTAIN_HEIGHT }),
  },
];

const WC_GROUND = "lh-wc-ground";
const wcGroundItems: FurnitureItem[] = [
  {
    id: "wcg-toilet",
    roomId: WC_GROUND,
    placement: "floor",
    primitives: [
      cylinderAt(WC_GROUND, "wcg-toilet-bowl", [4.6, 0.2, 6.4], 0.2, 0.4, NEUTRAL.ceilingWhite, "plain", { scale: [0.8, 1] }),
      boxAt(WC_GROUND, "wcg-toilet-tank", [4.6, 0.5, 6.05], [0.16, 0.4, 0.36], NEUTRAL.ceilingWhite, "plain", { radius: 0.02 }),
    ],
  },
  {
    id: "wcg-basin",
    roomId: WC_GROUND,
    placement: "floor",
    primitives: [
      boxAt(WC_GROUND, "wcg-vanity-body", [3.5, 0.42, 7.2], [0.6, 0.84, 0.4], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(WC_GROUND, "wcg-basin-bowl", [3.5, 0.86, 7.2], 0.15, 0.03, NEUTRAL.ceilingWhite, "plain"),
    ],
  },
  { id: "wcg-mirror", roomId: WC_GROUND, placement: "wall", primitives: [boxAt(WC_GROUND, "wcg-mirror-glass", [3.16, 1.5, 7.2], [0.03, 0.8, 0.5], GLASS_COLOR, "glass")] },
  {
    id: "wcg-shower",
    roomId: WC_GROUND,
    placement: "floor",
    primitives: [
      boxAt(WC_GROUND, "wcg-shower-tray", [4.45, 0.02, 7.4], [0.7, 0.04, 0.8], NEUTRAL.ceilingWhite, "plain"),
      boxAt(WC_GROUND, "wcg-shower-glass", [4.1, 1.0, 7.4], [0.02, 1.9, 0.8], GLASS_COLOR, "glass", { inspectionHidden: true }),
    ],
  },
  { id: "wcg-ceiling", roomId: WC_GROUND, placement: "ceiling", primitives: ceilingStrip(WC_GROUND, "wcg-ceiling-strip", [4.0, 7.0], 0.8) },
];

const GARDEN = "lh-garden";
/** A low path light: visual only, not connected to any device. */
function bollard(roomId: string, id: string, c: Plan): FurnitureItem {
  return { id, roomId, placement: "floor", primitives: [cylinderAt(roomId, `${id}-body`, [c[0], 0.2, c[1]], 0.05, 0.4, NEUTRAL.graphite, "metal", { glow: true })] };
}

const gardenItems: FurnitureItem[] = [
  {
    id: "garden-table",
    roomId: GARDEN,
    placement: "floor",
    primitives: [
      cylinderAt(GARDEN, "garden-table-base", [2.5, 0.01, 9.4], 0.25, 0.02, NEUTRAL.graphite, "metal"),
      cylinderAt(GARDEN, "garden-table-pedestal", [2.5, 0.36, 9.4], 0.05, 0.7, NEUTRAL.graphite, "metal"),
      cylinderAt(GARDEN, "garden-table-top", [2.5, 0.72, 9.4], 0.4, 0.03, NEUTRAL.stoneGrey, "plain"),
    ],
  },
  { id: "garden-chair-west", roomId: GARDEN, placement: "floor", primitives: chair(GARDEN, "garden-chair-west", [1.5, 9.4], EAST) },
  { id: "garden-chair-east", roomId: GARDEN, placement: "floor", primitives: chair(GARDEN, "garden-chair-east", [3.5, 9.4], WEST) },
  { id: "garden-planter", roomId: GARDEN, placement: "floor", primitives: planter(GARDEN, "garden-planter", [10.0, 9.4], 0.45, 0.6, 12), footprint: [9.55, 8.95, 0.9, 0.9] },
  {
    id: "garden-stepping-stones",
    roomId: GARDEN,
    placement: "flat",
    primitives: [
      boxAt(GARDEN, "garden-stone-1", [5.6, 0.01, 9.0], [0.6, 0.02, 0.5], NEUTRAL.stoneGrey, "plain", { radius: 0.03 }),
      boxAt(GARDEN, "garden-stone-2", [6.6, 0.01, 9.5], [0.6, 0.02, 0.5], NEUTRAL.stoneGrey, "plain", { radius: 0.03 }),
      boxAt(GARDEN, "garden-stone-3", [7.6, 0.01, 9.9], [0.6, 0.02, 0.5], NEUTRAL.stoneGrey, "plain", { radius: 0.03 }),
    ],
  },
  bollard(GARDEN, "garden-bollard-west", [0.6, 8.5]),
  bollard(GARDEN, "garden-bollard-east", [11.4, 8.5]),
  bollard(GARDEN, "garden-bollard-south", [6.0, 10.7]),
];

// ---------------------------------------------------------------------------------------------------------------
// Upper floor
// ---------------------------------------------------------------------------------------------------------------

const MASTER = "lh-master";
const masterItems: FurnitureItem[] = [
  { id: "master-rug", roomId: MASTER, placement: "flat", primitives: [boxAt(MASTER, "master-rug", [2.9, 0.012, 2.5], [2.6, 0.024, 2.6], NEUTRAL.stoneGrey, "fabric", { radius: 0.01 })] },
  { id: "master-bed", roomId: MASTER, placement: "floor", primitives: bed(MASTER, "master-bed", [1.14, 2.5], WEST, 2.0, 1.8, true) },
  {
    id: "master-nightstand-north",
    roomId: MASTER,
    placement: "floor",
    primitives: [
      boxAt(MASTER, "master-nightstand-west-body", [0.6, 0.25, 1.0], [0.45, 0.5, 0.45], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(MASTER, "master-bedside-lamp-west", [0.6, 0.6, 1.0], 0.07, 0.2, NEUTRAL.textileGrey, "plain"),
    ],
  },
  {
    id: "master-nightstand-south",
    roomId: MASTER,
    placement: "floor",
    primitives: [
      boxAt(MASTER, "master-nightstand-east-body", [0.6, 0.25, 3.9], [0.45, 0.5, 0.45], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(MASTER, "master-bedside-lamp-east", [0.6, 0.6, 3.9], 0.07, 0.2, NEUTRAL.textileGrey, "plain"),
    ],
  },
  { id: "master-wardrobe", roomId: MASTER, placement: "floor", primitives: [boxAt(MASTER, "master-wardrobe-body", [5.0, 1.05, 0.42], [1.6, 2.1, 0.56], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  { id: "master-ceiling", roomId: MASTER, placement: "ceiling", primitives: ceilingStrip(MASTER, "master-ceiling-strip", [3.0, 2.5], 2.4) },
  // Curtains on the north window (glass x 2.1 to 3.9). The open panels stop short of the wardrobe at x 4.2.
  {
    id: "master-curtains",
    roomId: MASTER,
    placement: "wall",
    primitives: curtainSet({ roomId: MASTER, idPrefix: "master-curtain", wallLine: 0.07, inward: 0.17, windowFrom: 2.1, windowTo: 3.9, height: CURTAIN_HEIGHT }),
  },
];

const BEDROOM_2 = "lh-bedroom-2";
const bedroom2Items: FurnitureItem[] = [
  { id: "bedroom2-rug", roomId: BEDROOM_2, placement: "flat", primitives: [boxAt(BEDROOM_2, "bedroom2-rug", [8.0, 0.012, 3.2], [2.0, 0.024, 1.8], NEUTRAL.stoneGrey, "fabric", { radius: 0.01 })] },
  { id: "bedroom2-bed", roomId: BEDROOM_2, placement: "floor", primitives: bed(BEDROOM_2, "bedroom2-bed", [8.0, 1.4], NORTH, 2.0, 1.6, false) },
  {
    id: "bedroom2-nightstand",
    roomId: BEDROOM_2,
    placement: "floor",
    primitives: [
      boxAt(BEDROOM_2, "bedroom2-nightstand-body", [9.2, 0.25, 0.5], [0.4, 0.5, 0.4], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(BEDROOM_2, "bedroom2-bedside-lamp", [9.2, 0.6, 0.5], 0.07, 0.2, NEUTRAL.textileGrey, "plain"),
    ],
  },
  { id: "bedroom2-wardrobe", roomId: BEDROOM_2, placement: "floor", primitives: [boxAt(BEDROOM_2, "bedroom2-wardrobe-body", [6.44, 1.05, 0.87], [0.56, 2.1, 1.46], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  {
    id: "bedroom2-desk",
    roomId: BEDROOM_2,
    placement: "floor",
    primitives: [
      boxAt(BEDROOM_2, "bedroom2-desk-top", [9.5, 0.72, 2.8], [0.6, 0.04, 1.0], WOOD_FLOOR, "wood"),
      boxAt(BEDROOM_2, "bedroom2-desk-panel", [9.22, 0.36, 2.8], [0.03, 0.72, 0.9], NEUTRAL.graphite, "metal"),
    ],
  },
  { id: "bedroom2-ceiling", roomId: BEDROOM_2, placement: "ceiling", primitives: ceilingStrip(BEDROOM_2, "bedroom2-ceiling-strip", [8.0, 3.6], 2.2) },
  // Curtains on the north window (glass x 7.1 to 8.9). The panels reach z 0.27 when closed, so the bed head sits at
  // z 0.45 (centre 1.40), which keeps the headboard clear at every position. The clearance test measures this.
  // The nightstand (z from 0.3) stays beside the bed head and clear of the closed panels.
  {
    id: "bedroom2-curtains",
    roomId: BEDROOM_2,
    placement: "wall",
    primitives: curtainSet({
      roomId: BEDROOM_2,
      idPrefix: "bedroom2-curtain",
      wallLine: 0.07,
      inward: 0.13,
      windowFrom: 7.1,
      windowTo: 8.9,
      stackWidth: 0.35,
      openWestEdge: 6.81,
      openEastEdge: 9.19,
      height: CURTAIN_HEIGHT,
    }),
  },
  // Open shelving on the west wall, between the wardrobe (z up to 1.6) and the door zone (z up to 3.05).
  { id: "bedroom2-shelving", roomId: BEDROOM_2, placement: "floor", primitives: shelving(BEDROOM_2, "bedroom2-shelving", [6.315, 3.8], EAST, 1.2, 0.35, 1.9) },
];

const WC_UPPER = "lh-wc-upper";
const wcUpperItems: FurnitureItem[] = [
  {
    id: "wcu-toilet",
    roomId: WC_UPPER,
    placement: "floor",
    primitives: [
      cylinderAt(WC_UPPER, "wcu-toilet-bowl", [0.5, 0.2, 5.9], 0.2, 0.4, NEUTRAL.ceilingWhite, "plain", { scale: [0.8, 1] }),
      boxAt(WC_UPPER, "wcu-toilet-tank", [0.5, 0.5, 5.45], [0.36, 0.4, 0.16], NEUTRAL.ceilingWhite, "plain", { radius: 0.02 }),
    ],
  },
  {
    id: "wcu-vanity",
    roomId: WC_UPPER,
    placement: "floor",
    primitives: [
      boxAt(WC_UPPER, "wcu-vanity-body", [2.46, 0.42, 5.4], [0.8, 0.84, 0.4], NEUTRAL.wallGrey, "plain", { radius: 0.02 }),
      cylinderAt(WC_UPPER, "wcu-basin-bowl", [2.46, 0.86, 5.4], 0.15, 0.03, NEUTRAL.ceilingWhite, "plain"),
    ],
  },
  { id: "wcu-mirror", roomId: WC_UPPER, placement: "wall", primitives: [boxAt(WC_UPPER, "wcu-mirror-glass", [2.46, 1.5, 5.16], [0.8, 0.7, 0.03], GLASS_COLOR, "glass")] },
  {
    id: "wcu-shower",
    roomId: WC_UPPER,
    placement: "floor",
    primitives: [
      boxAt(WC_UPPER, "wcu-shower-tray", [0.55, 0.02, 6.65], [0.7, 0.04, 0.9], NEUTRAL.ceilingWhite, "plain"),
      boxAt(WC_UPPER, "wcu-shower-glass", [0.92, 1.0, 6.65], [0.02, 1.9, 0.9], GLASS_COLOR, "glass", { inspectionHidden: true }),
    ],
  },
  { id: "wcu-ceiling", roomId: WC_UPPER, placement: "ceiling", primitives: ceilingStrip(WC_UPPER, "wcu-ceiling-strip", [1.5, 6.5], 0.8) },
];

const HALL = "lh-hall";
const hallItems: FurnitureItem[] = [
  {
    id: "hall-console",
    roomId: HALL,
    placement: "floor",
    primitives: [boxAt(HALL, "hall-console-body", [3.45, 0.4, 7.45], [0.5, 0.8, 0.3], NEUTRAL.wallGrey, "plain", { radius: 0.02 })],
  },
  { id: "hall-ceiling", roomId: HALL, placement: "ceiling", primitives: ceilingStrip(HALL, "hall-ceiling-strip", [4.0, 6.5], 1.2) },
];

const STUDY = "lh-study";
const studyItems: FurnitureItem[] = [
  {
    id: "study-desk",
    roomId: STUDY,
    placement: "floor",
    primitives: [
      boxAt(STUDY, "study-desk-top", [11.5, 0.72, 7.0], [0.6, 0.04, 1.4], WOOD_FLOOR, "wood"),
      boxAt(STUDY, "study-desk-panel-west", [11.25, 0.36, 7.0], [0.03, 0.72, 1.2], NEUTRAL.graphite, "metal"),
      boxAt(STUDY, "study-desk-panel-east", [11.75, 0.36, 7.0], [0.03, 0.72, 1.2], NEUTRAL.graphite, "metal"),
      boxAt(STUDY, "study-keyboard", [11.42, 0.76, 7.0], [0.15, 0.02, 0.45], NEUTRAL.graphite, "plain"),
      boxAt(STUDY, "study-monitor-base", [11.35, 0.76, 7.0], [0.14, 0.02, 0.2], NEUTRAL.graphite, "metal"),
      boxAt(STUDY, "study-monitor-screen", [11.3, 1.1, 7.0], [0.03, 0.36, 0.6], NEUTRAL.graphite, "plain", { radius: 0.01 }),
      cylinderAt(STUDY, "study-desk-lamp", [11.2, 0.82, 6.5], 0.05, 0.16, NEUTRAL.textileGrey, "metal"),
    ],
  },
  { id: "study-chair", roomId: STUDY, placement: "floor", primitives: chair(STUDY, "study-chair", [10.45, 7.0], EAST) },
  { id: "study-bookcase", roomId: STUDY, placement: "floor", primitives: [boxAt(STUDY, "study-bookcase-body", [11.0, 1.0, 5.34], [1.65, 2.0, 0.4], NEUTRAL.wallGrey, "plain", { radius: 0.02 })] },
  { id: "study-ceiling", roomId: STUDY, placement: "ceiling", primitives: ceilingStrip(STUDY, "study-ceiling-strip", [10.0, 7.8], 1.8) },
];

const BALCONY = "lh-balcony";
const balconyItems: FurnitureItem[] = [
  { id: "balcony-chair-west", roomId: BALCONY, placement: "floor", primitives: chair(BALCONY, "balcony-chair-west", [2.2, 9.4], EAST) },
  {
    id: "balcony-table",
    roomId: BALCONY,
    placement: "floor",
    primitives: [
      cylinderAt(BALCONY, "balcony-table-base", [3.3, 0.01, 9.4], 0.2, 0.02, NEUTRAL.graphite, "metal"),
      cylinderAt(BALCONY, "balcony-table-pedestal", [3.3, 0.36, 9.4], 0.04, 0.7, NEUTRAL.graphite, "metal"),
      cylinderAt(BALCONY, "balcony-table-top", [3.3, 0.72, 9.4], 0.32, 0.03, NEUTRAL.stoneGrey, "plain"),
    ],
  },
  { id: "balcony-chair-east", roomId: BALCONY, placement: "floor", primitives: chair(BALCONY, "balcony-chair-east", [4.4, 9.4], WEST) },
  { id: "balcony-planter-west", roomId: BALCONY, placement: "floor", primitives: planter(BALCONY, "balcony-planter-west", [0.6, 9.4], 0.25, 0.5, 6), footprint: [0.35, 9.15, 0.5, 0.5] },
  { id: "balcony-planter-east", roomId: BALCONY, placement: "floor", primitives: planter(BALCONY, "balcony-planter-east", [7.2, 9.4], 0.25, 0.5, 6), footprint: [6.95, 9.15, 0.5, 0.5] },
  bollard(BALCONY, "balcony-bollard", [7.6, 9.8]),
];

/**
 * A stepped handrail along the stair's open side. The stair starts at `bottomX` on the ground floor and climbs
 * toward smaller x, so the height above the floor at `x` follows the step under it, plus the rail height.
 */
function stairHandrail(stairId: string, z: number, bottomX: number, topX: number, run: number, rise: number): FurnitureItem {
  const posts: Primitive[] = [];
  const bars: Primitive[] = [];
  let previous: { x: number; top: number } | null = null;
  for (let x = bottomX - 0.2; x >= topX + 0.2 - 1e-6; x -= 0.4) {
    const step = Math.floor((bottomX - x) / run);
    const top = (step + 1) * rise + 0.9;
    posts.push(cylinderAt(stairId, `${stairId}-post-${posts.length}`, [x, top - 0.45, z], 0.02, 0.9, NEUTRAL.graphite, "metal"));
    if (previous !== null) {
      const mid = (previous.x + x) / 2;
      bars.push(boxAt(stairId, `${stairId}-bar-${bars.length}`, [mid, Math.max(previous.top, top), z], [0.42, 0.03, 0.03], NEUTRAL.graphite, "metal"));
    }
    previous = { x, top };
  }
  return { id: `${stairId}-handrail`, roomId: stairId, placement: "flat", primitives: [...posts, ...bars] };
}

/** Handrail on the stair's open south side (the ground-floor stair climbs from x = 8 toward x = 5). */
const STAIR_GROUND = "lh-stair";
const stairItems: FurnitureItem[] = [stairHandrail(STAIR_GROUND, 7.93, 8, 5, 3 / 16, 0.2)];

/** Every furniture item of the house except the living room, in drawing order. */
export const INTERIOR_ITEMS: readonly FurnitureItem[] = [
  ...foyerItems,
  ...kitchenItems,
  ...diningItems,
  ...guestItems,
  ...wcGroundItems,
  ...gardenItems,
  ...masterItems,
  ...bedroom2Items,
  ...wcUpperItems,
  ...hallItems,
  ...studyItems,
  ...balconyItems,
  ...stairItems,
];
