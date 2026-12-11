// Registry of custom 3D assets for the Living House. Each entry is a GLB built by web/blender/build_living_assets.py
// and placed in house coordinates, so it needs no transform. An asset replaces the procedural primitives whose
// ids start with one of its `replaces` prefixes. The procedural primitives stay in livingFurniture.ts: they are the
// fallback when a GLB fails to load, and the 2D plan keeps using them for placement.
//
// Pure module: no React, no WebGL. The renderer (LivingFurniture3D.tsx) decides what to draw.

import { LIVING_ROOM_FURNITURE, type Primitive, type Vec3 } from "./livingFurniture";

export type AssetId = "living-sofa-l" | "living-plant-indoor";

export interface AssetEntry {
  id: AssetId;
  /** Path under web/public, without the base URL. */
  path: string;
  /** Primitive id prefixes the asset replaces when it loads. */
  replaces: readonly string[];
  /** World-space bounds in house metres. Tests check them against the GLB accessors. */
  bounds: { min: Vec3; max: Vec3 };
  /** Triangle count of the exported file. Tests check it against the GLB. */
  triangles: number;
  /** Generator script in the repository, so the file can be rebuilt. */
  generator: string;
  /** Licence and origin, in plain words. Recorded in docs/04_ui_ux_and_frontend/ASSET_LICENSES.md. */
  license: string;
}

const CUSTOM_LICENCE =
  "Tự tạo cho dự án bằng script Blender trong repo. Không chứa tài sản bên thứ ba; Blender chỉ là công cụ, không đi kèm mã hay tài sản GPL trong tệp xuất.";

export const LIVING_ASSETS: readonly AssetEntry[] = [
  {
    id: "living-sofa-l",
    path: "models/living/sofa-l-silver.glb",
    replaces: ["sofa-"],
    bounds: { min: [4.549, 0, 1.041], max: [5.662, 1.37, 4.549] },
    triangles: 19320,
    generator: "web/blender/build_living_assets.py",
    license: CUSTOM_LICENCE,
  },
  {
    id: "living-plant-indoor",
    path: "models/living/plant-indoor.glb",
    replaces: ["plant-"],
    bounds: { min: [4.519, 0, 0.319], max: [5.359, 2.351, 1.109] },
    triangles: 1234,
    generator: "web/blender/build_living_assets.py",
    license: CUSTOM_LICENCE,
  },
];

/** True when the primitive id belongs to this asset. */
export function isReplacedBy(asset: AssetEntry, primitiveId: string): boolean {
  return asset.replaces.some((prefix) => primitiveId.startsWith(prefix));
}

/** The procedural primitives an asset stands in for. Used as its loading and error fallback. */
export function fallbackPrimitives(asset: AssetEntry, primitives: readonly Primitive[] = LIVING_ROOM_FURNITURE): Primitive[] {
  return primitives.filter((primitive) => isReplacedBy(asset, primitive.id));
}

/**
 * The primitives to draw directly: everything not replaced by a loaded asset. Primitives of an asset that is
 * not loaded (still loading, failed, or disabled) stay on screen as procedural geometry.
 */
export function proceduralPrimitives(loaded: ReadonlySet<AssetId>, primitives: readonly Primitive[] = LIVING_ROOM_FURNITURE): Primitive[] {
  return primitives.filter((primitive) => !LIVING_ASSETS.some((asset) => loaded.has(asset.id) && isReplacedBy(asset, primitive.id)));
}

/**
 * Whether assets are enabled. The default is on. `?assets=procedural` turns them off, so the procedural
 * geometry can be inspected and measured on its own (used for the before-and-after comparison).
 */
export function assetsEnabled(search: string): boolean {
  return new URLSearchParams(search).get("assets") !== "procedural";
}
