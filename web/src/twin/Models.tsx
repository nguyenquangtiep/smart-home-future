import { useMemo, type ReactNode } from "react";
import type { Group, Mesh, MeshStandardMaterial } from "three";
import { furnitureView } from "./furnitureAsset";
import { useAssetStates, type AssetLoadState } from "./livingAssetLoader";

/**
 * Furniture from freely licensed glTF models (Poly Haven, CC0). Files live in public/models and are
 * listed with their origin in docs/04_ui_ux_and_frontend/ASSET_LICENSES.md.
 */
export const MODEL = {
  sofa: `${import.meta.env.BASE_URL}models/apartment/sofa_02.glb`,
  coffeeTable: `${import.meta.env.BASE_URL}models/apartment/modern_coffee_table_01.glb`,
  sideTable: `${import.meta.env.BASE_URL}models/apartment/side_table_01.glb`,
  /** Single GLB (Poly Haven potted_plant_02, CC0): simplified to 25% of vertices, WebP textures at 512 px. */
  plant: `${import.meta.env.BASE_URL}models/apartment/potted_plant_02.glb`,
} as const;

/**
 * The Legacy Home files. They are requested through the shared asset cache when a piece mounts, not at import
 * time: a preload that fails is an unhandled error, while a cached load failure is recorded and shown as a
 * procedural stand-in.
 */
export const LEGACY_MODEL_URLS: readonly string[] = Object.values(MODEL);

/**
 * Blender proof of concept (web/blender): the living room door. It is not loaded by default. Set
 * VITE_EXPERIMENT_BLENDER_DOOR=true at build time to render it. The procedural door is the default.
 */
export const BLENDER_DOOR_EXPERIMENT = import.meta.env.VITE_EXPERIMENT_BLENDER_DOOR === "true";
export const EXPERIMENT_MODEL = {
  livingDoor: `${import.meta.env.BASE_URL}models/experiments/door_living_room.glb`,
} as const;

interface Props {
  url: string;
  at: [number, number, number];
  /** Rotation around the vertical axis, in radians. */
  rotationY?: number;
  /** Replaces the file's texture and colour with a flat tint. */
  tint?: string;
  /** Drawn in place of the file when it failed to load. Positioned by the caller, in scene coordinates. */
  fallback: ReactNode;
}

/** One placed copy of a loaded scene. Materials are cloned so a tint never changes other copies. */
function placedCopy(scene: Group, tint: string | undefined): Group {
  const clone = scene.clone(true);
  clone.traverse((object) => {
    const mesh = object as Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    const source = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
    if (source === undefined) return;
    const material = source.clone() as MeshStandardMaterial;
    if (tint !== undefined) {
      // The file's texture is dark and would multiply the tint to black, so the tint replaces it.
      material.map = null;
      material.color.set(tint);
    }
    mesh.material = material;
  });
  return clone;
}

/**
 * A furniture piece from its GLB file. A file that cannot be fetched or parsed draws its procedural stand-in and
 * the rest of the scene is unaffected. The failure is kept for this page only; a reload requests the file again.
 */
export function GltfModel({ url, at, rotationY = 0, tint, fallback }: Props) {
  const urls = useMemo(() => [url], [url]);
  const [loaded] = useAssetStates(urls);
  const state: AssetLoadState = loaded ?? { status: "pending" };
  const copy = useMemo(() => (state.status === "ready" ? placedCopy(state.scene, tint) : null), [state, tint]);
  const view = furnitureView(state);
  if (view === "model" && copy !== null) {
    return <primitive object={copy} position={at} rotation={[0, rotationY, 0]} />;
  }
  if (view === "fallback") return <>{fallback}</>;
  return null;
}

/** Notice for the Legacy Home page: how many of its furniture files failed. Hidden when all loaded or are loading. */
export function LegacyAssetNotice() {
  const states = useAssetStates(LEGACY_MODEL_URLS);
  const failed = states.filter((state) => state.status === "failed").length;
  if (failed === 0) return null;
  return (
    <p className="page-note" role="status">
      {failed} mô hình nội thất không tải được, nên đang dùng hình thay thế đơn giản. Tải lại trang để thử tải lại.
    </p>
  );
}
