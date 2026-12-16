import { describe, expect, it } from "vitest";
import type { DeviceView, PlanStepResult, StoredPlan } from "../api/types";
import {
  stepTone,
  answerFacts,
  planActions,
  planHeadline,
  planProgress,
  planProgressText,
  canApprove,
  withVerb,
  isExpired,
  planOutcome,
  stepDisplay,
  stepStateLabel,
  suggestCommands,
} from "./assistantPlan";

const NOW = Date.parse("2026-12-09T10:00:00Z");
const LATER = "2026-12-09T10:10:00Z";
const EARLIER = "2026-12-09T09:50:00Z";

function plan(overrides: Partial<StoredPlan> = {}): StoredPlan {
  return {
    id: "plan-1",
    home_id: "home-demo",
    status: "pending_approval",
    created_by: "user-member",
    created_at: "2026-12-09T09:58:00Z",
    expires_at: LATER,
    steps: [{ device_id: "dev-living-light", device_name: "Đèn", capability: "on_off", value: false, needs_confirmation: false }],
    digest: "a".repeat(64),
    results: [],
    approved_by: null,
    blocked_reason: null,
    verified: 0,
    total: 1,
    ...overrides,
  };
}

function step(status: PlanStepResult["status"], reason: string | null = null): PlanStepResult {
  return { position: 1, status, command_id: null, reason };
}

describe("expiry", () => {
  it("treats a plan as expired at and after its expiry instant", () => {
    expect(isExpired(LATER, Date.parse("2026-12-09T10:09:59Z"))).toBe(false);
    expect(isExpired(LATER, Date.parse(LATER))).toBe(true);
    expect(isExpired(EARLIER, NOW)).toBe(true);
  });

  it("offers no run or reject action once the plan has expired", () => {
    const expired = plan({ expires_at: EARLIER });
    expect(planActions(expired, OWNER, NOW)).toEqual(NONE);
    const approved = plan({ status: "approved", expires_at: EARLIER });
    expect(planActions(approved, MEMBER, NOW).run).toBe(false);
  });
});

const OWNER = { role: "owner" as const };
const MEMBER = { role: "member" as const };
const NONE = { run: false, selfConfirm: false, reject: false, block: null };
const SENSITIVE_STEPS = [
  { device_id: "d1", device_name: "Đèn", capability: "on_off" as const, value: true, needs_confirmation: false },
  { device_id: "d2", device_name: "Khóa", capability: "lock" as const, value: "unlocked", needs_confirmation: true },
];

describe("who may run a plan", () => {
  const safe = [{ needs_confirmation: false }];
  const sensitive = [{ needs_confirmation: false }, { needs_confirmation: true }];

  it("lets members run plans without sensitive steps in one action", () => {
    expect(canApprove("member", safe)).toBe(true);
    expect(planActions(plan(), MEMBER, NOW)).toEqual({ run: true, selfConfirm: false, reject: true, block: null });
  });

  it("never hands a member's sensitive plan to the owner: it explains instead", () => {
    expect(canApprove("member", sensitive)).toBe(false);
    const actions = planActions(plan({ steps: SENSITIVE_STEPS }), MEMBER, NOW);
    expect(actions.run).toBe(false);
    expect(actions.block).toBe("owner_required");
    expect(actions.reject).toBe(true);
  });

  it("lets the owner run a sensitive plan only through the self-confirmation dialog", () => {
    expect(canApprove("owner", sensitive)).toBe(true);
    expect(planActions(plan({ steps: SENSITIVE_STEPS }), OWNER, NOW)).toEqual({
      run: true,
      selfConfirm: true,
      reject: true,
      block: null,
    });
  });

  it("gives a demo owner the same self-confirmation as a private owner (V5.0.4)", () => {
    expect(planActions(plan({ steps: SENSITIVE_STEPS }), OWNER, NOW)).toEqual({
      run: true,
      selfConfirm: true,
      reject: true,
      block: null,
    });
  });

  it("never lets a guest run or approve", () => {
    expect(canApprove("guest", safe)).toBe(false);
    expect(planActions(plan(), { ...MEMBER, role: "guest" }, NOW)).toEqual(NONE);
  });
});

describe("one confirm-and-run action", () => {
  it("offers run (approve then execute) and reject for a pending plan", () => {
    expect(planActions(plan(), OWNER, NOW)).toEqual({ run: true, selfConfirm: false, reject: true, block: null });
  });

  it("still offers run for a plan approved earlier whose run did not start", () => {
    expect(planActions(plan({ status: "approved" }), MEMBER, NOW)).toEqual({
      run: true,
      selfConfirm: false,
      reject: false,
      block: null,
    });
  });

  it("offers nothing for a plan that already ran", () => {
    for (const status of ["executing", "succeeded", "stopped", "blocked", "rejected", "expired", "interrupted"] as const) {
      expect(planActions(plan({ status }), OWNER, NOW)).toEqual(NONE);
    }
  });

  it("never runs a plan that has expired, even when the person is the owner", () => {
    const expired = plan({ expires_at: new Date(NOW - 1000).toISOString() });
    expect(planActions(expired, OWNER, NOW)).toEqual(NONE);
  });
});

describe("step display follows the live verified command", () => {
  const plan = step("stopped", "dispatched");

  it("shows a stale 'stopped' step as verified once the server verified the command", () => {
    expect(stepDisplay(plan, { status: "succeeded", verification: "correlated" })).toEqual({
      label: "Đã xong, đã xác minh",
      tone: "success",
    });
  });

  it("never treats a succeeded command without verification evidence as verified", () => {
    expect(stepDisplay(plan, { status: "succeeded", verification: null })).toEqual({ label: "Chưa xác minh", tone: "warning" });
  });

  it("never shows a command that is still in progress as done", () => {
    expect(stepDisplay(plan, { status: "dispatched", verification: null })).toEqual({ label: "Đang thực hiện…", tone: "info" });
  });

  it("keeps the plan's own wording when there is no live record or the live outcome is unverified", () => {
    expect(stepDisplay(plan, undefined)).toEqual({ label: "Chưa xác minh", tone: "danger" });
    expect(stepDisplay(plan, { status: "timed_out", verification: null })).toEqual({ label: "Chưa xác minh", tone: "danger" });
  });
});

describe("plan progress reconciles steps with live command records", () => {
  const delayed = plan({
    status: "stopped",
    total: 3,
    steps: [
      { device_id: "a", device_name: "Bình nóng lạnh", capability: "power", value: "on", needs_confirmation: true },
      { device_id: "b", device_name: "Đèn phòng ngủ", capability: "power", value: "on", needs_confirmation: false },
      { device_id: "c", device_name: "TV", capability: "power", value: "on", needs_confirmation: false },
    ],
    results: [
      { position: 0, status: "stopped", command_id: "cmd-1", reason: null },
      { position: 1, status: "succeeded", command_id: "cmd-2", reason: null },
      { position: 2, status: "stopped", command_id: "cmd-3", reason: null },
    ],
    verified: 1,
  });

  it("counts a delayed success as verified and keeps the headline honest", () => {
    const live = {
      "cmd-1": { status: "succeeded" as const, verification: "state_match" as const },
      "cmd-2": { status: "succeeded" as const, verification: "correlated" as const },
      "cmd-3": { status: "timed_out" as const, verification: null },
    };
    const progress = planProgress(delayed, live);
    expect(progress).toMatchObject({ total: 3, verified: 2, unverified: 1 });
    expect(planHeadline(delayed, progress)).toEqual({ label: "Đã chạy một phần", tone: "warning" });
    expect(planProgressText(progress)).toBe("2/3 bước đã xác minh; 1 bước chưa xác minh.");
  });

  it("reports a plan as complete only when every step is verified", () => {
    const live = {
      "cmd-1": { status: "succeeded" as const, verification: "correlated" as const },
      "cmd-2": { status: "succeeded" as const, verification: "correlated" as const },
      "cmd-3": { status: "succeeded" as const, verification: "correlated" as const },
    };
    expect(planHeadline(delayed, planProgress(delayed, live))).toEqual({ label: "Đã chạy xong", tone: "success" });
  });

  it("does not mark a step done while its command is still dispatched", () => {
    const live = { "cmd-1": { status: "dispatched" as const, verification: null } };
    const progress = planProgress(delayed, live);
    expect(progress.inProgress).toBe(1);
    expect(planHeadline(delayed, progress)).toEqual({ label: "Đang thực hiện…", tone: "info" });
  });
});

describe("honest outcome wording", () => {
  it("never calls an unverified step a failure or a success", () => {
    expect(stepStateLabel(step("stopped", "timed_out"))).toBe("Chưa xác minh");
    expect(stepStateLabel(step("stopped", "NOT_VERIFIED"))).toBe("Chưa xác minh");
    expect(stepStateLabel(step("stopped", "failed"))).toBe("Không gửi được");
    expect(stepStateLabel(step("succeeded"))).toBe("Đã xong, đã xác minh");
  });

  it("states partial execution with the verified count and what did not run", () => {
    const outcome = planOutcome(
      plan({ status: "stopped", verified: 1, total: 3, results: [step("succeeded"), step("stopped", "timed_out"), step("not_run")] }),
    );
    expect(outcome.tone).toBe("danger");
    expect(outcome.text).toBe("Dừng ở bước chưa xác minh. 1/3 bước đã xác minh; các bước sau chưa chạy.");
  });

  it("says no command was sent when a plan is blocked", () => {
    const outcome = planOutcome(plan({ status: "blocked", blocked_reason: "DEVICE_OFFLINE" }));
    expect(outcome.text).toContain("Không gửi lệnh nào");
    expect(outcome.text).toContain("DEVICE_OFFLINE");
  });

  it("tells the person to check history after an interruption, not to assume a result", () => {
    const outcome = planOutcome(plan({ status: "interrupted" }));
    expect(outcome.tone).toBe("warning");
    expect(outcome.text).toContain("kiểm tra Lịch sử");
  });

  it("reports a fully verified run as success", () => {
    expect(planOutcome(plan({ status: "succeeded", verified: 2, total: 2 })).text).toBe(
      "Đã chạy xong. 2/2 bước được xác minh.",
    );
  });

  it("says nothing ran for expired or rejected plans", () => {
    expect(planOutcome(plan({ status: "expired" })).text).toContain("Chưa chạy lệnh nào");
    expect(planOutcome(plan({ status: "rejected" })).text).toContain("Chưa chạy lệnh nào");
  });

  // L-04: a stored "rejected" plan does not record who stopped it (the creator's own withdrawal, a replacement, or
  // another person), so the text states only that the plan stopped and nothing ran. No "Bạn đã hủy" claim.
  it("states only that a stopped plan did not run, whoever it was created by", () => {
    for (const createdBy of ["user-member", "user-owner"]) {
      const stopped = plan({ status: "rejected", created_by: createdBy, approved_by: null });
      expect(planOutcome(stopped).text).toBe("Kế hoạch đã dừng. Chưa chạy lệnh nào.");
      expect(planOutcome(stopped).text).not.toContain("Bạn");
      expect(planHeadline(stopped, planProgress(stopped, {})).label).toBe("Đã dừng");
    }
  });

  it("states the same neutral outcome after an approval, without naming a cause", () => {
    const stopped = plan({ status: "rejected", created_by: "user-member", approved_by: "user-owner" });
    expect(planOutcome(stopped).text).toBe("Kế hoạch đã dừng. Chưa chạy lệnh nào.");
  });
});

describe("suggestions", () => {
  it("does not repeat a verb the device name already carries", () => {
    expect(withVerb("Khóa", "Khóa cửa chính")).toBe("Khóa cửa chính");
    expect(withVerb("Khóa", "Cửa chính")).toBe("Khóa Cửa chính");
  });

  const device = (id: string, name: string, kinds: DeviceView["capabilities"][number]["kind"][], connectivity: DeviceView["connectivity"] = "online"): DeviceView => ({
    id,
    name,
    type: "x",
    room_id: "r",
    manufacturer: "m",
    model: "m",
    gateway: "simulator",
    placement: null,
    connectivity,
    last_seen: null,
    capabilities: kinds.map((kind) => ({
      kind,
      status: "confirmed",
      value: null,
      source: null,
      observed_at: null,
      pending_value: null,
      pending_command_id: null,
      quality_reason: null,
    })),
  });

  it("builds requests from devices that can be commanded, skipping offline ones", () => {
    const suggestions = suggestCommands([
      device("a", "Đèn trần phòng khách", ["on_off"]),
      device("b", "Điều hòa phòng ngủ", ["target_temperature"]),
      device("c", "Cửa trước", ["lock"]),
      device("d", "Đèn offline", ["on_off"], "offline"),
    ]);
    expect(suggestions).toEqual([
      "Tắt Đèn trần phòng khách",
      "Đặt Điều hòa phòng ngủ ở 26 độ",
      "Khóa Cửa trước",
    ]);
  });

  it("caps the number of suggestions", () => {
    const many = Array.from({ length: 10 }, (_, i) => device(`d${i}`, `Đèn ${i}`, ["on_off"]));
    expect(suggestCommands(many)).toHaveLength(6);
  });
});

describe("informational answer facts", () => {
  it("keeps each fact once and drops blanks, so the answer reads as plain text", () => {
    expect(answerFacts({ details: ["Đèn phòng khách: Bật.", "  ", "Đèn phòng khách: Bật.", "TV: Tắt."] })).toEqual([
      "Đèn phòng khách: Bật.",
      "TV: Tắt.",
    ]);
    expect(answerFacts({ details: undefined })).toEqual([]);
  });
});

describe("steps already in the requested state", () => {
  const satisfied = plan({
    status: "succeeded",
    total: 2,
    steps: [
      { device_id: "a", device_name: "Đèn trần", capability: "power", value: "off", needs_confirmation: false },
      { device_id: "b", device_name: "TV", capability: "power", value: "on", needs_confirmation: false },
    ],
    results: [
      { position: 0, status: "already_satisfied", command_id: null, reason: "ALREADY_SATISFIED" },
      { position: 1, status: "succeeded", command_id: "cmd-2", reason: null },
    ],
    verified: 1,
  });

  it("is labelled as already in the state, never as verified success", () => {
    const skipped: PlanStepResult = { position: 0, status: "already_satisfied", command_id: null, reason: null };
    expect(stepStateLabel(skipped)).toBe("Đã đúng sẵn, không cần gửi lệnh");
    expect(stepTone("already_satisfied")).toBe("info");
  });

  it("counts satisfied steps apart from verified ones", () => {
    const progress = planProgress(satisfied, { "cmd-2": { status: "succeeded", verification: "correlated" } });
    expect(progress).toMatchObject({ total: 2, verified: 1, satisfied: 1 });
    expect(planProgressText(progress)).toBe("1/2 bước đã xác minh; 1 bước đã đúng sẵn, không gửi lệnh.");
  });

  it("reports completion when each step is verified or already satisfied", () => {
    const live = { "cmd-2": { status: "succeeded" as const, verification: "correlated" as const } };
    expect(planHeadline(satisfied, planProgress(satisfied, live))).toEqual({ label: "Đã chạy xong", tone: "success" });
  });

  it("does not claim a run when every step was already satisfied", () => {
    const none = plan({
      status: "succeeded",
      total: 1,
      steps: [{ device_id: "a", device_name: "Đèn trần", capability: "power", value: "off", needs_confirmation: false }],
      results: [{ position: 0, status: "already_satisfied", command_id: null, reason: "ALREADY_SATISFIED" }],
      verified: 0,
    });
    expect(planHeadline(none, planProgress(none, {}))).toEqual({ label: "Đã ở đúng trạng thái yêu cầu", tone: "info" });
  });
});


describe("held plans (ADR 0016, 19)", () => {
  it("can be withdrawn but never approved or run from its card", () => {
    const held = plan({ status: "awaiting_replacement" });
    expect(planActions(held, OWNER, NOW)).toEqual({ run: false, selfConfirm: false, reject: true, block: null });
    expect(planActions(held, MEMBER, NOW).run).toBe(false);
  });

  it("says plainly that nothing will run while it waits", () => {
    const outcome = planOutcome(plan({ status: "awaiting_replacement" }));
    expect(outcome.text).toContain("sẽ không được chạy");
    expect(outcome.tone).toBe("info");
  });
});
