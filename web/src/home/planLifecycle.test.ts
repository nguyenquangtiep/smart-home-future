import { describe, expect, it } from "vitest";
import type { OutstandingPlan, StoredPlan } from "../api/types";
import { isLive, isWithdrawable, outstandingPlans, restoredReply, type ReplyEntry } from "./useAssistant";

const DIGEST = "a".repeat(64);
const NOW_ISO = "2026-12-11T10:00:00Z";
const LATER_ISO = "2026-12-11T10:10:00Z";

function stored(overrides: Partial<StoredPlan> = {}): StoredPlan {
  return {
    id: "p1",
    home_id: "home-demo",
    status: "pending_approval",
    created_by: "user-owner",
    created_at: NOW_ISO,
    expires_at: LATER_ISO,
    steps: [
      { device_id: "dev-living-light", device_name: "Đèn phòng khách", capability: "on_off", value: true, needs_confirmation: false },
    ],
    digest: DIGEST,
    results: [{ position: 1, status: "pending", command_id: null, reason: null }],
    approved_by: null,
    blocked_reason: null,
    verified: 0,
    total: 1,
    ...overrides,
  } as StoredPlan;
}

function item(plan: StoredPlan): OutstandingPlan {
  return { plan, context: { plan_id: plan.id }, context_token: "f".repeat(64) };
}

function live(plan: StoredPlan): ReplyEntry {
  return restoredReply(item(plan));
}

describe("a restored plan card is built from the server's record", () => {
  it("keeps the digest, the expiry and the signed context so a later cancellation can reference it", () => {
    const entry = restoredReply(item(stored()));
    expect(entry.result.can_run).toBe(true);
    expect(entry.result.digest).toBe(DIGEST);
    expect(entry.result.expires_at).toBe(LATER_ISO);
    expect(entry.result.context).toEqual({ plan_id: "p1" });
    expect(entry.result.context_token).toBe("f".repeat(64));
    expect(entry.stored).not.toBeNull();
    expect(entry.stored?.status).toBe("pending_approval");
  });

  it("marks a plan with a sensitive step as needing the owner's confirmation", () => {
    const plan = stored({
      steps: [{ device_id: "dev-water-heater", device_name: "Bình nóng lạnh", capability: "on_off", value: true, needs_confirmation: true }],
    });
    const entry = restoredReply(item(plan));
    expect(entry.result.status).toBe("needs_confirmation");
    expect(entry.result.steps[0]?.outcome).toBe("require_confirmation");
  });
});

describe("which plans the person can still act on", () => {
  it("counts only plans the server still holds as waiting or approved", () => {
    expect(isLive(live(stored({ status: "pending_approval" })))).toBe(true);
    expect(isLive(live(stored({ status: "approved" })))).toBe(true);
    expect(isLive(live(stored({ status: "rejected" })))).toBe(false);
    expect(isLive(live(stored({ status: "succeeded" })))).toBe(false);
    expect(isLive(live(stored({ status: "expired" })))).toBe(false);
  });

  it("allows a withdrawal only before approval", () => {
    expect(isWithdrawable(live(stored({ status: "pending_approval" })))).toBe(true);
    expect(isWithdrawable(live(stored({ status: "approved" })))).toBe(false);
  });

  it("lists the other live plans for a replacement choice, never the plan itself", () => {
    const mine = live(stored({ id: "p1" }));
    const other = live(stored({ id: "p2" }));
    const done = live(stored({ id: "p3", status: "succeeded" }));
    expect(outstandingPlans([mine, other, done], mine.id).map((e) => e.result.plan_id)).toEqual(["p2"]);
  });
});
