import { describe, expect, it } from "vitest";
import type { CapabilityView, CommandStatus, DeviceView } from "../api/types";
import type { TrackedCommand } from "../home/commandTracking";
import contract from "./livingHomeContract.json";
import { LIVING_HOME } from "./houseModel";
import { FURNITURE_ATTACHMENTS, openingAttachments } from "./livingAttachments";
import {
  activeSessionHome,
  confirmedCurtainClosures,
  heldCurtainClosures,
  livingBindings,
  markerStateOf,
  sceneMarkers,
  LIVING_HOME_ID,
} from "./livingDevices";
import { MARKER_LABEL } from "./livingMarkers";

const CAPABILITY: CapabilityView = {
  kind: "on_off",
  status: "confirmed",
  value: false,
  source: "simulated",
  observed_at: null,
  pending_value: null,
  pending_command_id: null,
  quality_reason: null,
};

function device(overrides: Partial<DeviceView> & { id: string }): DeviceView {
  return {
    name: "Đèn",
    type: "light",
    room_id: "lh-living",
    manufacturer: "Simulator",
    model: "sim",
    gateway: "gw-home-living",
    placement: null,
    connectivity: "online",
    last_seen: null,
    capabilities: [CAPABILITY],
    ...overrides,
  };
}

function command(overrides: Partial<TrackedCommand> & { id: string; status: TrackedCommand["status"] }): TrackedCommand {
  return {
    deviceId: "lh-light-living-ceiling",
    capability: "on_off",
    value: true,
    reasonCodes: [],
    reasonMessages: [],
    verification: null,
    verifiedValue: null,
    updatedAt: "2026-06-01T10:00:00Z",
    confirmationExpiresAt: null,
    ...overrides,
  };
}

type RawContract = { homeId: string; devices: { id: string; roomId: string; name: string; type: string; capabilities: string[]; attachments: string[]; at: number[] }[] };
const RAW: RawContract = contract;
function first<T>(items: readonly T[]): T {
  const item = items[0];
  if (item === undefined) throw new Error("empty list");
  return item;
}

const cloneWith = (edit: (raw: RawContract) => void): RawContract => {
  const copy: RawContract = JSON.parse(JSON.stringify(RAW));
  edit(copy);
  return copy;
};

describe("Living Home contract binding", () => {
  it("binds every generated device to a registered attachment with no problems", () => {
    const { bindings, problems } = livingBindings();
    expect(problems).toEqual([]);
    expect(bindings).toHaveLength(RAW.devices.length);
    expect(bindings.every((binding) => binding.id.startsWith("lh-"))).toBe(true);
  });

  it("uses only rooms of the Living House", () => {
    const roomIds = new Set(LIVING_HOME.rooms.map((room) => room.id));
    for (const binding of livingBindings().bindings) expect(roomIds.has(binding.roomId), binding.id).toBe(true);
  });

  it("binds each curtain to both of its windows", () => {
    const curtain = livingBindings().bindings.find((binding) => binding.id === "lh-curtain-master");
    expect(curtain?.attachments).toEqual(["att-master-curtain-west", "att-master-curtain-east"]);
  });

  it("reports a contract whose homeId is not the Living Home", () => {
    const { problems } = livingBindings(cloneWith((raw) => { raw.homeId = "home-demo"; }));
    expect(problems).toContain("HOME_ID_MISMATCH:home-demo");
  });

  it("reports a duplicate device id", () => {
    const { problems } = livingBindings(cloneWith((raw) => { raw.devices.push(first(raw.devices)); }));
    expect(problems).toContain(`DUPLICATE_DEVICE:${first(RAW.devices).id}`);
  });

  it("reports an unknown attachment", () => {
    const { problems } = livingBindings(cloneWith((raw) => { first(raw.devices).attachments = ["att-missing"]; }));
    expect(problems).toContain(`UNKNOWN_ATTACHMENT:${first(RAW.devices).id}:att-missing`);
  });

  it("reports an attachment that is already used by another device", () => {
    const { problems } = livingBindings(cloneWith((raw) => { first(raw.devices.slice(1)).attachments = [...first(raw.devices).attachments]; }));
    expect(problems.some((problem) => problem.startsWith("DUPLICATE_ATTACHMENT:"))).toBe(true);
  });

  it("reports a device placed away from its attachment", () => {
    const { problems } = livingBindings(cloneWith((raw) => { first(raw.devices).at = [0.1, 0.1, 0.1]; }));
    expect(problems).toContain(`POSITION_MISMATCH:${first(RAW.devices).id}`);
  });

  it("accepts a curtain at the midpoint of its two windows and rejects it elsewhere", () => {
    const curtain = livingBindings().bindings.find((binding) => binding.id === "lh-curtain-master");
    expect(curtain?.at[0]).toBe(3);
    const { problems } = livingBindings(cloneWith((raw) => {
      const master = raw.devices.find((device) => device.id === "lh-curtain-master");
      if (master !== undefined) master.at = [2.4, 1.37, 0.24];
    }));
    expect(problems).toContain("POSITION_MISMATCH:lh-curtain-master");
  });

  it("accepts a lock at handle height on its door and rejects a lock below the floor", () => {
    expect(livingBindings().problems).not.toContain("POSITION_MISMATCH:lh-lock-front-door");
    const { problems } = livingBindings(cloneWith((raw) => {
      const lock = raw.devices.find((device) => device.id === "lh-lock-front-door");
      if (lock !== undefined) lock.at = [0.07, -0.5, 1.5];
    }));
    expect(problems).toContain("POSITION_MISMATCH:lh-lock-front-door");
  });

  it("reports a device whose room differs from its attachment room", () => {
    const { problems } = livingBindings(cloneWith((raw) => { first(raw.devices).roomId = "lh-kitchen"; }));
    expect(problems.some((problem) => problem.startsWith(`ROOM_MISMATCH:${first(RAW.devices).id}`))).toBe(true);
  });

  it("reports an unsupported backend capability", () => {
    const { problems } = livingBindings(cloneWith((raw) => { first(raw.devices).capabilities = ["colour_temperature"]; }));
    expect(problems).toContain(`UNSUPPORTED_CAPABILITY:${first(RAW.devices).id}:colour_temperature`);
  });

  it("reports a capability that the attachment cannot represent", () => {
    // A light on a window cannot be shown: the window offers open-close, not power.
    const { problems } = livingBindings(cloneWith((raw) => {
      first(raw.devices).attachments = ["att-master-curtain-west"];
      first(raw.devices).at = [3.0, 1.37, 0.24];
    }));
    expect(problems).toContain(`CAPABILITY_NOT_ATTACHABLE:${first(RAW.devices).id}:on_off`);
  });

  it("rejects a malformed contract instead of guessing", () => {
    expect(livingBindings({ homeId: "home-living" }).problems).toEqual(["CONTRACT_SHAPE_INVALID"]);
    expect(livingBindings(null).problems).toEqual(["CONTRACT_SHAPE_INVALID"]);
  });

  it("only refers to attachments that exist in the registry", () => {
    const ids = new Set([...FURNITURE_ATTACHMENTS, ...openingAttachments(LIVING_HOME)].map((point) => point.id));
    for (const binding of RAW.devices) for (const attachment of binding.attachments) expect(ids.has(attachment), attachment).toBe(true);
  });
});

describe("marker state", () => {
  it("is unregistered when the backend has no device for the binding", () => {
    expect(markerStateOf(undefined, [])).toBe("unregistered");
  });

  it("is offline when the device is offline", () => {
    expect(markerStateOf(device({ id: "d", connectivity: "offline" }), [])).toBe("offline");
  });

  it("shows the confirmed capability state, including the simulated source", () => {
    expect(markerStateOf(device({ id: "d" }), [])).toBe("confirmed");
    expect(markerStateOf(device({ id: "d", capabilities: [{ ...CAPABILITY, status: "simulated" }] }), [])).toBe("confirmed");
  });

  it("maps pending, stale and unknown capability states without inventing a confirmed one", () => {
    expect(markerStateOf(device({ id: "d", capabilities: [{ ...CAPABILITY, status: "pending" }] }), [])).toBe("pending");
    expect(markerStateOf(device({ id: "d", capabilities: [{ ...CAPABILITY, status: "stale" }] }), [])).toBe("stale");
    expect(markerStateOf(device({ id: "d", capabilities: [{ ...CAPABILITY, status: "unknown" }] }), [])).toBe("unknown");
  });

  it("shows an awaiting approval command as approval", () => {
    const commands = [command({ id: "c1", status: "awaiting_confirmation", deviceId: "d" })];
    expect(markerStateOf(device({ id: "d" }), commands)).toBe("approval");
  });

  it("shows an in-flight command as pending", () => {
    expect(markerStateOf(device({ id: "d" }), [command({ id: "c1", status: "dispatched", deviceId: "d" })])).toBe("pending");
  });

  it("shows each command outcome under its own state, so a denial is not reported as a device failure", () => {
    const expected = {
      rejected: "denied",
      cancelled: "cancelled",
      expired: "expired",
      failed: "failed",
      timed_out: "unverified",
      interrupted: "unverified",
    } as const;
    for (const [status, state] of Object.entries(expected)) {
      expect(markerStateOf(device({ id: "d" }), [command({ id: "c1", status: status as CommandStatus, deviceId: "d" })]), status).toBe(state);
    }
  });

  it("never shows a non-success outcome as confirmed", () => {
    for (const status of ["rejected", "cancelled", "expired", "failed", "timed_out", "interrupted"] as const) {
      expect(markerStateOf(device({ id: "d" }), [command({ id: "c1", status, deviceId: "d" })]), status).not.toBe("confirmed");
    }
  });

  it("keeps a denied or cancelled command apart from an execution failure", () => {
    const denied = markerStateOf(device({ id: "d" }), [command({ id: "c1", status: "rejected", deviceId: "d" })]);
    const cancelled = markerStateOf(device({ id: "d" }), [command({ id: "c1", status: "cancelled", deviceId: "d" })]);
    expect(denied).not.toBe("failed");
    expect(cancelled).not.toBe("failed");
    expect(MARKER_LABEL[denied]).not.toBe(MARKER_LABEL.failed);
    expect(MARKER_LABEL[cancelled]).not.toBe(MARKER_LABEL.failed);
  });

  it("uses the most recent command for the device only", () => {
    const commands = [
      command({ id: "old", status: "failed", deviceId: "d", updatedAt: "2026-06-01T09:00:00Z" }),
      command({ id: "new", status: "succeeded", deviceId: "d", updatedAt: "2026-06-01T11:00:00Z" }),
      command({ id: "other", status: "failed", deviceId: "other-device", updatedAt: "2026-06-01T12:00:00Z" }),
    ];
    expect(markerStateOf(device({ id: "d" }), commands)).toBe("confirmed");
  });
});

describe("scene markers", () => {
  it("creates one marker per binding with the contract name and a text state label", () => {
    const { bindings } = livingBindings();
    const markers = sceneMarkers(bindings, [], []);
    expect(markers).toHaveLength(bindings.length);
    expect(markers.every((marker) => marker.state === "unregistered")).toBe(true);
    expect(first(markers).stateLabel).toBe(MARKER_LABEL.unregistered);
    expect(first(markers).label).toBe(first(bindings).name);
  });

  it("shows the reported value next to the state, so a light that is on is visibly on", () => {
    const { bindings } = livingBindings();
    const lamp = first(bindings);
    const on = sceneMarkers([lamp], [device({ id: lamp.id, capabilities: [{ ...CAPABILITY, value: true }] })], []);
    const off = sceneMarkers([lamp], [device({ id: lamp.id, capabilities: [{ ...CAPABILITY, value: false }] })], []);
    expect(first(on).valueLabel).toBe("Bật");
    expect(first(off).valueLabel).toBe("Tắt");
    expect(first(sceneMarkers([lamp], [], [])).valueLabel).toBe("Chưa có dữ liệu");
  });

  it("does not let an unregistered device respond with a confirmed state", () => {
    const { bindings } = livingBindings();
    const markers = sceneMarkers(bindings, [device({ id: first(bindings).id })], []);
    expect(first(markers).state).toBe("confirmed");
    expect(markers.slice(1).every((marker) => marker.state === "unregistered")).toBe(true);
  });
});

describe("active home selection", () => {
  const homes = [{ id: "home-demo" }, { id: LIVING_HOME_ID }];

  it("uses the Living home only when it is chosen and listed", () => {
    expect(activeSessionHome(homes, true)?.id).toBe(LIVING_HOME_ID);
  });

  it("keeps the legacy home by default, even when the Living home is listed first", () => {
    expect(activeSessionHome([{ id: LIVING_HOME_ID }, { id: "home-demo" }], false)?.id).toBe("home-demo");
  });

  it("falls back to the legacy home when the Living home is not listed", () => {
    expect(activeSessionHome([{ id: "home-demo" }], true)?.id).toBe("home-demo");
  });

  it("returns nothing for an empty session", () => {
    expect(activeSessionHome([], true)).toBeUndefined();
  });
});

describe("curtain state drives the panels", () => {
  const BINDINGS = livingBindings().bindings;

  function curtain(status: CapabilityView["status"], value: CapabilityView["value"], connectivity: DeviceView["connectivity"] = "online"): DeviceView[] {
    return [
      device({
        id: "lh-curtain-living",
        name: "Rèm phòng khách",
        type: "curtain",
        room_id: "lh-living",
        connectivity,
        capabilities: [{ ...CAPABILITY, kind: "position", status, value }],
      }),
    ];
  }

  it("sets both panels of a window to the confirmed position", () => {
    const closures = confirmedCurtainClosures(BINDINGS, curtain("confirmed", 50));
    expect(closures.get("curtain-west")).toBeCloseTo(0.5, 9);
    expect(closures.get("curtain-east")).toBeCloseTo(0.5, 9);
  });

  it("accepts a simulated confirmed position, which is how this home reports it", () => {
    expect(confirmedCurtainClosures(BINDINGS, curtain("simulated", 25)).get("curtain-west")).toBeCloseTo(0.75, 9);
  });

  it("ignores a position that is not confirmed, so a pending, stale or unknown value never moves a panel", () => {
    for (const status of ["pending", "stale", "unknown", "offline"] as const) {
      expect(confirmedCurtainClosures(BINDINGS, curtain(status, 50)).size, status).toBe(0);
    }
  });

  it("ignores every reading of an offline device", () => {
    expect(confirmedCurtainClosures(BINDINGS, curtain("confirmed", 50, "offline")).size).toBe(0);
  });

  it("ignores a registered curtain that is not in the device list, and a value that is not a percentage", () => {
    expect(confirmedCurtainClosures(BINDINGS, []).size).toBe(0);
    expect(confirmedCurtainClosures(BINDINGS, curtain("confirmed", "open")).size).toBe(0);
    expect(confirmedCurtainClosures(BINDINGS, curtain("confirmed", 140)).size).toBe(0);
  });

  it("keeps the last confirmed closure when a later read is pending, so a command in flight does not move the panel", () => {
    const confirmed = confirmedCurtainClosures(BINDINGS, curtain("confirmed", 50));
    const next = heldCurtainClosures(confirmed, BINDINGS, curtain("pending", 0), true);
    expect(next.get("curtain-west")).toBeCloseTo(0.5, 9);
  });

  it("takes a newer confirmed position, so the panel follows the verified state", () => {
    const held = heldCurtainClosures(new Map(), BINDINGS, curtain("confirmed", 50), true);
    const next = heldCurtainClosures(held, BINDINGS, curtain("confirmed", 100), true);
    expect(next.get("curtain-west")).toBe(0);
  });

  it("clears every held closure when Living Home is not the active home", () => {
    const held = heldCurtainClosures(new Map(), BINDINGS, curtain("confirmed", 50), true);
    expect(heldCurtainClosures(held, BINDINGS, [], false).size).toBe(0);
  });
});
