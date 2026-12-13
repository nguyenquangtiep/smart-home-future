import { useEffect, useState } from "react";
// Presentation-only motion for Living Home curtains. A confirmed backend position sets a target closure; the panel
// eases its drawn closure toward that target over a few frames. The drawn value is never sent back to the backend and
// never replaces a confirmed value: it exists only between frames, and the next confirmed target always wins.
//
// Pure functions, so the rules are tested without WebGL. The renderer calls them from its frame loop.

/**
 * Exponential approach rate in 1/second. At 5 the gap shrinks to 2 % of its start in about 0.8 s, and a full
 * closed-to-open move settles to the threshold in about 1.2 s.
 */
export const CURTAIN_MOTION_RATE = 5;
/** Closure gap below which the drawn value snaps to the target and the animation stops requesting frames. */
export const CURTAIN_SETTLE_EPSILON = 0.002;
/**
 * Largest time step applied in one frame, in seconds. The canvas draws on demand, so the first frame after an idle gap
 * can report several seconds. Without this cap that frame would jump straight to the target, and the move would not be
 * visible. With it, a move is spread over several frames, however long the idle gap was.
 */
export const CURTAIN_MAX_FRAME_STEP = 0.1;

/**
 * Moves a drawn closure one frame toward its confirmed target. With reduced motion, or when the gap is already below
 * the settle threshold, the target is reached at once. A non-finite delta keeps the current value, so a broken clock
 * cannot push a panel off its target.
 */
export function approachClosure(current: number, target: number, deltaSeconds: number, reducedMotion: boolean): number {
  if (reducedMotion) return target;
  if (!Number.isFinite(deltaSeconds) || deltaSeconds < 0) return current;
  const gap = target - current;
  if (Math.abs(gap) < CURTAIN_SETTLE_EPSILON) return target;
  const step = 1 - Math.exp(-Math.min(deltaSeconds, CURTAIN_MAX_FRAME_STEP) * CURTAIN_MOTION_RATE);
  const next = current + gap * step;
  return Math.abs(target - next) < CURTAIN_SETTLE_EPSILON ? target : next;
}

/** True when the drawn closure has reached its target and no further frames are needed for this panel. */
export function isClosureSettled(current: number, target: number): boolean {
  return Math.abs(target - current) < CURTAIN_SETTLE_EPSILON;
}

/**
 * The curtain panels that cover the living-room window, by panel id. They match the id prefix of the living curtain
 * set (livingFurniture.ts, "curtain"), so only these panels drive the living window light.
 */
export const LIVING_WINDOW_PANEL_IDS: readonly string[] = ["curtain-west", "curtain-east"];

/** True when the user asked the system to reduce motion. Missing matchMedia (tests, old browsers) means no preference. */
export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Live reduced-motion flag. Follows changes to the system setting while the page is open, so an animation that is
 * already running stops when the owner turns reduced motion on.
 */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return reduced;
}

/**
 * How open a window is, from 0 (fully covered) to 1 (fully open), for a drawn closure in [0, 1]. A closure outside
 * that range is clamped, so a bad value cannot make daylight negative or stronger than the open window.
 */
export function panelOpenness(closure: number): number {
  if (!Number.isFinite(closure)) return 1;
  return 1 - Math.min(1, Math.max(0, closure));
}

/**
 * The daylight openness of one window set: the average openness of its panels. With no panels, the window is treated
 * as open, which keeps the approved look when no curtain information exists.
 */
export function windowOpenness(closures: readonly number[]): number {
  if (closures.length === 0) return 1;
  const total = closures.reduce((sum, closure) => sum + panelOpenness(closure), 0);
  return total / closures.length;
}
