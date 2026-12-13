import { describe, expect, it } from "vitest";
import { canApprove, planActions, policyConfirmationRequired } from "./assistantPlan";

const NOW = Date.parse("2026-12-13T10:00:00Z");
const LATER = "2026-12-13T11:00:00Z";

function pendingPlan(steps: { needs_confirmation: boolean; policy_confirmation?: boolean }[]) {
  return {
    status: "pending_approval" as const,
    expires_at: LATER,
    steps: steps.map((step, index) => ({
      device_id: `dev-${index}`,
      device_name: `Thiết bị ${index}`,
      capability: "on_off" as const,
      value: true,
      ...step,
    })),
  };
}

describe("confirmation contract split (ADR 0015, 19)", () => {
  it("an ordinary inferred plan is owner-gated but runs on one plan confirmation", () => {
    const plan = pendingPlan([{ needs_confirmation: true, policy_confirmation: false }]);
    const actions = planActions(plan, { role: "owner" }, NOW);
    expect(actions.run).toBe(true);
    expect(actions.selfConfirm).toBe(false);
    // The owner-approval gate is unchanged: a member cannot approve this plan.
    expect(canApprove("member", plan.steps)).toBe(false);
  });

  it("a policy-sensitive step still opens the step-level confirmation", () => {
    const plan = pendingPlan([{ needs_confirmation: true, policy_confirmation: true }]);
    expect(planActions(plan, { role: "owner" }, NOW).selfConfirm).toBe(true);
    expect(policyConfirmationRequired(plan.steps)).toBe(true);
  });

  it("a server that does not send the field keeps the conservative behaviour", () => {
    const legacy = pendingPlan([{ needs_confirmation: true }]);
    expect(planActions(legacy, { role: "owner" }, NOW).selfConfirm).toBe(true);
  });

  it("a plan with only safe steps needs no step-level confirmation", () => {
    const plan = pendingPlan([{ needs_confirmation: false, policy_confirmation: false }]);
    expect(planActions(plan, { role: "owner" }, NOW).selfConfirm).toBe(false);
    expect(canApprove("member", plan.steps)).toBe(true);
  });
});
