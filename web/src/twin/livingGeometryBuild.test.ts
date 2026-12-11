import { describe, expect, it } from "vitest";
import { BufferGeometry, Color } from "three";
import { buildFurnitureChunks, isMergeable, mergeBoxes, primitivePieces, triangleCount } from "./livingGeometryBuild";
import { DETAIL_SEGMENTS, OVERVIEW_SEGMENTS } from "./livingLod";
import { boxAt, cylinderAt, softAt, sphereAt, type Primitive } from "./livingPrimitives";
import type { CurtainPanelSource } from "./livingCurtains";

const ROOM = "lh-test";

/** A window source for the curtain fixtures. Only the primitive shape matters to the chunk builder. */
const CURTAIN_SOURCE: CurtainPanelSource = {
  spec: { roomId: ROOM, idPrefix: "c", wallLine: 0, inward: 0.1, windowFrom: 0, windowTo: 1, height: 2, closure: 0 },
  side: "west",
};

function extent(geometry: BufferGeometry, axis: "x" | "y" | "z"): number {
  const box = geometry.boundingBox ?? (geometry.computeBoundingBox(), geometry.boundingBox);
  if (box === null) throw new Error("no bounding box");
  return box.max[axis] - box.min[axis];
}

function centre(geometry: BufferGeometry): [number, number, number] {
  geometry.computeBoundingBox();
  const box = geometry.boundingBox;
  if (box === null) throw new Error("no bounding box");
  return [(box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, (box.min.z + box.max.z) / 2];
}

describe("primitivePieces geometry", () => {
  it("places a box at its centre with its size", () => {
    const [piece] = primitivePieces(boxAt(ROOM, "b", [1, 0.5, 2], [0.4, 0.2, 0.6], "#ffffff", "plain"), DETAIL_SEGMENTS, true);
    const g = piece?.geometry;
    if (g === undefined) throw new Error("no piece");
    expect(centre(g)[0]).toBeCloseTo(1, 6);
    expect(centre(g)[1]).toBeCloseTo(0.5, 6);
    expect(centre(g)[2]).toBeCloseTo(2, 6);
    expect(extent(g, "x")).toBeCloseTo(0.4, 6);
    expect(extent(g, "z")).toBeCloseTo(0.6, 6);
  });

  it("turns a box with rotationY by a quarter turn, swapping its width and depth", () => {
    const rotated = boxAt(ROOM, "b", [0, 0, 0], [2, 1, 0.5], "#ffffff", "plain", { rotationY: Math.PI / 2 });
    const [piece] = primitivePieces(rotated, DETAIL_SEGMENTS, true);
    expect(extent(piece?.geometry ?? new BufferGeometry(), "x")).toBeCloseTo(0.5, 5);
    expect(extent(piece?.geometry ?? new BufferGeometry(), "z")).toBeCloseTo(2, 5);
  });

  it("scales a cylinder's footprint and ignores rotationY, as the separate mesh did", () => {
    const cyl = cylinderAt(ROOM, "c", [0, 0, 0], 0.5, 1, "#ffffff", "metal", { scale: [2, 1] });
    const [piece] = primitivePieces(cyl, DETAIL_SEGMENTS, true);
    expect(extent(piece?.geometry ?? new BufferGeometry(), "x")).toBeCloseTo(2, 2);
    expect(extent(piece?.geometry ?? new BufferGeometry(), "z")).toBeCloseTo(1, 2);
  });

  it("gives a soft block with piping two pieces: the body and the cord in the plain role", () => {
    const soft = softAt(ROOM, "s", [0, 0.5, 0], [1, 0.2, 0.8], "#a9aeb0", { piped: true });
    const pieces = primitivePieces(soft, DETAIL_SEGMENTS, false);
    expect(pieces.map((p) => p.role)).toEqual(["fabric", "plain"]);
  });

  it("draws fewer triangles at the overview detail for curved shapes", () => {
    const sphere = sphereAt(ROOM, "leaf", [0, 0, 0], 0.1, "#717c64", "plain");
    const soft = softAt(ROOM, "cushion", [0, 0, 0], [0.5, 0.2, 0.5], "#a9aeb0");
    const triangles = (p: Primitive, seg: typeof DETAIL_SEGMENTS) => primitivePieces(p, seg, false).reduce((sum, piece) => sum + triangleCount(piece.geometry), 0);
    expect(triangles(sphere, OVERVIEW_SEGMENTS)).toBeLessThan(triangles(sphere, DETAIL_SEGMENTS) / 5);
    expect(triangles(soft, OVERVIEW_SEGMENTS)).toBeLessThan(triangles(soft, DETAIL_SEGMENTS) / 4);
  });

  it("gives every merged-ready piece the same attributes, so pieces of different shapes can be merged", () => {
    const shapes: Primitive[] = [
      boxAt(ROOM, "b", [0, 0, 0], [1, 1, 1], "#ffffff", "plain", { radius: 0.02 }),
      cylinderAt(ROOM, "c", [0, 0, 0], 0.1, 1, "#ffffff", "metal"),
      sphereAt(ROOM, "s", [0, 0, 0], 0.1, "#ffffff", "plain"),
      softAt(ROOM, "f", [0, 0, 0], [0.5, 0.2, 0.5], "#ffffff", { piped: true }),
    ];
    for (const p of shapes) {
      for (const piece of primitivePieces(p, DETAIL_SEGMENTS, true)) {
        expect(Object.keys(piece.geometry.attributes).sort(), p.id).toEqual(["color", "normal", "position", "uv"]);
        expect(piece.geometry.index, p.id).toBeNull();
      }
    }
  });

  it("writes the palette colour as linear vertex colour when asked", () => {
    const [piece] = primitivePieces(boxAt(ROOM, "b", [0, 0, 0], [1, 1, 1], "#343638", "metal"), DETAIL_SEGMENTS, true);
    const colour = piece?.geometry.getAttribute("color");
    const expected = new Color("#343638");
    expect(colour?.getX(0)).toBeCloseTo(expected.r, 6);
    expect(colour?.getY(0)).toBeCloseTo(expected.g, 6);
    expect(colour?.getZ(0)).toBeCloseTo(expected.b, 6);
  });

  it("refuses to build a curtain here, because curtains keep their own mesh", () => {
    const curtain: Primitive = { id: "c", roomId: ROOM, shape: "curtain", at: [0, 1, 0], width: 1, height: 2, folds: 4, amplitude: 0.05, color: "#989d9f", material: "fabric", curtain: CURTAIN_SOURCE };
    expect(() => primitivePieces(curtain, DETAIL_SEGMENTS, true)).toThrow(/curtain/);
  });
});

describe("buildFurnitureChunks", () => {
  const room = (id: string): Primitive => boxAt(ROOM, id, [0, 0, 0], [0.5, 0.5, 0.5], "#ffffff", "plain");

  it("merges parts of one group, detail level and material into one chunk", () => {
    const plan = { groupOf: () => ROOM, detailOf: () => "detail" as const, kept: new Set<string>() };
    const { chunks, separate } = buildFurnitureChunks([room("a"), room("b"), room("c")], plan);
    expect(chunks).toHaveLength(1);
    expect(chunks[0]?.primitiveIds).toEqual(["a", "b", "c"]);
    expect(separate).toEqual([]);
  });

  it("keeps the triangle count exactly when parts are merged", () => {
    const parts = [room("a"), softAt(ROOM, "s", [1, 0, 0], [0.5, 0.2, 0.5], "#a9aeb0")];
    const plan = { groupOf: () => ROOM, detailOf: () => "detail" as const, kept: new Set<string>() };
    const separateTotal = parts.reduce((sum, p) => sum + primitivePieces(p, DETAIL_SEGMENTS, true).reduce((s, piece) => s + triangleCount(piece.geometry), 0), 0);
    const { chunks } = buildFurnitureChunks(parts, plan);
    const mergedTotal = chunks.reduce((sum, chunk) => sum + triangleCount(chunk.geometry), 0);
    expect(mergedTotal).toBe(separateTotal);
  });

  it("keeps attachment parts separate, so a future device can address them", () => {
    const plan = { groupOf: () => ROOM, detailOf: () => "detail" as const, kept: new Set(["b"]) };
    const { chunks, separate } = buildFurnitureChunks([room("a"), room("b")], plan);
    expect(separate.map((p) => p.id)).toEqual(["b"]);
    expect(chunks[0]?.primitiveIds).toEqual(["a"]);
  });

  it("never merges curtains, artwork or glowing parts", () => {
    const glow = { ...room("glow"), glow: true };
    const artwork = boxAt(ROOM, "art", [0, 0, 0], [0.5, 0.5, 0.02], "#ffffff", "plain", { texture: "artwork" });
    const curtain: Primitive = { id: "curtain", roomId: ROOM, shape: "curtain", at: [0, 1, 0], width: 1, height: 2, folds: 4, amplitude: 0.05, color: "#989d9f", material: "fabric", curtain: CURTAIN_SOURCE };
    const plan = { groupOf: () => ROOM, detailOf: () => "detail" as const, kept: new Set<string>() };
    const { chunks, separate } = buildFurnitureChunks([glow, artwork, curtain], plan);
    expect(chunks).toEqual([]);
    expect(separate.map((p) => p.id)).toEqual(["glow", "art", "curtain"]);
    expect(isMergeable(glow, new Set())).toBe(false);
  });

  it("splits a group by detail level, so the inspected room can stay detailed", () => {
    const plan = { groupOf: () => ROOM, detailOf: (p: Primitive) => (p.id === "detailed" ? ("detail" as const) : ("overview" as const)), kept: new Set<string>() };
    const { chunks } = buildFurnitureChunks([room("detailed"), room("coarse")], plan);
    expect(chunks.map((c) => c.key).sort()).toEqual([`${ROOM}|detail|plain`, `${ROOM}|overview|plain`]);
  });
});

describe("mergeBoxes", () => {
  it("merges boxes into one geometry whose triangles add up", () => {
    const merged = mergeBoxes([
      { position: [0, 0, 0], size: [1, 1, 1], colour: "#ffffff" },
      { position: [3, 0, 0], size: [2, 1, 1], colour: "#000000" },
    ]);
    expect(triangleCount(merged)).toBe(24);
    expect(merged.getAttribute("color")).toBeDefined();
  });

  it("places each box at its own position", () => {
    const merged = mergeBoxes([{ position: [10, 0, 0], size: [1, 1, 1], colour: "#ffffff" }]);
    merged.computeBoundingBox();
    expect(merged.boundingBox?.min.x).toBeCloseTo(9.5, 9);
    expect(merged.boundingBox?.max.x).toBeCloseTo(10.5, 9);
  });
});
