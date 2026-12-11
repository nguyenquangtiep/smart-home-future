import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { LIVING_ROOM_FURNITURE, type Primitive } from "./livingFurniture";
import {
  assetsEnabled,
  fallbackPrimitives,
  isReplacedBy,
  LIVING_ASSETS,
  proceduralPrimitives,
  type AssetEntry,
  type AssetId,
} from "./livingAssets";

interface GltfFile {
  json: {
    materials?: { name?: string }[];
    accessors: { min?: number[]; max?: number[]; count: number; type?: string }[];
    meshes: { primitives: { attributes: { POSITION: number }; indices?: number }[] }[];
  };
  bytes: number;
  magic: string;
  declaredLength: number;
}

/** Reads a GLB container: the header, and the JSON chunk. */
function readGlb(asset: AssetEntry): GltfFile {
  const buffer = readFileSync(new URL(`../../public/${asset.path}`, import.meta.url));
  const magic = buffer.subarray(0, 4).toString("ascii");
  const declaredLength = buffer.readUInt32LE(8);
  const jsonLength = buffer.readUInt32LE(12);
  const json = JSON.parse(buffer.subarray(20, 20 + jsonLength).toString("utf8")) as GltfFile["json"];
  return { json, bytes: buffer.length, magic, declaredLength };
}

/** World bounds and triangle count, read from the accessors (the export bakes transforms into vertices). */
function measure(file: GltfFile): { min: number[]; max: number[]; triangles: number } {
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  let triangles = 0;
  for (const mesh of file.json.meshes) {
    for (const primitive of mesh.primitives) {
      const position = file.json.accessors[primitive.attributes.POSITION];
      if (position?.min === undefined || position.max === undefined) throw new Error("POSITION accessor lacks bounds");
      for (let axis = 0; axis < 3; axis += 1) {
        min[axis] = Math.min(min[axis] ?? Infinity, position.min[axis] ?? Infinity);
        max[axis] = Math.max(max[axis] ?? -Infinity, position.max[axis] ?? -Infinity);
      }
      const indices = primitive.indices === undefined ? undefined : file.json.accessors[primitive.indices];
      triangles += Math.floor((indices?.count ?? position.count) / 3);
    }
  }
  return { min, max, triangles };
}

/** Extent of one procedural primitive, ignoring rotation and deformation (enough for a placement check). */
function extentOf(primitive: Primitive): { min: number[]; max: number[] } {
  const [x, y, z] = primitive.at;
  if (primitive.shape === "soft") {
    const [hx, hy, hz] = primitive.halfSize;
    return { min: [x - hx, y - hy, z - hz], max: [x + hx, y + hy, z + hz] };
  }
  if (primitive.shape === "box") {
    const [sx, sy, sz] = primitive.size;
    return { min: [x - sx / 2, y - sy / 2, z - sz / 2], max: [x + sx / 2, y + sy / 2, z + sz / 2] };
  }
  if (primitive.shape === "cylinder") {
    const r = primitive.radius;
    return { min: [x - r, y - primitive.height / 2, z - r], max: [x + r, y + primitive.height / 2, z + r] };
  }
  return { min: [x, y, z], max: [x, y, z] };
}

const ROOM = LIVING_HOME.rooms.find((room) => room.id === "lh-living")!;

describe("living asset registry", () => {
  it("lists each asset once, with a unique id", () => {
    const ids: AssetId[] = LIVING_ASSETS.map((asset) => asset.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual(expect.arrayContaining(["living-sofa-l", "living-plant-indoor"]));
  });

  it("points each asset at a generator script and a licence statement in the repository", () => {
    for (const asset of LIVING_ASSETS) {
      expect(asset.license.length, asset.id).toBeGreaterThan(20);
      expect(existsSync(new URL(`../../../${asset.generator}`, import.meta.url)), asset.generator).toBe(true);
    }
  });

  it("matches each asset to at least one procedural primitive and no primitive to two assets", () => {
    for (const asset of LIVING_ASSETS) {
      expect(fallbackPrimitives(asset).length, asset.id).toBeGreaterThan(0);
    }
    for (const primitive of LIVING_ROOM_FURNITURE) {
      const owners = LIVING_ASSETS.filter((asset) => isReplacedBy(asset, primitive.id));
      expect(owners.length, primitive.id).toBeLessThanOrEqual(1);
    }
  });
});

describe("living asset files", () => {
  for (const asset of LIVING_ASSETS) {
    describe(asset.id, () => {
      const file = readGlb(asset);

      it("is a binary glTF whose declared length matches the file", () => {
        expect(file.magic).toBe("glTF");
        expect(file.declaredLength).toBe(file.bytes);
      });

      it("has the bounds and triangle count recorded in the registry", () => {
        const measured = measure(file);
        measured.min.forEach((value, axis) => expect(value).toBeCloseTo(asset.bounds.min[axis] ?? NaN, 2));
        measured.max.forEach((value, axis) => expect(value).toBeCloseTo(asset.bounds.max[axis] ?? NaN, 2));
        expect(measured.triangles).toBe(asset.triangles);
      });

      it("stays inside the living room footprint", () => {
        const [x, z, width, depth] = ROOM.footprint;
        expect(asset.bounds.min[0]).toBeGreaterThanOrEqual(x);
        expect(asset.bounds.max[0]).toBeLessThanOrEqual(x + width);
        expect(asset.bounds.min[2]).toBeGreaterThanOrEqual(z);
        expect(asset.bounds.max[2]).toBeLessThanOrEqual(z + depth);
        expect(asset.bounds.min[1]).toBeGreaterThanOrEqual(0);
      });

      it("uses the material names the renderer relies on", () => {
        const names = (file.json.materials ?? []).map((material) => material.name);
        const expected = asset.id === "living-sofa-l" ? ["Upholstery", "Cushion", "Piping", "Metal"] : ["Stem", "Leaf", "Pot", "Soil"];
        expect(names).toEqual(expect.arrayContaining(expected));
      });
    });
  }

  it("keeps the sofa GLB inside the extent of the procedural sofa it replaces (placement consistency)", () => {
    const sofa = LIVING_ASSETS.find((asset) => asset.id === "living-sofa-l")!;
    const parts = fallbackPrimitives(sofa).map(extentOf);
    const min = [0, 1, 2].map((axis) => Math.min(...parts.map((part) => part.min[axis] ?? Infinity)));
    const max = [0, 1, 2].map((axis) => Math.max(...parts.map((part) => part.max[axis] ?? -Infinity)));
    const tolerance = 0.03;
    [0, 1, 2].forEach((axis) => {
      expect(sofa.bounds.min[axis]).toBeLessThanOrEqual((min[axis] ?? 0) + tolerance);
      expect(sofa.bounds.max[axis]).toBeGreaterThanOrEqual((max[axis] ?? 0) - tolerance);
    });
  });
});

describe("procedural fallback", () => {
  const sofa = LIVING_ASSETS.find((asset) => asset.id === "living-sofa-l")!;
  const plant = LIVING_ASSETS.find((asset) => asset.id === "living-plant-indoor")!;

  it("keeps every procedural primitive while no asset is loaded", () => {
    expect(proceduralPrimitives(new Set())).toHaveLength(LIVING_ROOM_FURNITURE.length);
  });

  it("drops only the primitives of an asset that has loaded", () => {
    const remaining = proceduralPrimitives(new Set<AssetId>([sofa.id]));
    expect(remaining.some((primitive) => primitive.id.startsWith("sofa-"))).toBe(false);
    expect(remaining.some((primitive) => primitive.id.startsWith("plant-"))).toBe(true);
    expect(remaining.some((primitive) => primitive.id === "table-top")).toBe(true);
  });

  it("keeps the curtains, table, rug, lamp, artwork and television as procedural geometry in all cases", () => {
    const both = proceduralPrimitives(new Set<AssetId>([sofa.id, plant.id]));
    const ids = both.map((primitive) => primitive.id);
    for (const kept of ["rug", "table-top", "lamp-shade", "curtain-west", "art-canvas", "tv-screen", "ceiling-strip"]) {
      expect(ids).toContain(kept);
    }
  });

  it("returns the replaced primitives as the fallback, so a failed load shows the same furniture", () => {
    expect(fallbackPrimitives(plant).every((primitive) => primitive.id.startsWith("plant-"))).toBe(true);
    expect(fallbackPrimitives(plant).length).toBeGreaterThan(60);
  });
});

describe("asset switch", () => {
  it("is on by default", () => {
    expect(assetsEnabled("")).toBe(true);
    expect(assetsEnabled("?stats=1")).toBe(true);
  });

  it("is off only for ?assets=procedural", () => {
    expect(assetsEnabled("?assets=procedural")).toBe(false);
    expect(assetsEnabled("?assets=glb")).toBe(true);
  });
});
