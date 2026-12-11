import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { ATTACHMENT_CAPABILITIES, ATTACHMENT_KINDS, DEVICE_MARKER_REF, FURNITURE_ATTACHMENTS, KIND_CAPABILITIES, openingAttachments } from "./livingAttachments";
import { HOUSE_FURNITURE } from "./livingFurnishing";

const PRIMITIVE_IDS = new Set(HOUSE_FURNITURE.flatMap((item) => item.primitives.map((p) => p.id)));
const ROOM_IDS = new Set(LIVING_HOME.rooms.map((room) => room.id));

describe("smart-device attachment points", () => {
  it("refers only to rooms of the house and to visual parts that the scene draws", () => {
    for (const point of FURNITURE_ATTACHMENTS) {
      expect(ROOM_IDS.has(point.roomId), point.id).toBe(true);
      // A device marker is the one exception: the device layer draws it for a device with no model yet.
      const drawn = point.visualRef === DEVICE_MARKER_REF || PRIMITIVE_IDS.has(point.visualRef);
      expect(drawn, `${point.id} -> ${point.visualRef}`).toBe(true);
    }
  });

  it("marks only the devices that have no drawn model with the marker reference", () => {
    const markers = FURNITURE_ATTACHMENTS.filter((point) => point.visualRef === DEVICE_MARKER_REF).map((point) => point.id);
    expect(markers.sort()).toEqual(["att-living-climate", "att-living-motion", "att-master-ac", "att-study-fan"]);
  });

  it("has unique ids", () => {
    const all = [...FURNITURE_ATTACHMENTS, ...openingAttachments(LIVING_HOME)];
    expect(new Set(all.map((p) => p.id)).size).toBe(all.length);
  });

  it("uses only capabilities allowed for its kind", () => {
    for (const point of FURNITURE_ATTACHMENTS) {
      for (const capability of point.capabilities) expect(KIND_CAPABILITIES[point.kind], point.id).toContain(capability);
    }
    for (const capability of ATTACHMENT_CAPABILITIES) {
      expect(Object.values(KIND_CAPABILITIES).some((list) => list.includes(capability)), capability).toBe(true);
    }
  });

  it("places each point in its room", () => {
    for (const point of FURNITURE_ATTACHMENTS) {
      const room = LIVING_HOME.rooms.find((r) => r.id === point.roomId);
      expect(room, point.id).toBeDefined();
      const [x, z, w, d] = room?.footprint ?? [0, 0, 0, 0];
      expect(point.at[0] >= x - 0.01 && point.at[0] <= x + w + 0.01, point.id).toBe(true);
      expect(point.at[2] >= z - 0.01 && point.at[2] <= z + d + 0.01, point.id).toBe(true);
    }
  });

  it("gives every door and window an opening attachment in a known room", () => {
    const openings = openingAttachments(LIVING_HOME);
    expect(openings.some((p) => p.kind === "door")).toBe(true);
    expect(openings.some((p) => p.kind === "window")).toBe(true);
    for (const point of openings) expect(ROOM_IDS.has(point.roomId), point.id).toBe(true);
  });

  it("covers every kind it declares that has a visual part", () => {
    const kinds = new Set([...FURNITURE_ATTACHMENTS, ...openingAttachments(LIVING_HOME)].map((p) => p.kind));
    for (const kind of ATTACHMENT_KINDS) expect(kinds.has(kind), kind).toBe(true);
  });
});
