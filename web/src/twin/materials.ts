// Physically based (PBR) surface maps for the apartment. The image files live in public/textures
// and are listed with their origin in docs/04_ui_ux_and_frontend/ASSET_LICENSES.md.
import { useMemo } from "react";
import { useTexture } from "@react-three/drei";
import { CanvasTexture, RepeatWrapping, SRGBColorSpace, type Texture } from "three";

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

/** Woven linen for upholstery, cushions, rug and curtains, Poly Haven Rough Linen (CC0). */
export const LIVING_FABRIC_URLS: PbrUrls = {
  map: `${BASE}textures/living/rough-linen/color.jpg`,
  normalMap: `${BASE}textures/living/rough-linen/normalgl.jpg`,
  roughnessMap: `${BASE}textures/living/rough-linen/roughness.jpg`,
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

/**
 * Canvas filter that turns a colour map neutral grey and lifts it to a pale tone. Applied in code so the
 * CC0 source files stay unchanged; the Living House needs grey, not the warm or blue cast of the originals.
 */
export const NEUTRAL_LIVING_FILTER = "grayscale(1) brightness(1.18) contrast(0.92)";

/** Pale ash tone for the wood floor: lighter than the fabric so the floor does not read as concrete. */
export const PALE_FLOOR_FILTER = "grayscale(1) brightness(1.4) contrast(0.85)";

const neutralCache = new WeakMap<Texture, Texture>();

/**
 * The colour map drawn through `filter` onto a canvas, cached per source texture. The normal and
 * roughness maps are data, not colour, so they are returned unchanged.
 */
export function neutralizedMaps(maps: PbrMaps, filter: string = NEUTRAL_LIVING_FILTER): PbrMaps {
  const cached = neutralCache.get(maps.map);
  if (cached !== undefined) return { ...maps, map: cached };
  const source = maps.map.image as CanvasImageSource & { width: number; height: number };
  const canvas = document.createElement("canvas");
  canvas.width = source.width;
  canvas.height = source.height;
  const context = canvas.getContext("2d");
  if (context === null) return maps;
  context.filter = filter;
  context.drawImage(source, 0, 0);
  const neutral = new CanvasTexture(canvas);
  neutral.colorSpace = SRGBColorSpace;
  neutral.wrapS = RepeatWrapping;
  neutral.wrapT = RepeatWrapping;
  neutralCache.set(maps.map, neutral);
  return { ...maps, map: neutral };
}
