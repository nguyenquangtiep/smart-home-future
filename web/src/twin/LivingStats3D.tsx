import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";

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
  const previous = useRef<number | null>(null);

  useEffect(() => {
    window.__livingStats = {
      frames: 0,
      firstFrameMs: null,
      drawCalls: 0,
      triangles: 0,
      textures: 0,
      geometries: 0,
      programs: 0,
      frameTimes: [],
    };
    return () => {
      delete window.__livingStats;
    };
  }, []);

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
    stats.drawCalls = gl.info.render.calls;
    stats.triangles = gl.info.render.triangles;
    stats.textures = gl.info.memory.textures;
    stats.geometries = gl.info.memory.geometries;
    stats.programs = gl.info.programs?.length ?? 0;
  });

  return null;
}
