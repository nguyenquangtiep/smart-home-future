import { describe, expect, it } from "vitest";
import {
  TRACK_ATTEMPT_LIMIT,
  fromSummary,
  isRetryableTrackError,
  isTerminal,
  sortedHistory,
  pollDelayMs,
  trackRetryDelayMs,
  upsert,
  type TrackedCommand,
} from "./commandTracking";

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

describe("command tracking retries", () => {
  it("retries network failures, throttling and server errors", () => {
    expect(isRetryableTrackError(null)).toBe(true);
    expect(isRetryableTrackError(429)).toBe(true);
    expect(isRetryableTrackError(503)).toBe(true);
  });

  it("does not retry a refusal that will never change, such as not-found or forbidden", () => {
    expect(isRetryableTrackError(404)).toBe(false);
    expect(isRetryableTrackError(403)).toBe(false);
  });

  it("backs off exponentially, capped, and is bounded", () => {
    expect([1, 2, 3, 4].map(trackRetryDelayMs)).toEqual([1000, 2000, 4000, 8000]);
    expect(trackRetryDelayMs(10)).toBe(8000);
  });

  // L-10: a pending command is polled with a bounded backoff: 2 s, 4 s, 8 s, then 16 s at most.
  it("backs off the status polls of a pending command and caps the wait at 16 s", () => {
    expect([0, 1, 2, 3, 4, 5].map(pollDelayMs)).toEqual([2000, 4000, 8000, 16000, 16000, 16000]);
    expect(TRACK_ATTEMPT_LIMIT).toBeGreaterThan(1);
  });
});
