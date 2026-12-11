import { describe, expect, it } from "vitest";
import { paletteColors, NEUTRAL, FINISH_COLOR, PLANT_GREEN } from "./livingPalette";

/** Largest difference between the red, green and blue channels of a hex colour. */
function channelSpread(hex: string): number {
  const channels = [1, 3, 5].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
  return Math.max(...channels) - Math.min(...channels);
}

describe("Living House palette", () => {
  it("uses the reference neutrals from the design standard", () => {
    expect(NEUTRAL.ceilingWhite).toBe("#ECEDEB");
    expect(NEUTRAL.graphite).toBe("#343638");
  });

  it("keeps every colour a valid six-digit hex value", () => {
    for (const color of paletteColors()) expect(color).toMatch(/^#[0-9a-fA-F]{6}$/);
  });

  it("keeps every colour monochrome: no warm or saturated cast", () => {
    // The glass tint is the one deliberate cool hint; its spread stays small enough to read as neutral.
    for (const color of paletteColors()) expect(channelSpread(color)).toBeLessThanOrEqual(24);
  });

  it("keeps the plant green muted and separate from the monochrome set", () => {
    expect(PLANT_GREEN).toBe("#717C64");
    expect(paletteColors()).not.toContain(PLANT_GREEN);
    expect(channelSpread(PLANT_GREEN)).toBeLessThanOrEqual(24);
  });

  it("gives every floor finish a light neutral colour", () => {
    for (const color of Object.values(FINISH_COLOR)) {
      const lightness = [1, 3, 5].map((offset) => parseInt(color.slice(offset, offset + 2), 16));
      expect(Math.min(...lightness)).toBeGreaterThan(150);
    }
  });
});
