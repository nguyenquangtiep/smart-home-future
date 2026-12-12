import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { LIVING_HOME } from "./houseModel";
import { FURNITURE_ATTACHMENTS } from "./livingAttachments";
import { livingBindings } from "./livingDevices";
import {
  BOUNCE_WALL_MARGIN,
  LIGHT_BUDGET,
  LIGHT_DEVICE_KINDS,
  LIGHT_FIXTURE_REFS,
  LIGHT_FIXTURE_SPECS,
  budgetedFixtures,
  emittedCandela,
  emissiveStrength,
  lightStateOf,
  lightingPlan,
  type FixtureLighting,
} from "./livingLights";
import type { Vec3 } from "./livingPrimitives";

const LIGHT_IDS = Object.keys(LIGHT_DEVICE_KINDS);

type Ray = [number, number, number];

function subtract(a: readonly number[], b: readonly number[]): Ray {
  return [a[0]! - b[0]!, a[1]! - b[1]!, a[2]! - b[2]!];
}

function cross(a: readonly number[], b: readonly number[]): Ray {
  return [a[1]! * b[2]! - a[2]! * b[1]!, a[2]! * b[0]! - a[0]! * b[2]!, a[0]! * b[1]! - a[1]! * b[0]!];
}

function normalise(a: readonly number[]): Ray {
  const length = Math.hypot(a[0]!, a[1]!, a[2]!);
  return [a[0]! / length, a[1]! / length, a[2]! / length];
}

function capability(kind: string, value: unknown, status: CapabilityView["status"] = "confirmed"): CapabilityView {
  return { kind, status, value, source: "simulated", observed_at: null, pending_value: null, pending_command_id: null, evidence: null, quality_reason: null } as unknown as CapabilityView;
}

function light(id: string, on: CapabilityView, brightness: CapabilityView, connectivity: DeviceView["connectivity"] = "online"): DeviceView {
  return { id, name: id, type: "light", room_id: "lh-living", connectivity, capabilities: [on, brightness] } as unknown as DeviceView;
}

describe("light inventory", () => {
  it("draws every registered light and nothing else", () => {
    const registered = livingBindings().bindings.filter((binding) => binding.type === "light").map((binding) => binding.id).sort();
    expect(registered).toEqual([...LIGHT_IDS].sort());
    expect(registered).toHaveLength(9);
  });

  it("gives every light an attachment in its own room", () => {
    for (const binding of livingBindings().bindings.filter((item) => LIGHT_IDS.includes(item.id))) {
      const attachment = FURNITURE_ATTACHMENTS.find((point) => point.id === binding.attachments[0]);
      expect(attachment, binding.id).toBeDefined();
      expect(attachment?.roomId, binding.id).toBe(binding.roomId);
    }
  });

  it("keeps the fixture reference of every light a drawn part", () => {
    for (const ref of LIGHT_FIXTURE_REFS) {
      expect(FURNITURE_ATTACHMENTS.some((point) => point.visualRef === ref)).toBe(true);
    }
    expect(LIGHT_FIXTURE_REFS.size).toBe(9);
  });
});

describe("confirmed state to light", () => {
  it("maps on with brightness 80 to 80 % intensity", () => {
    expect(lightStateOf(light("x", capability("on_off", true), capability("brightness", 80)))).toEqual({ lit: true, intensity: 0.8, knowledge: "confirmed" });
  });

  it("is a confirmed off, not unknown, when the reading says off", () => {
    expect(lightStateOf(light("x", capability("on_off", false), capability("brightness", 80)))).toEqual({ lit: false, intensity: 0, knowledge: "confirmed" });
  });

  it("keeps the last confirmed value while a command is pending", () => {
    const pending = light("x", capability("on_off", true, "pending"), capability("brightness", 60, "pending"));
    expect(lightStateOf(pending)).toEqual({ lit: true, intensity: 0.6, knowledge: "pending" });
  });

  it("keeps the last value of a stale reading and marks it last-known, not confirmed", () => {
    expect(lightStateOf(light("x", capability("on_off", true, "stale"), capability("brightness", 80)))).toEqual({ lit: true, intensity: 0.8, knowledge: "last-known" });
    expect(lightStateOf(light("x", capability("on_off", false, "stale"), capability("brightness", 80))).knowledge).toBe("last-known");
  });

  it("keeps the last value of an offline device and marks it last-known", () => {
    expect(lightStateOf(light("x", capability("on_off", true), capability("brightness", 80), "offline"))).toEqual({ lit: true, intensity: 0.8, knowledge: "last-known" });
  });

  it("reports an unknown reading as unknown, never as a confirmed off", () => {
    const unknown = lightStateOf(light("x", capability("on_off", true, "unknown"), capability("brightness", 80)));
    expect(unknown).toEqual({ lit: false, intensity: 0, knowledge: "unknown" });
    expect(lightStateOf(light("x", capability("on_off", null, "confirmed"), capability("brightness", 80)))).toEqual({ lit: false, intensity: 0, knowledge: "unknown" });
  });

  it("uses full intensity when a light is on but its brightness is not reported", () => {
    expect(lightStateOf(light("x", capability("on_off", true), capability("brightness", null, "unknown")))).toEqual({ lit: true, intensity: 1, knowledge: "confirmed" });
  });

  it("treats an unregistered device as unknown", () => {
    expect(lightStateOf(undefined)).toEqual({ lit: false, intensity: 0, knowledge: "unknown" });
  });

  it("maps brightness 1 to a very small but non-zero light, and off to zero light", () => {
    const dim = lightingPlan([light("lh-light-living-ceiling", capability("on_off", true), capability("brightness", 1))]).find((f) => f.deviceId === "lh-light-living-ceiling");
    expect(dim && emittedCandela(dim)).toBeGreaterThan(0);
    expect(dim && emittedCandela(dim)).toBeLessThan(0.2);
    expect(dim && emittedCandela({ ...dim, lit: false })).toBe(0);
  });
});

describe("lighting plan", () => {
  it("returns one fixture per registered light with the optic from its specification", () => {
    const plan = lightingPlan([]);
    expect(plan).toHaveLength(9);
    for (const fixture of plan) {
      const spec = LIGHT_FIXTURE_SPECS[fixture.kind];
      expect(fixture.optic).toBe(spec.optic);
      expect(fixture.aim === undefined).toBe(fixture.optic === "downlight");
      expect(fixture.lit).toBe(false);
    }
  });

  it("uses downlights for ceiling and pendant lights and point lights for lamps", () => {
    const byId = new Map(lightingPlan([]).map((fixture) => [fixture.deviceId, fixture]));
    expect(byId.get("lh-light-living-ceiling")?.optic).toBe("downlight");
    expect(byId.get("lh-light-dining-pendant")?.optic).toBe("downlight");
    expect(byId.get("lh-light-master-bedside-a")?.optic).toBe("spot");
    expect(byId.get("lh-light-living-floor")?.optic).toBe("spot");
  });
});

describe("room isolation", () => {
  // The reach of a light must stay inside its own room, so it does not light an unrelated room through the wall.
  const roomOf = (id: string) => LIVING_HOME.rooms.find((room) => room.id === id);

  /**
   * Samples the light's reach: rays inside the cone (or every direction for a point light) that reach the floor or
   * travel their full reach. Every sampled point must stay inside the room footprint.
   */
  function insideRoom(fixture: FixtureLighting): boolean {
    const room = roomOf(fixture.roomId);
    if (room === undefined) return false;
    const [x, z, w, d] = room.footprint;
    const [lx, ly, lz] = fixture.at as Ray;
    const inside = (px: number, pz: number) => px >= x - 1e-9 && px <= x + w + 1e-9 && pz >= z - 1e-9 && pz <= z + d + 1e-9;
    const rays = raySamples(fixture);
    for (const [dx, dy, dz] of rays) {
      const endT = dy < 0 ? Math.min(fixture.reach, ly / -dy) : fixture.reach;
      for (const t of [0, endT / 2, endT]) {
        if (!inside(lx + dx * t, lz + dz * t)) return false;
      }
    }
    return true;
  }

  /** Unit directions covering the light's emission: a full sphere for a point light, the cone for a spot or downlight. */
  function raySamples(fixture: FixtureLighting): Ray[] {
    const rays: Ray[] = [];
    if (fixture.optic === "point") {
      for (let i = 0; i < 24; i++) {
        for (let j = 0; j <= 8; j++) {
          const polar = (j / 8) * Math.PI;
          const azimuth = (i / 24) * 2 * Math.PI;
          rays.push([Math.sin(polar) * Math.cos(azimuth), Math.cos(polar), Math.sin(polar) * Math.sin(azimuth)]);
        }
      }
      return rays;
    }
    const axis = normalise(fixture.aim === undefined ? [0, -1, 0] : subtract(fixture.aim, fixture.at));
    const half = ((fixture.beamDegrees ?? 60) / 2) * (Math.PI / 180);
    // A perpendicular basis of the axis, then rays on rings of increasing angle around it.
    const helper: Ray = Math.abs(axis[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
    const u = normalise(cross(axis, helper));
    const v = cross(axis, u);
    for (let ring = 0; ring <= 4; ring++) {
      const angle = (ring / 4) * half;
      for (let i = 0; i < 16; i++) {
        const phi = (i / 16) * 2 * Math.PI;
        const across = Math.cos(phi);
        const down = Math.sin(phi);
        rays.push([0, 1, 2].map((k) => Math.cos(angle) * axis[k]! + Math.sin(angle) * (across * u[k]! + down * v[k]!)) as Ray);
      }
    }
    return rays;
  }

  it("keeps every fixture's reach inside its room footprint", () => {
    for (const fixture of lightingPlan([])) {
      expect(insideRoom(fixture), fixture.deviceId).toBe(true);
    }
  });

  it("narrows a downlight beam when the lamp is close to a wall", () => {
    const beams = new Map(lightingPlan([]).map((fixture) => [fixture.deviceId, fixture.beamDegrees]));
    // The kitchen ceiling lamp is 1.8 m from the nearest wall of a 4 m room, so its cone must be narrower than the spec.
    expect(beams.get("lh-light-kitchen-ceiling") ?? 0).toBeLessThan(80);
    expect(beams.get("lh-light-living-ceiling")).toBe(80);
  });

  it("stops the room bounce before the floor of the neighbouring room", () => {
    for (const fixture of lightingPlan([])) {
      if (fixture.bounceCandela === 0) continue;
      const room = roomOf(fixture.roomId);
      expect(room, fixture.deviceId).toBeDefined();
      const [x, z, w, d] = room?.footprint ?? [0, 0, 0, 0];
      const [lx, lh, lz] = fixture.at;
      const r = fixture.bounceReach;
      expect(r, fixture.deviceId).toBeGreaterThan(0);
      // The nearest wall of the room; a floor point 0.5 m beyond it lies outside the bounce reach.
      const clearance = Math.min(lx - x, x + w - lx, lz - z, z + d - lz);
      const beyondWallOnFloor = Math.hypot(clearance + BOUNCE_WALL_MARGIN, lh);
      expect(r, fixture.deviceId).toBeLessThan(beyondWallOnFloor);
    }
  });

  it("lights the walls of the living room with the bounce, and not the floor of the next room", () => {
    const ceiling = lightingPlan([]).find((fixture) => fixture.deviceId === "lh-light-living-ceiling");
    expect(ceiling).toBeDefined();
    if (ceiling === undefined) return;
    // Irradiance at a wall point and at a kitchen floor point, at full brightness: the same attenuation as three.js
    // (inverse square with the cutoff window), so the wall must receive a usable share of the lamp's light.
    const irradiance = (point: Vec3, normal: Vec3): number => {
      const toLamp = [ceiling.at[0] - point[0], ceiling.at[1] - point[1], ceiling.at[2] - point[2]];
      const distance = Math.hypot(...toLamp);
      const dot = toLamp.reduce((sum, component, index) => sum + component * (normal[index] ?? 0), 0);
      const cosine = Math.max(0, dot / distance);
      const window = Math.max(0, 1 - (distance / ceiling.bounceReach) ** 4) ** 2;
      return ((ceiling.bounceCandela / Math.max(distance * distance, 0.01)) * cosine) * window;
    };
    const wall = irradiance([3.0, 1.2, 2.5], [1, 0, 0]);
    const sofaSeat = irradiance([5.5, 0.45, 1.0], [0, 1, 0]);
    const kitchenFloor = irradiance([8.6, 0, 2.5], [0, 1, 0]);
    expect(wall).toBeGreaterThan(0.5);
    expect(wall).toBeLessThan(sofaSeat);
    expect(kitchenFloor).toBe(0);
  });

  it("does not light a room that has its light off", () => {
    const plan = lightingPlan([]);
    const lit = plan.map((fixture) => (fixture.deviceId === "lh-light-living-ceiling" ? { ...fixture, lit: true, intensity: 1 } : fixture));
    const other = lit.filter((fixture) => fixture.roomId !== "lh-living");
    expect(other.every((fixture) => !fixture.lit)).toBe(true);
  });
});

describe("day and night and quality budget", () => {
  it("keeps only the ceiling downlights on Low and every fixture on Medium and High", () => {
    const plan = lightingPlan([]);
    const low = budgetedFixtures(plan, "low");
    expect(low.every((fixture) => fixture.optic === "downlight")).toBe(true);
    expect(low).toHaveLength(4);
    expect(budgetedFixtures(plan, "medium")).toHaveLength(9);
    expect(budgetedFixtures(plan, "high")).toHaveLength(9);
  });

  it("allows shadows only on High", () => {
    expect(LIGHT_BUDGET.low.downlightShadows).toBe(false);
    expect(LIGHT_BUDGET.medium.downlightShadows).toBe(false);
    expect(LIGHT_BUDGET.high.downlightShadows).toBe(true);
  });

  it("gives an emissive strength that rises with brightness and is zero when off", () => {
    expect(emissiveStrength({ lit: false, intensity: 1 })).toBe(0);
    expect(emissiveStrength({ lit: true, intensity: 0.1 })).toBeLessThan(emissiveStrength({ lit: true, intensity: 1 }));
  });
});
