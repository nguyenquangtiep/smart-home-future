import { describe, expect, it } from "vitest";
import { fromSummary, isTerminal, sortedHistory, upsert, type TrackedCommand } from "./commandTracking";

function command(overrides: Partial<TrackedCommand>): TrackedCommand {
  return {
    id: "cmd-1",
    deviceId: "dev-a",
    capability: "on_off",
    value: true,
    status: "requested",
    reasonCodes: [],
    reasonMessages: [],
    verification: null,
    verifiedValue: null,
    updatedAt: "2026-12-08T10:00:00Z",
    confirmationExpiresAt: null,
    ...overrides,
  };
}

describe("commandTracking", () => {
  it("keeps the entry with the newer updated_at, whichever source delivered it", () => {
    const older = command({ status: "dispatched", updatedAt: "2026-12-08T10:00:01Z" });
    const newer = command({ status: "succeeded", updatedAt: "2026-12-08T10:00:03Z" });
    const map = upsert(upsert({}, newer), older);
    expect(map["cmd-1"]?.status).toBe("succeeded");
  });

  it("replaces an entry with a newer update", () => {
    const first = command({ status: "dispatched", updatedAt: "2026-12-08T10:00:01Z" });
    const second = command({ status: "timed_out", updatedAt: "2026-12-08T10:00:09Z" });
    expect(upsert(upsert({}, first), second)["cmd-1"]?.status).toBe("timed_out");
  });

  it("treats timed_out and interrupted as terminal but not as success", () => {
    expect(isTerminal(command({ status: "timed_out" }))).toBe(true);
    expect(isTerminal(command({ status: "interrupted" }))).toBe(true);
    expect(isTerminal(command({ status: "dispatched" }))).toBe(false);
    expect(isTerminal(command({ status: "awaiting_confirmation" }))).toBe(false);
  });

  it("sorts history newest first", () => {
    const map = upsert(
      upsert({}, command({ id: "a", updatedAt: "2026-12-08T10:00:00Z" })),
      command({ id: "b", updatedAt: "2026-12-08T10:05:00Z" }),
    );
    expect(sortedHistory(map).map((c) => c.id)).toEqual(["b", "a"]);
  });

  it("maps a realtime summary without inventing reason messages", () => {
    const tracked = fromSummary({
      id: "cmd-9",
      device_id: "dev-a",
      capability: "on_off",
      value: false,
      status: "rejected",
      created_at: "2026-12-08T10:00:00Z",
      updated_at: "2026-12-08T10:00:00Z",
      reasons: ["FORBIDDEN_ROLE"],
      verification: null,
      verified_value: null,
      confirmation_expires_at: null,
    });
    expect(tracked.reasonCodes).toEqual(["FORBIDDEN_ROLE"]);
    expect(tracked.reasonMessages).toEqual([]);
  });
});
