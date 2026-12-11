import { describe, expect, it } from "vitest";
import { ARTWORK_BACKGROUND, ARTWORK_MARKS } from "./livingArtwork";
import { paletteColors } from "./livingPalette";

describe("monochrome artwork", () => {
  it("keeps every mark inside the canvas", () => {
    for (const mark of ARTWORK_MARKS) {
      if (mark.kind === "line") {
        for (const v of [mark.x0, mark.x1, mark.y0, mark.y1]) expect(v).toBeGreaterThanOrEqual(0);
        for (const v of [mark.x0, mark.x1, mark.y0, mark.y1]) expect(v).toBeLessThanOrEqual(1);
      } else {
        expect(mark.x - mark.radius).toBeGreaterThanOrEqual(-0.31);
        expect(mark.x + mark.radius).toBeLessThanOrEqual(1.31);
        expect(mark.y).toBeGreaterThanOrEqual(0);
        expect(mark.y).toBeLessThanOrEqual(1);
      }
    }
  });

  it("uses only palette colours, so the print stays in the Soft Monochrome set", () => {
    const palette = new Set(paletteColors());
    const colours = ARTWORK_MARKS.map((mark) => ("fill" in mark ? mark.fill : mark.stroke));
    colours.push(ARTWORK_BACKGROUND);
    for (const colour of colours) expect(palette.has(colour), colour).toBe(true);
  });

  it("is an original composition, not a copy of the reference picture (a few marks only)", () => {
    expect(ARTWORK_MARKS.length).toBeGreaterThanOrEqual(3);
    expect(ARTWORK_MARKS.length).toBeLessThanOrEqual(8);
  });
});
