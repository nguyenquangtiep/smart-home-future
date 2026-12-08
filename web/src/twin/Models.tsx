import { useMemo } from "react";
import { useGLTF } from "@react-three/drei";
import type { Mesh, MeshStandardMaterial } from "three";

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

Object.values(MODEL).forEach((url) => useGLTF.preload(url));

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
}

/** One placed copy of a model. Materials are cloned so a tint never changes other copies. */
export function GltfModel({ url, at, rotationY = 0, tint }: Props) {
  const { scene } = useGLTF(url);
  const copy = useMemo(() => {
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
  }, [scene, tint]);
  return <primitive object={copy} position={at} rotation={[0, rotationY, 0]} />;
}
