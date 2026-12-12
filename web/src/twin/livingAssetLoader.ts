// Loads the custom GLB assets without Suspense. A file that cannot be fetched (HTTP 404, network error) or parsed
// (an HTML page served in its place, a truncated file) is an expected failure. It is recorded as failed, reported
// once as a warning with its path and reason, and the scene keeps the procedural twin. Any other error is a
// programming error: it is not caught here and stays visible.

import { useEffect, useSyncExternalStore } from "react";
import type { Group } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

export type AssetLoadState = { status: "pending" } | { status: "ready"; scene: Group } | { status: "failed"; reason: string };

export type AssetLoader = (url: string) => Promise<Group>;
export type AssetWarning = (message: string, detail: { asset: string; reason: string }) => void;

const PENDING: AssetLoadState = { status: "pending" };

/** Reason text for a rejected load. A browser network error carries no message, so it gets a fixed description. */
export function describeLoadError(error: unknown): string {
  if (error instanceof Error && error.message !== "") return error.message;
  if (typeof error === "string" && error !== "") return error;
  return "network or parse error";
}

/**
 * Cache of asset loads. Each URL is requested at most once; its state is then read by the renderer. The subscription
 * API matches React's useSyncExternalStore, so a component re-renders when its asset finishes loading.
 */
export function createAssetCache(load: AssetLoader, warn: AssetWarning) {
  const states = new Map<string, AssetLoadState>();
  const listeners = new Set<() => void>();
  let version = 0;

  const notify = (): void => {
    version += 1;
    listeners.forEach((listener) => listener());
  };

  return {
    request(url: string): void {
      if (states.has(url)) return;
      states.set(url, PENDING);
      load(url).then(
        (scene) => {
          states.set(url, { status: "ready", scene });
          notify();
        },
        (error: unknown) => {
          const reason = describeLoadError(error);
          states.set(url, { status: "failed", reason });
          warn("GLB asset unavailable; the procedural twin is shown instead.", { asset: url, reason });
          notify();
        },
      );
    },
    state(url: string): AssetLoadState {
      return states.get(url) ?? PENDING;
    },
    subscribe(listener: () => void): () => void {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    /** Changes whenever any asset changes state. Lets a component read several assets with one subscription. */
    version(): number {
      return version;
    },
  };
}

export type AssetCache = ReturnType<typeof createAssetCache>;

// Some Legacy furniture files are meshopt-compressed. Without the decoder GLTFLoader fails on them, so the loader
// registers it once for every asset it loads.
/** The GLTF loader used for every custom asset, with the meshopt decoder registered. */
export const createGltfLoader = (): GLTFLoader => new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

const gltfLoader = createGltfLoader();

/** The application's cache. It loads with GLTFLoader and warns on the console when an asset is unavailable. */
const appCache: AssetCache = createAssetCache(
  (url) => gltfLoader.loadAsync(url).then((gltf) => gltf.scene),
  (message, detail) => console.warn(`[living-assets] ${message}`, detail),
);

/**
 * The loaded state of several assets. Requests them once, and re-renders the caller when any of them changes.
 * Returns the states in the order of `urls`.
 */
export function useAssetStates(urls: readonly string[], cache: AssetCache = appCache): AssetLoadState[] {
  useEffect(() => {
    urls.forEach((url) => cache.request(url));
  }, [urls, cache]);
  useSyncExternalStore(cache.subscribe, cache.version, cache.version);
  return urls.map((url) => cache.state(url));
}
