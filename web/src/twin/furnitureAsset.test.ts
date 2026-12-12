import { describe, expect, it } from "vitest";
import { Group } from "three";
import { furnitureView } from "./furnitureAsset";

describe("furnitureView", () => {
  it("shows nothing while the file loads", () => {
    expect(furnitureView({ status: "pending" })).toBe("pending");
  });

  it("shows the file once it is ready", () => {
    expect(furnitureView({ status: "ready", scene: new Group() })).toBe("model");
  });

  it("shows the procedural stand-in when the file failed, with its reason kept out of the view", () => {
    expect(furnitureView({ status: "failed", reason: "HTTP 404" })).toBe("fallback");
  });
});
