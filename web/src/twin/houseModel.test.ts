import { describe, expect, it } from "vitest";
import { LIVING_HOME, roomsOnFloor, validateHouse, type HouseConfig } from "./houseModel";

const minimal: HouseConfig = {
  id: "h",
  name: "h",
  floors: [{ id: "f0", level: 0, elevation: 0, name: "F0" }],
  rooms: [{ id: "r1", floorId: "f0", name: "R1", kind: "interior", finish: "wood", footprint: [0, 0, 3, 3] }],
  stairs: [],
};

const codes = (house: HouseConfig) => validateHouse(house).map((issue) => issue.code);

describe("Living Home configuration", () => {
  it("is valid", () => {
    expect(validateHouse(LIVING_HOME)).toEqual([]);
  });

  it("has two floors and 10-15 functional spaces", () => {
    expect(LIVING_HOME.floors).toHaveLength(2);
    const functional = LIVING_HOME.rooms.length;
    expect(functional).toBeGreaterThanOrEqual(10);
    expect(functional).toBeLessThanOrEqual(15);
  });

  it("has the required ground-floor and upper-floor spaces", () => {
    const names = (floorId: string) => roomsOnFloor(LIVING_HOME, floorId).map((room) => room.name);
    expect(names("living-ground")).toEqual(
      expect.arrayContaining(["Sảnh vào", "Phòng khách", "Phòng ăn", "Bếp", "WC tầng trệt", "Sân vườn"]),
    );
    expect(names("living-upper")).toEqual(
      expect.arrayContaining(["Phòng ngủ chính", "Phòng ngủ thứ hai", "Phòng làm việc", "WC tầng lầu", "Hành lang", "Ban công"]),
    );
  });

  it("connects the floors with a stair", () => {
    expect(LIVING_HOME.stairs).toHaveLength(1);
    expect(LIVING_HOME.stairs[0]).toMatchObject({ fromFloorId: "living-ground", toFloorId: "living-upper" });
  });
});

describe("validateHouse", () => {
  it("accepts a minimal valid house", () => {
    expect(validateHouse(minimal)).toEqual([]);
  });

  it("reports duplicate identifiers across floors, rooms and stairs", () => {
    expect(codes({ ...minimal, rooms: [minimal.rooms[0]!, { ...minimal.rooms[0]!, footprint: [5, 5, 1, 1] }] })).toContain(
      "duplicate_id",
    );
    expect(codes({ ...minimal, floors: [minimal.floors[0]!, { ...minimal.floors[0]!, level: 1 }] })).toContain("duplicate_id");
  });

  it("rejects empty or non-finite room geometry", () => {
    const room = minimal.rooms[0]!;
    expect(codes({ ...minimal, rooms: [{ ...room, footprint: [0, 0, 0, 3] }] })).toContain("invalid_footprint");
    expect(codes({ ...minimal, rooms: [{ ...room, footprint: [0, 0, Number.NaN, 3] }] })).toContain("invalid_footprint");
  });

  it("rejects a room that refers to an unknown floor", () => {
    expect(codes({ ...minimal, rooms: [{ ...minimal.rooms[0]!, floorId: "missing" }] })).toContain("unknown_floor");
  });

  it("rejects overlapping interior rooms on the same floor", () => {
    const overlapping = { ...minimal.rooms[0]!, id: "r2", footprint: [1, 1, 3, 3] as const };
    expect(codes({ ...minimal, rooms: [minimal.rooms[0]!, overlapping] })).toContain("room_overlap");
  });

  it("allows an outdoor space to touch an interior room", () => {
    const balcony = { ...minimal.rooms[0]!, id: "r2", kind: "outdoor" as const, footprint: [3, 0, 2, 2] as const };
    expect(codes({ ...minimal, rooms: [minimal.rooms[0]!, balcony] })).not.toContain("room_overlap");
  });

  it("rejects a stair that joins an unknown or non-adjacent floor", () => {
    const upper = { id: "f2", level: 2, elevation: 6.4, name: "F2" };
    const floors = [minimal.floors[0]!, upper];
    expect(codes({ ...minimal, floors, stairs: [{ id: "s", fromFloorId: "f0", toFloorId: "f2", footprint: [0, 0, 1, 1] }] })).toContain(
      "floor_mismatch",
    );
    expect(codes({ ...minimal, stairs: [{ id: "s", fromFloorId: "f0", toFloorId: "nope", footprint: [0, 0, 1, 1] }] })).toContain(
      "unknown_floor",
    );
  });
});
