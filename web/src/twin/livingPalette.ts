// Canonical material palette for the Living House, shared by the 3D renderer and the 2D plan. These are
// reference values for a monochrome contemporary interior, not final PBR calibration. Keep every
// colour here so that a later material change happens in one place.
// Standard: docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md, section 9.

import type { FloorFinish } from "./houseModel";

/** Named neutrals from the design standard. Each one is a near-neutral grey or white. */
export const NEUTRAL = {
  ceilingWhite: "#EBEBEA",
  wallGrey: "#D7DBDC",
  stoneGrey: "#C5C3C0",
  textileGrey: "#B1B4B4",
  upholsteryGrey: "#959797",
  darkGrey: "#525351",
  graphite: "#202020",
} as const;

/** Floor surface colour by finish. Light neutral flooring, no warm cast. */
export const FINISH_COLOR: Record<FloorFinish, string> = {
  wood: "#CDCBC6",
  tile: NEUTRAL.ceilingWhite,
  stone: NEUTRAL.stoneGrey,
};

/** Stair treads and landings. */
export const STAIR_COLOR = NEUTRAL.textileGrey;
/** Interior wall surface. */
export const WALL_COLOR = NEUTRAL.ceilingWhite;
/** Outdoor ground under the house. */
export const GROUND_COLOR = NEUTRAL.wallGrey;
/** Glass in windows and glass doors: a faint cool tint, not a blue highlight. */
export const GLASS_COLOR = "#D5E0E3";
/** Door leaves: dark grey, not wood. */
export const DOOR_COLOR = NEUTRAL.darkGrey;
/** Railings and other hardware. */
export const RAILING_COLOR = NEUTRAL.upholsteryGrey;
/** Selected room. A darker grey lift, not an accent colour. */
export const SELECTED_COLOR = NEUTRAL.upholsteryGrey;
/** Emissive tint of a selected room in 3D. Kept neutral so it never reads as a warm highlight. */
export const SELECTED_EMISSIVE = NEUTRAL.darkGrey;
/** Outline of the selected room in the 2D plan. */
export const SELECTED_STROKE = NEUTRAL.graphite;

/** 2D plan colours. */
export const PLAN = {
  wall: NEUTRAL.darkGrey,
  glass: "#A9B6BA",
  door: NEUTRAL.darkGrey,
  railing: NEUTRAL.upholsteryGrey,
  stair: NEUTRAL.textileGrey,
  label: NEUTRAL.graphite,
} as const;

/** Every palette colour, for validation. */
export function paletteColors(): string[] {
  return [
    ...Object.values(NEUTRAL),
    ...Object.values(FINISH_COLOR),
    STAIR_COLOR,
    WALL_COLOR,
    GROUND_COLOR,
    GLASS_COLOR,
    DOOR_COLOR,
    RAILING_COLOR,
    SELECTED_COLOR,
    SELECTED_EMISSIVE,
    SELECTED_STROKE,
    ...Object.values(PLAN),
  ];
}
