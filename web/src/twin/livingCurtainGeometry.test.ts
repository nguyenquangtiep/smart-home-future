import { describe, expect, it } from "vitest";
import { PlaneGeometry } from "three";
import { CURTAIN_COLUMNS, shapeCurtainGeometry } from "./livingCurtainGeometry";
import { curtainFoldProfile } from "./livingMaterials";

/** The geometry the static panel was built with before in-place shaping existed. Kept here as the reference. */
function freshPanel(width: number, height: number, folds: number, amplitude: number): PlaneGeometry {
  const created = new PlaneGeometry(width, height, CURTAIN_COLUMNS, 1);
  const profile = curtainFoldProfile(folds, amplitude, CURTAIN_COLUMNS + 1);
  const positions = created.getAttribute("position");
  for (let i = 0; i < positions.count; i += 1) {
    positions.setZ(i, profile[i % (CURTAIN_COLUMNS + 1)] ?? 0);
  }
  created.computeVertexNormals();
  return created;
}

function coordinates(geometry: PlaneGeometry): number[] {
  return Array.from(geometry.getAttribute("position").array);
}

describe("shapeCurtainGeometry", () => {
  it("produces the same vertices as a freshly built panel of the same size", () => {
    const shaped = new PlaneGeometry(1, 2.2, CURTAIN_COLUMNS, 1);
    shapeCurtainGeometry(shaped, 0.7, 4, 0.07);
    const reference = freshPanel(0.7, 2.2, 4, 0.07);
    const got = coordinates(shaped);
    const want = coordinates(reference);
    expect(got).toHaveLength(want.length);
    got.forEach((value, index) => expect(value).toBeCloseTo(want[index] ?? Number.NaN, 9));
  });

  it("re-shapes an existing panel to a new width without rebuilding it", () => {
    const panel = new PlaneGeometry(1, 2.2, CURTAIN_COLUMNS, 1);
    const positionsBefore = panel.getAttribute("position");
    shapeCurtainGeometry(panel, 0.5, 2, 0.07);
    shapeCurtainGeometry(panel, 1.4, 6, 0.07);
    expect(panel.getAttribute("position")).toBe(positionsBefore);
    panel.computeBoundingBox();
    const xExtent = (panel.boundingBox?.max.x ?? 0) - (panel.boundingBox?.min.x ?? 0);
    // Positions are stored as 32-bit floats, so the extent is compared at float precision.
    expect(xExtent).toBeCloseTo(1.4, 6);
  });

  it("keeps the panel height and its vertical positions", () => {
    const panel = new PlaneGeometry(1, 2.2, CURTAIN_COLUMNS, 1);
    const yBefore = Array.from({ length: panel.getAttribute("position").count }, (_, i) => panel.getAttribute("position").getY(i));
    shapeCurtainGeometry(panel, 0.3, 3, 0.07);
    const yAfter = Array.from({ length: panel.getAttribute("position").count }, (_, i) => panel.getAttribute("position").getY(i));
    expect(yAfter).toEqual(yBefore);
  });

  it("collapses to a flat, finite panel at zero width", () => {
    const panel = new PlaneGeometry(1, 2.2, CURTAIN_COLUMNS, 1);
    shapeCurtainGeometry(panel, 0, 2, 0.07);
    expect(coordinates(panel).every((value) => Number.isFinite(value))).toBe(true);
    const xs = Array.from({ length: panel.getAttribute("position").count }, (_, i) => panel.getAttribute("position").getX(i));
    expect(xs.every((x) => x === 0)).toBe(true);
  });
});
