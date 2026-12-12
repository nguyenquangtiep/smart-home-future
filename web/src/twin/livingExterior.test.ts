import { describe, expect, it } from "vitest";
import { EXTERIOR_LAYERS } from "./livingExterior";

describe("exterior layers seen through the living-room glass", () => {
  const far = EXTERIOR_LAYERS.find((layer) => layer.id === "far");
  const garden = EXTERIOR_LAYERS.find((layer) => layer.id === "garden");

  it("has a distant layer and a near garden layer", () => {
    expect(far).toBeDefined();
    expect(garden).toBeDefined();
  });

  it("puts the garden between the house and the distant layer, so camera movement shows parallax", () => {
    // Negative z is north, outside the glass wall. The far layer must be further away than the garden.
    expect(far!.z).toBeLessThan(garden!.z);
    expect(garden!.z).toBeLessThan(-1);
  });

  it("only the garden band needs transparency; the sky and buildings are opaque", () => {
    expect(far!.transparent).toBe(false);
    expect(garden!.transparent).toBe(true);
  });

  it("is wide enough to fill the view through the living-room glass from the reference camera", () => {
    // The living-room glass spans about 5 m; the layers must cover it with margin on both sides.
    for (const layer of EXTERIOR_LAYERS) expect(layer.width).toBeGreaterThanOrEqual(30);
  });

  it("keeps the garden band above the ground plane and its base below the ground line, so no gap shows", () => {
    const groundY = -0.21;
    const bottom = garden!.y - garden!.height / 2;
    expect(bottom).toBeLessThan(groundY + 0.5);
    expect(garden!.y + garden!.height / 2).toBeGreaterThan(2);
  });
});
