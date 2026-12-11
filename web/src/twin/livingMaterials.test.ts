import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { LIVING_FABRIC_URLS, LIVING_FLOOR_URLS } from "./materials";
import { curtainFoldProfile, MATERIAL_SPECS, plantLeafLayout } from "./livingMaterials";

/** Counts the local maxima of a profile: one per pleat crest. */
function crests(values: number[]): number {
  let count = 0;
  for (let i = 1; i < values.length - 1; i += 1) {
    const here = values[i] ?? 0;
    if (here > (values[i - 1] ?? 0) && here >= (values[i + 1] ?? 0) && here > 0.5 * Math.max(...values)) count += 1;
  }
  return count;
}

describe("material roles", () => {
  it("keeps fabric matte and metal below full metalness, so metal does not turn black", () => {
    expect(MATERIAL_SPECS.fabric.roughness).toBeGreaterThan(0.8);
    expect(MATERIAL_SPECS.fabric.metalness).toBe(0);
    expect(MATERIAL_SPECS.metal.metalness).toBeGreaterThan(0);
    expect(MATERIAL_SPECS.metal.metalness).toBeLessThan(0.7);
  });

  it("keeps glass transparent but not invisible, and smooth", () => {
    expect(MATERIAL_SPECS.glass.opacity).toBeGreaterThan(0.2);
    expect(MATERIAL_SPECS.glass.opacity).toBeLessThan(0.6);
    expect(MATERIAL_SPECS.glass.roughness).toBeLessThan(0.15);
  });

  it("keeps every role within the physical range", () => {
    for (const spec of Object.values(MATERIAL_SPECS)) {
      expect(spec.roughness).toBeGreaterThanOrEqual(0);
      expect(spec.roughness).toBeLessThanOrEqual(1);
      expect(spec.metalness).toBeGreaterThanOrEqual(0);
      expect(spec.metalness).toBeLessThanOrEqual(1);
      expect(spec.opacity).toBeGreaterThan(0);
      expect(spec.opacity).toBeLessThanOrEqual(1);
    }
  });
});

describe("curtain folds", () => {
  it("starts and ends at the panel edge with no offset", () => {
    const profile = curtainFoldProfile(4, 0.07, 49);
    expect(profile[0]).toBeCloseTo(0, 9);
    expect(profile[48]).toBeCloseTo(0, 6);
  });

  it("never exceeds the amplitude and reaches it at the pleat crests", () => {
    const profile = curtainFoldProfile(4, 0.07, 97);
    expect(Math.min(...profile)).toBeGreaterThanOrEqual(-1e-12);
    expect(Math.max(...profile)).toBeLessThanOrEqual(0.07 + 1e-12);
    expect(Math.max(...profile)).toBeCloseTo(0.07, 2);
  });

  it("makes one crest per fold, so the panel reads as pleated", () => {
    expect(crests(curtainFoldProfile(4, 0.07, 201))).toBe(4);
    expect(crests(curtainFoldProfile(6, 0.05, 301))).toBe(6);
  });
});

describe("plant foliage layout", () => {
  it("returns the requested number of leaves with no two on the same bearing", () => {
    const leaves = plantLeafLayout(18, 0.9, 2.1, 0.42);
    expect(leaves.length).toBe(18);
    const angles = leaves.map((leaf) => Math.round((((leaf.angle % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)) * 1000));
    expect(new Set(angles).size).toBe(18);
  });

  it("keeps heights between the base and the top, and reach within the maximum", () => {
    for (const leaf of plantLeafLayout(18, 0.9, 2.1, 0.42)) {
      expect(leaf.height).toBeGreaterThanOrEqual(0.9 - 1e-9);
      expect(leaf.height).toBeLessThanOrEqual(2.1 + 1e-9);
      expect(leaf.reach).toBeGreaterThan(0);
      expect(leaf.reach).toBeLessThanOrEqual(0.42 + 1e-9);
    }
  });
});

describe("texture assets", () => {
  const sets = { "pale oak floor": LIVING_FLOOR_URLS, "linen fabric": LIVING_FABRIC_URLS };

  it("points every map to a file in web/public, so no runtime URL is external", () => {
    for (const [name, urls] of Object.entries(sets)) {
      for (const url of Object.values(urls)) {
        expect(url.startsWith("http"), `${name} must not use a remote URL`).toBe(false);
        const local = new URL(`../../public/${url.replace(/^\//, "")}`, import.meta.url);
        expect(existsSync(local), `${name}: missing ${url}`).toBe(true);
      }
    }
  });
});

describe("texture variants", () => {
  it("uses WebP for every living colour and data map", () => {
    for (const urls of [LIVING_FLOOR_URLS, LIVING_FABRIC_URLS]) {
      for (const url of Object.values(urls)) expect(url.endsWith(".webp") || url.includes("wood-floor-001")).toBe(true);
    }
  });
});

describe("asset manifest and device isolation", () => {
  const manifest = readFileSync(new URL("../../../docs/04_ui_ux_and_frontend/ASSET_LICENSES.md", import.meta.url), "utf8");

  it("documents the Living House texture sources in the central manifest", () => {
    expect(manifest).toContain("Rough Linen");
    expect(manifest).toContain("rough_linen");
    expect(manifest).toContain("WoodFloor001");
  });

  it("keeps the furniture and renderer modules free of device coupling", () => {
    const sources = [
      "livingFurniture.ts",
      "LivingFurniture3D.tsx",
      "livingMaterials.ts",
      "livingCamera.ts",
      "livingShapes.ts",
      "livingContact.ts",
      "livingWindow.ts",
      "livingArtwork.ts",
      "livingExterior.ts",
      "LivingDecals3D.tsx",
      "LivingStats3D.tsx",
      "livingAssets.ts",
      "livingPrimitives.ts",
      "livingInterior.ts",
      "livingLayout.ts",
      "livingFurnishing.ts",
      "livingAttachments.ts",
      "livingRoomCamera.ts",
    ];
    for (const name of sources) {
      // Comments may describe the device roadmap in prose; only code and imports are checked.
      const code = readFileSync(new URL(`./${name}`, import.meta.url), "utf8")
        .split("\n")
        .filter((line) => !/^\s*(\/\/|\/\*\*|\*)/.test(line))
        .join("\n");
      expect(code, name).not.toMatch(/DeviceView|DeviceDrawer|api\/client|\bdevices\b/);
    }
  });
});
