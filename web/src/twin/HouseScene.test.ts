import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// WebGL does not run in the node test environment, so this guards the source instead. The browser
// check is web/qa/session-switch-3d.mjs.
const source = readFileSync(new URL("./HouseScene.tsx", import.meta.url), "utf8");

describe("3D labels mount into a fixed layer", () => {
  it("passes the stable label layer to every drei Html", () => {
    // Without it, Html follows R3F's events.connected, which changes during teardown, and removes
    // its element twice when the session view unmounts (role switch, sign-out).
    const htmlTags = source.match(/<Html\b[^>]*>/gs) ?? [];
    expect(htmlTags.length).toBeGreaterThan(0);
    for (const tag of htmlTags) expect(tag).toContain("portal={labelLayer}");
    expect(source).toContain('className="stage__labels"');
  });
});
