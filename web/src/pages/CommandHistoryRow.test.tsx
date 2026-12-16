import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { HistoryCommandRecord, Role } from "../api/types";
import { CommandHistoryRow } from "./CommandHistoryRow";

// Synthetic fixtures only: no real person, email or secret.
const noop = () => undefined;
const MEMBER_ID = "3f2a9c1e-0000-4000-8000-000000000001";

function record(patch: Partial<HistoryCommandRecord> = {}): HistoryCommandRecord {
  return {
    id: "cmd-0001-aaaa-bbbb",
    home_id: "home-demo",
    device_id: "dev-front-lock",
    capability: "lock",
    value: "unlocked",
    status: "succeeded",
    reasons: [{ code: "CONFIRMATION_REQUIRED", message: "Thao tác trên Khóa cửa chính (security) cần chủ nhà xác nhận." }],
    created_at: "2026-12-16T01:00:00Z",
    updated_at: "2026-12-16T01:00:05Z",
    confirmation_expires_at: null,
    verification: "correlated",
    verified_value: "unlocked",
    actor_id: "user-member",
    source: "manual",
    confirmed_by: "user-owner",
    dispatched_at: "2026-12-16T01:00:03Z",
    ...patch,
  };
}

function render(command: HistoryCommandRecord, role: Role = "member", viewerId: string | null = null): string {
  return renderToStaticMarkup(
    <table>
      <tbody>
        <CommandHistoryRow
          command={command}
          deviceName="Khóa cửa chính"
          time="16/12/2026 08:00"
          role={role}
          viewerId={viewerId}
          demoHome
          onOpenApprovals={noop}
        />
      </tbody>
    </table>,
  );
}

describe("history row: completed unlock (#7)", () => {
  const html = render(record());

  it("no longer says the owner still has to confirm", () => {
    expect(html).not.toContain("cần chủ nhà xác nhận");
    expect(html).not.toContain("Chờ phê duyệt");
    expect(html).not.toContain("Đã đóng");
  });

  it("shows the result, the evidenced approver and the preserved verification detail", () => {
    expect(html).toContain("Thành công");
    expect(html).toContain("Đã duyệt: Chủ nhà (demo)");
    expect(html).toContain("Thiết bị báo cáo đúng lệnh này");
    expect(html).toContain("Không có thao tác");
  });

  it("does not print an approval time taken from updated_at or completed_at", () => {
    expect(html).not.toMatch(/Đã duyệt[^<]*\d{1,2}:\d{2}/);
  });
});

describe("history row: trace column (#6)", () => {
  it("shows source, requester and approval for a manual command of the viewer", () => {
    const html = render(record({ actor_id: MEMBER_ID, confirmed_by: null, reasons: [] , capability: "on_off", value: true }), "member", MEMBER_ID);
    expect(html).toContain('data-label="Nguồn &amp; duyệt"');
    expect(html).toContain("Thủ công");
    expect(html).toContain("Người gửi: Bạn");
    expect(html).toContain("Không có bước duyệt");
  });

  it("labels assistant plan and scene steps from their verified history source", () => {
    expect(render(record({ source: "assistant_plan" }))).toContain("Trợ lý · kế hoạch");
    expect(render(record({ source: "scene" }))).toContain("Cảnh");
  });

  it("masks an unknown person and never renders the raw actor or approver ID", () => {
    const actor = "a1b2c3d4-0000-4000-8000-00000000abcd";
    const approver = "e5f6a7b8-0000-4000-8000-00000000ef01";
    const html = render(record({ actor_id: actor, confirmed_by: approver }));
    expect(html).toContain("Người gửi: Người dùng #");
    expect(html).toContain("Đã duyệt: Người dùng #");
    expect(html).not.toContain(actor);
    expect(html).not.toContain(approver);
  });

  it("uses a neutral label when the legacy record has no requester or approval field", () => {
    const html = render(record({ actor_id: undefined, confirmed_by: undefined, source: undefined }));
    expect(html).toContain("Người gửi: Không rõ");
    expect(html).toContain("Chưa rõ thông tin duyệt");
    expect(html).toContain("Không rõ nguồn");
  });
});

describe("history row: pending, refused and failed paths", () => {
  const pending = record({ status: "awaiting_confirmation", confirmed_by: null, verification: null, verified_value: null });

  it("keeps the pending wording and the owner's approval link while waiting", () => {
    const owner = render(pending, "owner");
    expect(owner).toContain("Chờ phê duyệt");
    expect(owner).toContain("cần chủ nhà xác nhận");
    expect(owner).toContain("Đang chờ chủ nhà duyệt");
    expect(owner).toContain("Mở Phê duyệt");
  });

  it("never offers the approval link to a member", () => {
    const member = render(pending, "member");
    expect(member).not.toContain("Mở Phê duyệt");
    expect(member).toContain("Chờ chủ nhà duyệt");
  });

  it("keeps the genuine refusal reason and names who refused", () => {
    const html = render(
      record({
        status: "cancelled",
        reasons: [{ code: "REJECTED_BY_OWNER", message: "Chủ nhà đã từ chối." }],
        verification: null,
        verified_value: null,
      }),
    );
    expect(html).toContain("Chủ nhà đã từ chối.");
    expect(html).toContain("Từ chối: Chủ nhà (demo)");
    expect(html).not.toContain("Đã duyệt");
  });

  it("keeps a failure reason and shows the approval separately from the result", () => {
    const html = render(
      record({
        status: "failed",
        reasons: [{ code: "GATEWAY_ERROR", message: "Cổng thiết bị từ chối lệnh." }],
        verification: null,
        verified_value: null,
      }),
    );
    expect(html).toContain("Không gửi được");
    expect(html).toContain("Cổng thiết bị từ chối lệnh.");
    expect(html).toContain("Đã duyệt: Chủ nhà (demo)");
  });
});
