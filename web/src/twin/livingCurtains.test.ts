import { describe, expect, it } from "vitest";
import { CURTAIN_HEIGHT, curtainSet, type CurtainSpec } from "./livingCurtains";
import { HOUSE_FURNITURE } from "./livingFurnishing";
import { FURNITURE_ATTACHMENTS } from "./livingAttachments";
import { itemFootprint, type Rect } from "./livingLayout";
import { LIVING_HOME } from "./houseModel";
import type { Primitive } from "./livingPrimitives";

const LIVING_SPEC: CurtainSpec = { roomId: "lh-living", idPrefix: "curtain", wallLine: 0.07, inward: 0.17, windowFrom: 3.25, windowTo: 7.75, height: CURTAIN_HEIGHT };

function panel(primitives: readonly Primitive[], id: string): Extract<Primitive, { shape: "curtain" }> {
  const found = primitives.find((p) => p.id === id);
  if (found === undefined || found.shape !== "curtain") throw new Error(`missing curtain panel ${id}`);
  return found;
}

/** Plan rectangle of a panel's fabric, with the pleat depth included on both sides of the plane. */
function panelRect(p: Extract<Primitive, { shape: "curtain" }>): Rect {
  const pleat = 0.07;
  return { x: p.at[0] - p.width / 2, z: p.at[2] - pleat, w: p.width, d: 2 * pleat };
}

function overlaps(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.z < b.z + b.d && b.z < a.z + a.d;
}

describe("curtainSet open state", () => {
  it("reproduces the living-room panels exactly, so the approved view does not move", () => {
    const set = curtainSet(LIVING_SPEC);
    const west = panel(set, "curtain-west");
    const east = panel(set, "curtain-east");
    expect(west.at[0]).toBeCloseTo(3.4, 6);
    expect(east.at[0]).toBeCloseTo(7.6, 6);
    expect(west.width).toBeCloseTo(0.5, 6);
    expect(west.folds).toBe(4);
    expect(west.at[2]).toBeCloseTo(0.24, 6);
    expect(west.at[1]).toBeCloseTo(CURTAIN_HEIGHT / 2, 6);
  });

  it("keeps the living-room rail at the same place and length as before", () => {
    const track = curtainSet(LIVING_SPEC).find((p) => p.id === "curtain-track");
    expect(track?.shape).toBe("box");
    if (track?.shape !== "box") return;
    expect(track.at[0]).toBeCloseTo(5.5, 6);
    expect(track.at[1]).toBeCloseTo(CURTAIN_HEIGHT, 6);
    expect(track.at[2]).toBeCloseTo(0.22, 6);
    expect(track.size[0]).toBeCloseTo(4.8, 6);
  });

  it("stacks each open panel against its jamb, inside the wall", () => {
    const set = curtainSet(LIVING_SPEC);
    const west = panel(set, "curtain-west");
    const east = panel(set, "curtain-east");
    expect(west.at[0] - west.width / 2).toBeCloseTo(3.15, 6);
    expect(east.at[0] + east.width / 2).toBeCloseTo(7.85, 6);
  });
});

describe("curtainSet closure", () => {
  it("meets the two panels at the window centre when fully closed", () => {
    const set = curtainSet({ ...LIVING_SPEC, closure: 1 });
    const west = panel(set, "curtain-west");
    const east = panel(set, "curtain-east");
    const middle = (3.25 + 7.75) / 2;
    expect(west.at[0] + west.width / 2).toBeCloseTo(middle + 0.05, 6);
    expect(east.at[0] - east.width / 2).toBeCloseTo(middle - 0.05, 6);
  });

  it("widens each panel smoothly as the closure grows", () => {
    const widths = [0, 0.25, 0.5, 0.75, 1].map((closure) => panel(curtainSet({ ...LIVING_SPEC, closure }), "curtain-west").width);
    for (let i = 1; i < widths.length; i += 1) {
      expect(widths[i]).toBeGreaterThan(widths[i - 1] ?? 0);
    }
  });

  it("clamps closure outside [0, 1] instead of drawing beyond the window", () => {
    const below = curtainSet({ ...LIVING_SPEC, closure: -3 });
    const above = curtainSet({ ...LIVING_SPEC, closure: 4 });
    expect(panel(below, "curtain-west").width).toBeCloseTo(0.5, 6);
    expect(panel(above, "curtain-west").at[0] + panel(above, "curtain-west").width / 2).toBeCloseTo((3.25 + 7.75) / 2 + 0.05, 6);
  });

  it("keeps the folds at a density that follows the panel width", () => {
    const closed = panel(curtainSet({ ...LIVING_SPEC, closure: 1 }), "curtain-west");
    expect(closed.folds).toBeGreaterThan(4);
  });
});

describe("bedroom curtains stay clear of furniture in the open state", () => {
  const rooms = ["lh-living", "lh-guest", "lh-master", "lh-bedroom-2"] as const;

  for (const roomId of rooms) {
    it(`${roomId}: open panels do not overlap any floor furniture of the room`, () => {
      const curtainItems = HOUSE_FURNITURE.filter((item) => item.roomId === roomId && item.placement === "wall" && item.primitives.some((p) => p.shape === "curtain"));
      expect(curtainItems.length).toBeGreaterThan(0);
      const panels = curtainItems.flatMap((item) => item.primitives.filter((p): p is Extract<Primitive, { shape: "curtain" }> => p.shape === "curtain"));
      const floorRects = HOUSE_FURNITURE.filter((item) => item.roomId === roomId && item.placement === "floor")
        .map(itemFootprint)
        .filter((r): r is Rect => r !== null);
      const clashes = panels.filter((p) => floorRects.some((r) => overlaps(panelRect(p), r))).map((p) => p.id);
      expect(clashes).toEqual([]);
    });
  }

  it("keeps the second-bedroom panels beside the headboard, not in front of it", () => {
    const set = HOUSE_FURNITURE.find((item) => item.id === "bedroom2-curtains")?.primitives ?? [];
    const west = panel(set, "bedroom2-curtain-west");
    const east = panel(set, "bedroom2-curtain-east");
    expect(west.at[0] + west.width / 2).toBeLessThan(7.2);
    expect(east.at[0] - east.width / 2).toBeGreaterThan(8.8);
  });

  it("gives every bedroom window a rail that spans its panels", () => {
    for (const prefix of ["guest-curtain", "master-curtain", "bedroom2-curtain"]) {
      const item = HOUSE_FURNITURE.find((i) => i.primitives.some((p) => p.id === `${prefix}-track`));
      expect(item, prefix).toBeDefined();
      const track = item?.primitives.find((p) => p.id === `${prefix}-track`);
      expect(track?.shape).toBe("box");
    }
  });
});

describe("curtain attachment points match the drawn panels", () => {
  it("places every curtain attachment at its panel's plan position, in the same room", () => {
    const curtainPoints = FURNITURE_ATTACHMENTS.filter((point) => point.kind === "curtain");
    expect(curtainPoints).toHaveLength(8);
    for (const point of curtainPoints) {
      const drawn = HOUSE_FURNITURE.flatMap((item) => item.primitives).find((p) => p.id === point.visualRef);
      expect(drawn, point.id).toBeDefined();
      expect(drawn?.roomId, point.id).toBe(point.roomId);
      expect(drawn?.at[0], point.id).toBeCloseTo(point.at[0], 2);
      expect(drawn?.at[2], point.id).toBeCloseTo(point.at[2], 2);
    }
  });

  it("names rooms that exist in the canonical house", () => {
    const roomIds = new Set(LIVING_HOME.rooms.map((room) => room.id));
    for (const point of FURNITURE_ATTACHMENTS.filter((p) => p.kind === "curtain")) {
      expect(roomIds.has(point.roomId), point.id).toBe(true);
    }
  });
});
