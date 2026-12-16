// L-01/L-02/L-03: lock commands name their action, never a state arrow, and backend safety class words are shown in
// Vietnamese. These checks pin the copy that the approval, command, drawer and plan screens share.
import { describe, expect, it } from "vitest";
import type { CapabilityView } from "../api/types";
import { capabilityText } from "./deviceView";
import {
  commandSentNote,
  commandText,
  formatPendingValue,
  formatValue,
  localizeReasonMessage,
  lockTargetPhrase,
  reasonText,
} from "./labels";

describe("lock command wording (L-01, L-02)", () => {
  it("names the lock action for a command, without a state arrow", () => {
    expect(commandText("lock", "unlocked")).toBe("Mở khóa");
    expect(commandText("lock", "locked")).toBe("Khóa");
  });

  it("never shows the forbidden pairings", () => {
    const texts = [commandText("lock", "unlocked"), commandText("lock", "locked"), formatPendingValue("lock", "unlocked")];
    for (const text of texts) {
      expect(text).not.toBe("Khóa → Đang mở khóa");
      expect(text).not.toContain("Mở khóa Khóa");
    }
  });

  it("uses the state label Đã mở khóa for a finished unlock and Đang mở khóa only for a pending one", () => {
    expect(formatValue("lock", "unlocked")).toBe("Đã mở khóa");
    expect(formatValue("lock", "locked")).toBe("Đã khóa");
    expect(formatPendingValue("lock", "unlocked")).toBe("Đang mở khóa");
    expect(formatPendingValue("lock", "locked")).toBe("Đang khóa");
  });

  it("shows a pending lock as its current state followed by the pending state", () => {
    const capability = {
      kind: "lock",
      status: "pending",
      value: "locked",
      source: null,
      observed_at: null,
      pending_value: "unlocked",
      pending_command_id: "cmd-1",
      quality_reason: null,
    } as CapabilityView;
    expect(capabilityText(capability)).toBe("Đã khóa → Đang mở khóa");
  });

  it("keeps the other capabilities' command rows as label and value", () => {
    expect(commandText("on_off", true)).toBe("Bật / tắt → Bật");
    expect(commandText("temperature", 25, ": ")).toBe("Nhiệt độ: 25°C");
    expect(commandText("on_off", false, " ")).toBe("Bật / tắt Tắt");
  });

  it("removes the device's own 'Khóa' noun from a sentence that already says 'mở khóa'", () => {
    expect(lockTargetPhrase("Khóa cửa chính")).toBe("cửa chính");
    expect(`Yêu cầu mở khóa ${lockTargetPhrase("Khóa cửa chính")} sẽ được gửi`).not.toContain("Khóa Khóa");
    // A name without the lock noun is kept as is.
    expect(lockTargetPhrase("Cửa ra vào")).toBe("Cửa ra vào");
  });
});

describe("refused history rows (M-06)", () => {
  it("says a refused command was not sent, and adds nothing for commands that were", () => {
    expect(commandSentNote("rejected")).toBe("chưa gửi tới thiết bị");
    expect(commandSentNote("succeeded")).toBeNull();
    expect(commandSentNote("failed")).toBeNull();
  });
});

describe("safety class words in backend reasons (L-03)", () => {
  it("maps an exposed security or high_power class word to Vietnamese", () => {
    expect(localizeReasonMessage("Thao tác trên Khóa cửa chính (security) cần chủ nhà xác nhận.")).toBe(
      "Thao tác trên Khóa cửa chính (an ninh) cần chủ nhà xác nhận.",
    );
    expect(localizeReasonMessage("Thiết bị công suất (high_power) cần xác nhận.")).toBe(
      "Thiết bị công suất (công suất lớn) cần xác nhận.",
    );
    expect(reasonText("CONFIRMATION_REQUIRED", "Cần xác nhận (security).")).not.toMatch(/security|high_power/);
  });

  it("leaves messages without a class word unchanged, and uses the code label when there is no message", () => {
    expect(localizeReasonMessage("Thiết bị đang mất kết nối.")).toBe("Thiết bị đang mất kết nối.");
    expect(reasonText("DEVICE_OFFLINE")).toBe("Thiết bị đang mất kết nối.");
  });
});
