import { describe, expect, it } from "vitest";
import type { HistoryCommandRecord, CommandStatus, Reason } from "../api/types";
import {
  approvalText,
  approvalTrace,
  commandSource,
  historyAction,
  historyNotes,
  maskedCode,
  personLabel,
} from "./commandTrace";

// Synthetic fixtures only: no real person, email or secret.
const MEMBER_ID = "3f2a9c1e-0000-4000-8000-000000000001";
const OWNER_ID = "3f2a9c1e-0000-4000-8000-000000000002";
const CONFIRMATION_REQUIRED: Reason = {
  code: "CONFIRMATION_REQUIRED",
  message: "Thao tác trên Khóa cửa chính (security) cần chủ nhà xác nhận.",
};

function record(patch: Partial<HistoryCommandRecord> = {}): HistoryCommandRecord {
  return {
    id: "cmd-0001-aaaa",
    home_id: "home-demo",
    device_id: "dev-front-lock",
    capability: "lock",
    value: "unlocked",
    status: "succeeded",
    reasons: [],
    created_at: "2026-12-16T01:00:00Z",
    updated_at: "2026-12-16T01:00:05Z",
    confirmation_expires_at: null,
    verification: null,
    verified_value: null,
    actor_id: MEMBER_ID,
    source: "manual",
    confirmed_by: null,
    dispatched_at: null,
    ...patch,
  };
}

describe("commandSource", () => {
  it("shows the backend's corroborated source independently of command outcome", () => {
    for (const source of ["manual", "assistant_plan", "scene", "agent", "automation", "unknown"] as const) {
      expect(commandSource(record({ source, status: "failed" }))).toBe(source);
    }
  });

  it("does not infer a source for an older response", () => {
    expect(commandSource(record({ source: undefined }))).toBe("unknown");
  });
});

describe("personLabel", () => {
  it("labels the viewer's own ID as Bạn", () => {
    expect(personLabel(MEMBER_ID, MEMBER_ID)).toEqual({ kind: "self", text: "Bạn" });
  });

  it("labels only the fixed synthetic demo accounts with their seeded role, never as Bạn", () => {
    expect(personLabel("user-owner", "user-owner", true).text).toBe("Chủ nhà (demo)");
    expect(personLabel("user-member", null, true).text).toBe("Thành viên (demo)");
    expect(personLabel("user-guest", null, true).text).toBe("Khách (demo)");
  });

  it("masks any other ID with a stable code and never shows the raw ID or a guessed role", () => {
    const label = personLabel(OWNER_ID, MEMBER_ID);
    expect(label.kind).toBe("masked");
    expect(label.text).toBe(`Người dùng #${maskedCode(OWNER_ID)}`);
    expect(label.text).not.toContain(OWNER_ID.slice(0, 8));
    expect(personLabel(OWNER_ID, null).text).toBe(label.text);
    expect(personLabel("user-owner", null).kind).toBe("masked");
    expect(personLabel("constructor", null, true).kind).toBe("masked");
    // An ID that merely resembles a role is still masked.
    expect(personLabel("owner-of-house", null).kind).toBe("masked");
    expect(personLabel("someone@example.invalid", null).text).not.toContain("@");
  });

  it("uses a neutral label when the ID is missing", () => {
    expect(personLabel(undefined, MEMBER_ID)).toEqual({ kind: "unknown", text: "Không rõ" });
    expect(personLabel(null, MEMBER_ID).text).toBe("Không rõ");
    expect(personLabel("", MEMBER_ID).text).toBe("Không rõ");
  });

  it("gives a four-character code that differs between IDs", () => {
    expect(maskedCode(OWNER_ID)).toMatch(/^[0-9A-Z]{4}$/);
    expect(maskedCode(OWNER_ID)).not.toBe(maskedCode(MEMBER_ID));
  });
});

describe("approvalTrace", () => {
  it("is pending only while the status is awaiting_confirmation", () => {
    const pending = record({ status: "awaiting_confirmation", reasons: [CONFIRMATION_REQUIRED] });
    expect(approvalTrace(pending)).toEqual({ kind: "pending" });
    expect(approvalText(approvalTrace(pending), null)).toBe("Đang chờ chủ nhà duyệt");
  });

  it("shows the approver of a completed unlock that kept its CONFIRMATION_REQUIRED reason", () => {
    const done = record({ reasons: [CONFIRMATION_REQUIRED], confirmed_by: "user-owner", verification: "correlated" });
    expect(approvalTrace(done)).toEqual({ kind: "approved", by: "user-owner", self: false });
    expect(approvalText(approvalTrace(done), null, true)).toBe("Đã duyệt: Chủ nhà (demo)");
  });

  it("marks an owner approving their own request as self-approved", () => {
    const own = record({ actor_id: "user-owner", confirmed_by: "user-owner", reasons: [CONFIRMATION_REQUIRED] });
    expect(approvalText(approvalTrace(own), null, true)).toBe("Đã duyệt: Chủ nhà (demo) (tự duyệt)");
  });

  it("treats an approved command that later failed, timed out or was blocked as approved", () => {
    for (const [status, reasons] of [
      ["failed", [{ code: "GATEWAY_ERROR", message: "Cổng thiết bị từ chối lệnh." }]],
      ["timed_out", [CONFIRMATION_REQUIRED, { code: "NOT_VERIFIED", message: "Chưa khớp." }]],
      ["rejected", [{ code: "DEVICE_OFFLINE", message: "Khóa cửa chính đang mất kết nối." }]],
      ["rejected", [{ code: "REQUESTER_REMOVED", message: "Người yêu cầu không còn quyền." }]],
    ] as [CommandStatus, Reason[]][]) {
      expect(approvalTrace(record({ status, reasons, confirmed_by: OWNER_ID })).kind).toBe("approved");
    }
  });

  it("reports an owner refusal with the person who refused", () => {
    const refused = record({
      status: "cancelled",
      reasons: [{ code: "REJECTED_BY_OWNER", message: "Chủ nhà đã từ chối." }],
      confirmed_by: OWNER_ID,
    });
    expect(approvalTrace(refused)).toEqual({ kind: "refused", by: OWNER_ID });
    expect(approvalText(approvalTrace(refused), OWNER_ID)).toBe("Từ chối: Bạn");
  });

  it("does not call an interrupted or unaccepted decision an approval", () => {
    const interrupted = record({
      status: "cancelled",
      reasons: [{ code: "CONFIRMATION_INTERRUPTED", message: "Xác nhận bị gián đoạn; lệnh chưa được gửi." }],
      confirmed_by: OWNER_ID,
    });
    expect(approvalTrace(interrupted).kind).toBe("decision_interrupted");
    for (const code of ["APPROVER_NOT_AUTHORIZED", "AUTHORIZATION_UNAVAILABLE"]) {
      const revoked = record({ status: "rejected", reasons: [{ code, message: "…" }], confirmed_by: OWNER_ID });
      expect(approvalTrace(revoked).kind).toBe("approval_not_accepted");
    }
  });

  it("says nobody approved an expired request", () => {
    const expired = record({ status: "expired", reasons: [{ code: "CONFIRMATION_EXPIRED", message: "Hết hạn xác nhận." }] });
    expect(approvalText(approvalTrace(expired), null)).toBe("Không ai duyệt trước khi hết hạn");
  });

  it("separates a command without an approval step from missing approval evidence", () => {
    expect(approvalTrace(record()).kind).toBe("none");
    expect(approvalText(approvalTrace(record()), null)).toBe("Không có bước duyệt");
    const legacy = record({ reasons: [CONFIRMATION_REQUIRED], confirmed_by: null });
    expect(approvalTrace(legacy).kind).toBe("missing_evidence");
    expect(approvalText(approvalTrace(legacy), null)).toBe("Không có bản ghi người duyệt");
    const oldPayload = record({ confirmed_by: undefined });
    expect(approvalText(approvalTrace(oldPayload), null)).toBe("Chưa rõ thông tin duyệt");
  });

  it("does not call a submitted decision approved before its reauthorization completes", () => {
    const processing = record({ status: "requested", confirmed_by: OWNER_ID });
    expect(approvalTrace(processing)).toEqual({ kind: "decision_processing" });
    expect(approvalText(approvalTrace(processing), null)).toBe("Đang xử lý quyết định duyệt");
  });

  it("never prints a time for the approval", () => {
    const done = record({ reasons: [CONFIRMATION_REQUIRED], confirmed_by: OWNER_ID, updated_at: "2026-12-16T01:23:45Z" });
    expect(approvalText(approvalTrace(done), null)).not.toMatch(/\d{1,2}:\d{2}/);
  });
});

describe("historyNotes", () => {
  it("keeps the confirmation reason while the command is pending", () => {
    const notes = historyNotes(record({ status: "awaiting_confirmation", reasons: [CONFIRMATION_REQUIRED] }));
    expect(notes.join(" ")).toContain("cần chủ nhà xác nhận");
  });

  it("drops the stale confirmation reason once the command has moved on", () => {
    for (const status of ["succeeded", "dispatched", "failed", "rejected"] as CommandStatus[]) {
      expect(historyNotes(record({ status, reasons: [CONFIRMATION_REQUIRED] }))).toEqual([]);
    }
  });

  it("keeps genuine refusal, timeout, expiry and failure reasons", () => {
    const timedOut = historyNotes(
      record({
        status: "timed_out",
        reasons: [CONFIRMATION_REQUIRED, { code: "NOT_VERIFIED", message: "Thiết bị chưa báo trạng thái khớp lệnh trong thời gian chờ." }],
      }),
    );
    expect(timedOut).toEqual(["Thiết bị chưa báo trạng thái khớp lệnh trong thời gian chờ."]);
    expect(historyNotes(record({ status: "cancelled", reasons: [{ code: "REJECTED_BY_OWNER", message: "Chủ nhà đã từ chối." }] }))).toEqual([
      "Chủ nhà đã từ chối.",
    ]);
    expect(historyNotes(record({ status: "expired", reasons: [{ code: "CONFIRMATION_EXPIRED", message: "Hết hạn xác nhận." }] }))).toEqual([
      "Hết hạn xác nhận.",
    ]);
    expect(historyNotes(record({ status: "failed", reasons: [{ code: "GATEWAY_ERROR", message: "Cổng thiết bị từ chối lệnh." }] }))).toEqual([
      "Cổng thiết bị từ chối lệnh.",
    ]);
  });
});

describe("historyAction", () => {
  it("offers the approval centre only to an owner and only while pending", () => {
    expect(historyAction("awaiting_confirmation", "owner")).toBe("open_approvals");
    expect(historyAction("awaiting_confirmation", "member")).toBe("wait_for_owner");
    expect(historyAction("awaiting_confirmation", "guest")).toBe("wait_for_owner");
    expect(historyAction("succeeded", "owner")).toBe("none");
    expect(historyAction("dispatched", "owner")).toBe("in_progress");
  });
});
