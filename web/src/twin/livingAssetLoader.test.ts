import { describe, expect, it, vi } from "vitest";
import { Group } from "three";
import { createAssetCache, createGltfLoader, describeLoadError } from "./livingAssetLoader";

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

describe("createAssetCache", () => {
  it("reports a loaded asset as ready and keeps its scene", async () => {
    const scene = new Group();
    const cache = createAssetCache(async () => scene, vi.fn());
    cache.request("/models/a.glb");
    expect(cache.state("/models/a.glb").status).toBe("pending");
    await flush();
    expect(cache.state("/models/a.glb")).toEqual({ status: "ready", scene });
  });

  it("records an expected failure, warns once with the path and the reason, and does not throw", async () => {
    const warn = vi.fn();
    const cache = createAssetCache(async () => {
      throw new Error("Couldn't load /models/missing.glb (404)");
    }, warn);
    cache.request("/models/missing.glb");
    await flush();
    expect(cache.state("/models/missing.glb")).toEqual({ status: "failed", reason: "Couldn't load /models/missing.glb (404)" });
    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn.mock.calls[0]?.[1]).toEqual({ asset: "/models/missing.glb", reason: "Couldn't load /models/missing.glb (404)" });
  });

  it("requests each URL once, even when it is asked for again", async () => {
    const load = vi.fn(async () => new Group());
    const cache = createAssetCache(load, vi.fn());
    cache.request("/models/a.glb");
    cache.request("/models/a.glb");
    await flush();
    cache.request("/models/a.glb");
    expect(load).toHaveBeenCalledTimes(1);
  });

  it("notifies subscribers and changes its version when an asset settles", async () => {
    const cache = createAssetCache(async () => new Group(), vi.fn());
    const listener = vi.fn();
    const unsubscribe = cache.subscribe(listener);
    const before = cache.version();
    cache.request("/models/a.glb");
    await flush();
    expect(listener).toHaveBeenCalled();
    expect(cache.version()).toBeGreaterThan(before);
    unsubscribe();
    listener.mockClear();
    cache.request("/models/b.glb");
    await flush();
    expect(listener).not.toHaveBeenCalled();
  });

  it("lets a programming error in the loader surface instead of hiding it as a failed asset", () => {
    const cache = createAssetCache(() => {
      throw new TypeError("loader misconfigured");
    }, vi.fn());
    expect(() => cache.request("/models/a.glb")).toThrow(TypeError);
  });
});

describe("describeLoadError", () => {
  it("uses the message of an Error and a fixed text for an empty network error", () => {
    expect(describeLoadError(new Error("404"))).toBe("404");
    expect(describeLoadError(new Error(""))).toBe("network or parse error");
    expect(describeLoadError({})).toBe("network or parse error");
  });
});

describe("createGltfLoader", () => {
  it("registers the meshopt decoder so compressed Legacy furniture files can be parsed", () => {
    expect(createGltfLoader().meshoptDecoder).toBeDefined();
  });
});
