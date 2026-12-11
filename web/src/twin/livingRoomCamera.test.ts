import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { HOUSE_FURNITURE, floorElevation } from "./livingFurnishing";
import { ROOM_CAMERA_INSET, ROOM_EYE_HEIGHT, ROOM_FOV_DEGREES, roomInspectionPose, roomWindowPose } from "./livingRoomCamera";
import { WALL_THICKNESS } from "./layout";
import { itemFootprint } from "./livingLayout";
import { wallPieces } from "./livingGeometry";

const INTERIOR = LIVING_HOME.rooms.filter((room) => room.kind === "interior");

describe("window views of glazed rooms", () => {
  const GLAZED = INTERIOR.filter((room) =>
    wallPieces(LIVING_HOME, room.floorId).some((piece) => piece.roomId === room.id && piece.kind === "glass"),
  );

  it("gives every bedroom and the other glazed rooms with a clear far side a window view", () => {
    // Living room and study: furniture fills the far side, so the room keeps its corner view (documented limit).
    const withoutWindowView = GLAZED.filter((room) => roomWindowPose(LIVING_HOME, room.id, HOUSE_FURNITURE) === null).map((room) => room.id);
    expect(withoutWindowView.sort()).toEqual(["lh-living", "lh-study"]);
  });

  it("stands inside the room and aims through its glass at eye height", () => {
    for (const room of GLAZED) {
      const pose = roomWindowPose(LIVING_HOME, room.id, HOUSE_FURNITURE);
      if (pose === null) continue;
      const [x, z, w, d] = room.footprint;
      const [px, , pz] = pose.position;
      expect(px, room.id).toBeGreaterThan(x);
      expect(px, room.id).toBeLessThan(x + w);
      expect(pz, room.id).toBeGreaterThan(z);
      expect(pz, room.id).toBeLessThan(z + d);
      expect(pose.position[1] - floorElevation(LIVING_HOME, room.floorId), room.id).toBeCloseTo(ROOM_EYE_HEIGHT, 6);
      // The target sits on the centreline of the glass wall, so the view runs through the window.
      const glass = wallPieces(LIVING_HOME, room.floorId).find((piece) => piece.roomId === room.id && piece.kind === "glass");
      if (glass === undefined) throw new Error(`no glass for ${room.id}`);
      const [tx, , tz] = pose.target;
      const aimed = glass.along === "x" ? Math.abs(tz - glass.line) < 0.001 : Math.abs(tx - glass.line) < 0.001;
      expect(aimed, room.id).toBe(true);
    }
  });
});

describe("eye-level room cameras", () => {
  it("gives every interior room a pose", () => {
    for (const room of INTERIOR) expect(roomInspectionPose(LIVING_HOME, room.id, HOUSE_FURNITURE), room.id).not.toBeNull();
  });

  it("returns no pose for an outdoor room", () => {
    expect(roomInspectionPose(LIVING_HOME, "lh-garden", HOUSE_FURNITURE)).toBeNull();
    expect(roomInspectionPose(LIVING_HOME, "lh-balcony", HOUSE_FURNITURE)).toBeNull();
  });

  it("returns no pose for an unknown room", () => {
    expect(roomInspectionPose(LIVING_HOME, "lh-nowhere", HOUSE_FURNITURE)).toBeNull();
  });

  it("stands the camera inside the room, away from its walls, at eye height above its floor", () => {
    for (const room of INTERIOR) {
      const pose = roomInspectionPose(LIVING_HOME, room.id, HOUSE_FURNITURE);
      if (pose === null) continue;
      const [x, z, w, d] = room.footprint;
      const [px, py, pz] = pose.position;
      expect(px, room.id).toBeGreaterThan(x + WALL_THICKNESS);
      expect(px, room.id).toBeLessThan(x + w - WALL_THICKNESS);
      expect(pz, room.id).toBeGreaterThan(z + WALL_THICKNESS);
      expect(pz, room.id).toBeLessThan(z + d - WALL_THICKNESS);
      expect(py, room.id).toBeCloseTo(floorElevation(LIVING_HOME, room.floorId) + 1.5, 6);
    }
  });

  it("looks at the middle of the room", () => {
    for (const room of INTERIOR) {
      const pose = roomInspectionPose(LIVING_HOME, room.id, HOUSE_FURNITURE);
      if (pose === null) continue;
      const [x, z, w, d] = room.footprint;
      expect(pose.target[0]).toBeCloseTo(x + w / 2, 6);
      expect(pose.target[2]).toBeCloseTo(z + d / 2, 6);
    }
  });

  it("never stands inside a piece of floor furniture", () => {
    for (const room of INTERIOR) {
      const pose = roomInspectionPose(LIVING_HOME, room.id, HOUSE_FURNITURE);
      if (pose === null) continue;
      const [px, , pz] = pose.position;
      for (const item of HOUSE_FURNITURE.filter((i) => i.roomId === room.id)) {
        const rect = itemFootprint(item);
        if (rect === null) continue;
        const inside = px > rect.x && px < rect.x + rect.w && pz > rect.z && pz < rect.z + rect.d;
        expect(inside, `${room.id} camera inside ${item.id}`).toBe(false);
      }
    }
  });

  it("uses a field of view suited to a small room, and clipping planes that bracket it", () => {
    const pose = roomInspectionPose(LIVING_HOME, "lh-living", HOUSE_FURNITURE);
    expect(pose?.fov).toBe(ROOM_FOV_DEGREES);
    expect(pose?.near).toBeGreaterThan(0);
    expect(pose?.far).toBeGreaterThan(pose?.near ?? 0);
  });
});

describe("camera placement relative to doors", () => {
  it("chooses the clear corner that is farthest from the room's doors", () => {
    for (const room of INTERIOR) {
      const pose = roomInspectionPose(LIVING_HOME, room.id, HOUSE_FURNITURE);
      if (pose === null) continue;
      const doors = wallPieces(LIVING_HOME, room.floorId).filter((piece) => piece.roomId === room.id && piece.kind === "door");
      if (doors.length === 0) continue;
      const doorDistance = ([x, z]: [number, number]) =>
        Math.min(...doors.map((piece) => {
          const mid = (piece.from + piece.to) / 2;
          const [dx, dz] = piece.along === "x" ? [mid, piece.line] : [piece.line, mid];
          return Math.hypot(x - dx, z - dz);
        }));
      const [rx, rz, rw, rd] = room.footprint;
      const inset = WALL_THICKNESS + ROOM_CAMERA_INSET;
      const rects = HOUSE_FURNITURE.filter((item) => item.roomId === room.id).map(itemFootprint).filter((r) => r !== null);
      const corners: [number, number][] = [[rx + inset, rz + inset], [rx + rw - inset, rz + inset], [rx + inset, rz + rd - inset], [rx + rw - inset, rz + rd - inset]];
      const clear = corners.filter(([cx, cz]) => rects.every((r) => cx < r.x - 0.2 || cx > r.x + r.w + 0.2 || cz < r.z - 0.2 || cz > r.z + r.d + 0.2));
      const best = Math.max(...clear.map(doorDistance));
      const [px, , pz] = pose.position;
      expect(doorDistance([px, pz]), room.id).toBeCloseTo(best, 6);
    }
  });

  it("does not use the upper bathroom corner that sits beside the door wall", () => {
    const pose = roomInspectionPose(LIVING_HOME, "lh-wc-upper", HOUSE_FURNITURE);
    const besideDoor = Math.abs((pose?.position[0] ?? 0) - 0.59) < 0.01 && Math.abs((pose?.position[2] ?? 0) - 5.59) < 0.01;
    expect(besideDoor).toBe(false);
  });
});
