import type { AssetLoadState } from "./livingAssetLoader";

/** What a furniture piece draws: its GLB file, its procedural stand-in, or nothing while the file is loading. */
export type FurnitureView = "pending" | "model" | "fallback";

/**
 * A failed file (HTTP 404, invalid content) shows the procedural stand-in. It is not retried in the same page:
 * the cache keeps the failure, and a reload asks for the file again. A loading file draws nothing yet.
 */
export function furnitureView(state: AssetLoadState): FurnitureView {
  if (state.status === "ready") return "model";
  if (state.status === "failed") return "fallback";
  return "pending";
}
