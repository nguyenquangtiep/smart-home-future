// Physically based (PBR) surface maps for the apartment. The image files live in public/textures
// and are listed with their origin in docs/04_ui_ux_and_frontend/ASSET_LICENSES.md.
import { useMemo } from "react";
import { useTexture } from "@react-three/drei";
import { RepeatWrapping, SRGBColorSpace, type Texture } from "three";

const BASE = import.meta.env.BASE_URL;

export interface PbrMaps {
  map: Texture;
  normalMap: Texture;
  roughnessMap: Texture;
}

interface PbrUrls {
  map: string;
  normalMap: string;
  roughnessMap: string;
}

/** Light oak flooring, ambientCG WoodFloor001 (CC0). */
export const WOOD_FLOOR_URLS: PbrUrls = {
  map: `${BASE}textures/wood-floor-001/color.jpg`,
  normalMap: `${BASE}textures/wood-floor-001/normalgl.jpg`,
  roughnessMap: `${BASE}textures/wood-floor-001/roughness.jpg`,
};

/** Interior plaster, ambientCG Plaster001 (CC0). */
export const PLASTER_URLS: PbrUrls = {
  map: `${BASE}textures/plaster-001/color.jpg`,
  normalMap: `${BASE}textures/plaster-001/normalgl.jpg`,
  roughnessMap: `${BASE}textures/plaster-001/roughness.jpg`,
};

/**
 * Loads the three maps of a material. Suspends until the images arrive, so callers wrap it in a
 * Suspense boundary with a flat-colour fallback. The colour map is sRGB; the others are linear data.
 */
export function usePbrMaps(urls: PbrUrls): PbrMaps {
  const loaded = useTexture({ map: urls.map, normalMap: urls.normalMap, roughnessMap: urls.roughnessMap });
  return useMemo(() => {
    loaded.map.colorSpace = SRGBColorSpace;
    loaded.map.wrapS = RepeatWrapping;
    loaded.map.wrapT = RepeatWrapping;
    loaded.normalMap.wrapS = RepeatWrapping;
    loaded.normalMap.wrapT = RepeatWrapping;
    loaded.roughnessMap.wrapS = RepeatWrapping;
    loaded.roughnessMap.wrapT = RepeatWrapping;
    return loaded;
  }, [loaded]);
}

/**
 * A copy of the maps that repeats `tilesX` by `tilesY` times across a surface. Copies share the
 * image data, so tiling a floor per room costs no extra download.
 */
export function tiledMaps(maps: PbrMaps, tilesX: number, tilesY: number): PbrMaps {
  const tile = (texture: Texture): Texture => {
    const copy = texture.clone();
    copy.repeat.set(tilesX, tilesY);
    copy.needsUpdate = true;
    return copy;
  };
  return { map: tile(maps.map), normalMap: tile(maps.normalMap), roughnessMap: tile(maps.roughnessMap) };
}
