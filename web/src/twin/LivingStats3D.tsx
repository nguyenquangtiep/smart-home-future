import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Light, Mesh, PointLight, SpotLight } from "three";

/** Counters the inspection probe reads from the page. Only written when the URL asks for them (?stats=1). */
export interface LivingRenderStats {
  frames: number;
  /** Time of the first rendered frame, from page load in milliseconds. */
  firstFrameMs: number | null;
  /** Draw calls and triangles of the most recent frame. */
  drawCalls: number;
  triangles: number;
  textures: number;
  geometries: number;
  /** Unique geometries referenced by meshes in the scene graph right now (renderer-independent). */
  sceneGeometries: number;
  /** Meshes in the scene graph right now. */
  sceneMeshes: number;
  programs: number;
  /** Visible lights with a non-zero intensity right now, and how many of them are spot and point lights. */
  activeLights: number;
  activeSpotLights: number;
  activePointLights: number;
  /** Active lights that cast shadows. Each one costs a shadow render pass. */
  shadowPasses: number;
  /** Recent frame-to-frame intervals in milliseconds (last 600 frames). */
  frameTimes: number[];
}

declare global {
  interface Window {
    __livingStats?: LivingRenderStats;
  }
}

/** True when the page was opened with ?stats=1. Homeowners never see this; it is for measurement only. */
export function statsRequested(): boolean {
  return typeof window !== "undefined" && new URLSearchParams(window.location.search).get("stats") === "1";
}

const MAX_SAMPLES = 600;

/** Whether a light is drawn: it and all its ancestors are visible, and its intensity is not zero. */
function isLightInUse(light: Light): boolean {
  let node: Light["parent"] = light;
  while (node !== null) {
    if (!node.visible) return false;
    node = node.parent;
  }
  return light.intensity > 0;
}

/** Records renderer counters and frame intervals each frame. Renders nothing. */
export function LivingStats3D() {
  const gl = useThree((state) => state.gl);
  const scene = useThree((state) => state.scene);
  const previous = useRef<number | null>(null);

  useEffect(() => {
    gl.info.autoReset = false;
    window.__livingStats = {
      frames: 0,
      firstFrameMs: null,
      drawCalls: 0,
      triangles: 0,
      textures: 0,
      geometries: 0,
      sceneGeometries: 0,
      sceneMeshes: 0,
      programs: 0,
      activeLights: 0,
      activeSpotLights: 0,
      activePointLights: 0,
      shadowPasses: 0,
      frameTimes: [],
    };
    return () => {
      delete window.__livingStats;
      gl.info.autoReset = true;
    };
  }, [gl]);

  useFrame(() => {
    const stats = window.__livingStats;
    if (stats === undefined) return;
    const now = performance.now();
    if (stats.firstFrameMs === null) stats.firstFrameMs = now;
    if (previous.current !== null) {
      stats.frameTimes.push(now - previous.current);
      if (stats.frameTimes.length > MAX_SAMPLES) stats.frameTimes.shift();
    }
    previous.current = now;
    stats.frames += 1;
    // With autoReset off, gl.info.render sums every render() call since the last sample. Reading it
    // with the default autoReset gave only the last call (a small environment-map face pass).
    stats.drawCalls = gl.info.render.calls;
    stats.triangles = gl.info.render.triangles;
    gl.info.reset();
    stats.textures = gl.info.memory.textures;
    stats.geometries = gl.info.memory.geometries;
    stats.programs = gl.info.programs?.length ?? 0;
    const geometryIds = new Set<string>();
    let meshes = 0;
    let lights = 0;
    let spots = 0;
    let points = 0;
    let shadows = 0;
    scene.traverse((node) => {
      if (node instanceof Light) {
        // A light counts only when the renderer would use it: it is visible and its intensity is not zero.
        if (!isLightInUse(node)) return;
        lights += 1;
        if (node instanceof SpotLight) spots += 1;
        if (node instanceof PointLight) points += 1;
        if (node.castShadow) shadows += 1;
        return;
      }
      if (!(node instanceof Mesh)) return;
      meshes += 1;
      geometryIds.add(node.geometry.uuid);
    });
    stats.activeLights = lights;
    stats.activeSpotLights = spots;
    stats.activePointLights = points;
    stats.shadowPasses = shadows;
    stats.sceneGeometries = geometryIds.size;
    stats.sceneMeshes = meshes;
  });

  return null;
}
