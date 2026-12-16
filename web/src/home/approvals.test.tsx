import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ApiError } from "../api/client";
import type { PendingApproval } from "../api/types";
import { AppNav } from "../components/AppNav";
import { ApprovalsPage } from "../pages/ApprovalsPage";
import { actionableApprovals, decisionErrorText, type ApprovalsValue } from "./useApprovals";

const NOW = Date.parse("2026-12-10T10:00:00Z");

function item(overrides: Partial<PendingApproval> = {}, expires = "2026-12-10T10:02:00Z"): PendingApproval {
  return {
    command: {
      id: "cmd-1",
      home_id: "home-demo",
      device_id: "dev-front-lock",
      capability: "lock",
      value: "unlocked",
      status: "awaiting_confirmation",
      reasons: [{ code: "CONFIRMATION_REQUIRED", message: "Thao tác trên Khóa cửa chính (security) cần chủ nhà xác nhận." }],
      created_at: "2026-12-10T09:58:30Z",
      updated_at: "2026-12-10T09:58:30Z",
      confirmation_expires_at: expires,
      verification: null,
      verified_value: null,
    },
    requester_name: "Thành viên",
    requester_role: "member",
    device_name: "Khóa cửa chính",
    room_id: "room-living",
    room_name: "Phòng khách",
    safety: "security",
    expires_at: expires,
    ...overrides,
  };
}

function value(items: PendingApproval[], overrides: Partial<ApprovalsValue> = {}): ApprovalsValue {
  return {
    state: { status: "ready", items },
    actionable: items,
    deciding: new Set(),
    notice: null,
    reload: () => undefined,
    decide: async () => undefined,
    ...overrides,
  };
}

const noop = () => undefined;

describe("only actionable requests are offered", () => {
  it("drops expired and already decided requests even before the next refresh", () => {
    const live = item();
    const expired = item({ command: { ...item().command, id: "cmd-2" } }, "2026-12-10T09:59:00Z");
    const decided = item({ command: { ...item().command, id: "cmd-3", status: "succeeded" } });
    expect(actionableApprovals([live, expired, decided], NOW).map((i) => i.command.id)).toEqual(["cmd-1"]);
  });

  it("explains concurrent decisions and expiry instead of failing silently", () => {
    expect(decisionErrorText(new ApiError(409, "NOT_AWAITING", "x"))).toContain("đã được xử lý hoặc đã hết hạn");
    expect(decisionErrorText(new ApiError(403, "FORBIDDEN_ROLE", "x"))).toContain("không còn quyền");
    // A lost answer is never retried automatically.
    expect(decisionErrorText(new TypeError("fetch failed"))).toContain("không gửi lại lệnh tự động");
  });
});

describe("approval centre page", () => {
  it("shows requester, device, room, action, reason, risk, times and both decisions", () => {
    const html = renderToStaticMarkup(<ApprovalsPage approvals={value([item()])} onOpenHistory={noop} />);
    for (const text of ["Thành viên", "Khóa cửa chính", "Phòng khách", "<strong>Mở khóa</strong>", "cần chủ nhà xác nhận", "An ninh", "Hết hạn", "Phê duyệt", "Từ chối"]) {
      expect(html).toContain(text);
    }
    expect(html).toContain("1 yêu cầu đang chờ phê duyệt");
  });

  it("keeps a lock request's action as the action and translates the safety class in the reason (L-01, L-03)", () => {
    const html = renderToStaticMarkup(<ApprovalsPage approvals={value([item()])} onOpenHistory={noop} />);
    expect(html).not.toContain("Đang mở khóa");
    expect(html).not.toContain("Khóa → ");
    expect(html).toContain("(an ninh)");
    expect(html).not.toContain("(security)");
  });

  it("has clear empty, loading and error states", () => {
    expect(renderToStaticMarkup(<ApprovalsPage approvals={value([])} onOpenHistory={noop} />)).toContain("Không có yêu cầu nào đang chờ");
    expect(
      renderToStaticMarkup(<ApprovalsPage approvals={value([], { state: { status: "loading" } })} onOpenHistory={noop} />),
    ).toContain("Đang tải yêu cầu phê duyệt");
    expect(
      renderToStaticMarkup(
        <ApprovalsPage approvals={value([], { state: { status: "error", message: "Không tải được." } })} onOpenHistory={noop} />,
      ),
    ).toContain("Thử lại");
  });

  it("disables the buttons of a request whose decision is in flight", () => {
    const html = renderToStaticMarkup(
      <ApprovalsPage approvals={value([item()], { deciding: new Set(["cmd-1"]) })} onOpenHistory={noop} />,
    );
    expect(html).toContain("Đang xử lý…");
    expect(html.match(/disabled=""/g)?.length).toBeGreaterThanOrEqual(2);
  });
});

describe("navigation entry", () => {
  it("is owner-only and shows the pending count on both navigation copies", () => {
    expect(renderToStaticMarkup(<AppNav tab="home" onChange={noop} variant="side" />)).not.toContain("Phê duyệt");
    for (const variant of ["side", "bottom"] as const) {
      const html = renderToStaticMarkup(
        <AppNav tab="home" onChange={noop} variant={variant} showApprovals={true} pendingApprovals={3} />,
      );
      expect(html).toContain("Phê duyệt");
      expect(html).toContain("3 yêu cầu đang chờ");
      expect(html).toContain("nav__badge");
    }
  });

  it("shows no badge when nothing is pending", () => {
    const html = renderToStaticMarkup(<AppNav tab="home" onChange={noop} variant="side" showApprovals={true} pendingApprovals={0} />);
    expect(html).not.toContain("nav__badge");
  });
});
