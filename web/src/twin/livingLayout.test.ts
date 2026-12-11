import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { LIVING_ROOM_ITEMS, type FurnitureItem } from "./livingFurniture";
import { INTERIOR_ITEMS } from "./livingInterior";
import { doorZones, itemFootprint, rectsOverlap, validateInteriorLayout } from "./livingLayout";

const ALL_ITEMS: readonly FurnitureItem[] = [...LIVING_ROOM_ITEMS, ...INTERIOR_ITEMS];

function itemOf(id: string): FurnitureItem {
  const found = ALL_ITEMS.find((item) => item.id === id);
  if (found === undefined) throw new Error(`no item ${id}`);
  return found;
}

describe("furniture placement in the Living House", () => {
  it("has no layout issues", () => {
    const issues = validateInteriorLayout(LIVING_HOME, ALL_ITEMS);
    expect(issues.map((issue) => `${issue.code}: ${issue.message}`)).toEqual([]);
  });

  it("gives every furniture item a room that exists in the house", () => {
    const rooms = new Set([...LIVING_HOME.rooms.map((room) => room.id), ...LIVING_HOME.stairs.map((stair) => stair.id)]);
    for (const item of ALL_ITEMS) expect(rooms.has(item.roomId), item.id).toBe(true);
  });

  it("covers every functional space of the house with at least one item", () => {
    const covered = new Set(ALL_ITEMS.map((item) => item.roomId));
    for (const room of LIVING_HOME.rooms) expect(covered.has(room.id), room.id).toBe(true);
  });

  it("keeps the living room sofa and foyer door clear of each other", () => {
    const sofa = itemFootprint(itemOf("sofa"));
    expect(sofa).not.toBeNull();
    const foyerDoor = doorZones(LIVING_HOME).find((z) => z.subject.startsWith("door lh-foyer") && z.zone.x >= 2.9 && z.zone.x <= 3.9);
    expect(foyerDoor).toBeDefined();
    if (sofa !== null && foyerDoor !== undefined) expect(rectsOverlap(sofa, foyerDoor.zone)).toBe(false);
  });

  it("keeps every floor item at least a wall-thickness inside its room", () => {
    const issues = validateInteriorLayout(LIVING_HOME, ALL_ITEMS).filter((issue) => issue.code === "outside_room");
    expect(issues).toEqual([]);
  });

  it("gives every primitive a unique id across the whole house", () => {
    const ids = ALL_ITEMS.flatMap((item) => item.primitives.map((p) => p.id));
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("layout rules on a small synthetic case", () => {
  it("reports an overlap and a blocked door clearance", () => {
    const foyerEast = doorZones(LIVING_HOME).find((z) => z.subject.startsWith("door lh-foyer") && z.zone.x > 2.5);
    expect(foyerEast).toBeDefined();
    const blocker: FurnitureItem = {
      id: "test-blocker",
      roomId: "lh-foyer",
      placement: "floor",
      primitives: [],
      footprint: [2.4, 1.2, 0.6, 0.6],
    };
    const twin: FurnitureItem = { ...blocker, id: "test-twin", footprint: [2.5, 1.3, 0.6, 0.6] };
    const issues = validateInteriorLayout(LIVING_HOME, [blocker, twin]).map((issue) => issue.code);
    expect(issues).toContain("overlap");
    expect(issues).toContain("blocks_door");
  });

  it("reports an item that reaches outside its room", () => {
    const outside: FurnitureItem = { id: "test-outside", roomId: "lh-foyer", placement: "floor", primitives: [], footprint: [2.9, 2.9, 0.5, 0.5] };
    expect(validateInteriorLayout(LIVING_HOME, [outside]).map((issue) => issue.code)).toContain("outside_room");
  });

  it("reports an item with an unknown room", () => {
    const orphan: FurnitureItem = { id: "test-orphan", roomId: "lh-nowhere", placement: "floor", primitives: [], footprint: [0, 0, 0.2, 0.2] };
    expect(validateInteriorLayout(LIVING_HOME, [orphan]).map((issue) => issue.code)).toContain("unknown_room");
  });

  it("reports duplicate item ids", () => {
    const first = itemOf("rug");
    expect(validateInteriorLayout(LIVING_HOME, [first, first]).map((issue) => issue.code)).toContain("duplicate_id");
  });
});
