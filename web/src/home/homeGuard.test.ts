import { describe, expect, it } from "vitest";
import type { CommandRecord, HomeResponse, HomeSummary } from "../api/types";
import { belongsToHome, recordsForHome, responseForHome } from "./homeGuard";

const LIVING = "home-living";
const LEGACY = "home-demo";

function record(id: string, homeId: string): CommandRecord {
  return {
    id,
    home_id: homeId,
    device_id: "dev-a",
    capability: "on_off",
    value: true,
    status: "succeeded",
    reasons: [],
    created_at: "2026-12-12T10:00:00Z",
    updated_at: "2026-12-12T10:00:01Z",
    confirmation_expires_at: null,
    verification: "state_match",
    verified_value: true,
  };
}

function homeResponse(homeId: string): HomeResponse {
  const home: HomeSummary = { id: homeId, name: homeId, floors: [], rooms: [], simulated: true };
  return { home, devices: [] };
}

describe("stale-response guard", () => {
  it("accepts a command record only for the home that is open", () => {
    expect(belongsToHome(record("cmd-1", LIVING), LIVING)).toBe(true);
    expect(belongsToHome(record("cmd-2", LEGACY), LIVING)).toBe(false);
  });

  it("drops a delayed batch from the previous home and keeps the open home's records", () => {
    const delayedFromLegacy = [record("old-1", LEGACY), record("old-2", LEGACY)];
    const current = [record("new-1", LIVING)];
    const merged = [...recordsForHome(delayedFromLegacy, LIVING), ...recordsForHome(current, LIVING)];
    expect(merged.map((r) => r.id)).toEqual(["new-1"]);
  });

  it("refuses a home response whose payload names another home", () => {
    expect(responseForHome(homeResponse(LEGACY), LIVING)).toBeNull();
  });

  it("accepts the home response that matches the requested home", () => {
    const response = homeResponse(LIVING);
    expect(responseForHome(response, LIVING)).toBe(response);
  });
});
