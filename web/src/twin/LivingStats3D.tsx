import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Mesh } from "three";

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
    scene.traverse((node) => {
      if (!(node instanceof Mesh)) return;
      meshes += 1;
      geometryIds.add(node.geometry.uuid);
    });
    stats.sceneGeometries = geometryIds.size;
    stats.sceneMeshes = meshes;
  });

  return null;
}
