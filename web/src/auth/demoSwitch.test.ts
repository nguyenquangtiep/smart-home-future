import { describe, expect, it } from "vitest";
import { ApiError } from "../api/client";
import type { SessionResponse } from "../api/types";
import { settleAfterFailedSwitch } from "./SessionContext";

const session = { user: { display_name: "Demo" } } as unknown as SessionResponse;

describe("settleAfterFailedSwitch (M-09)", () => {
  it("keeps the person signed in with the re-read session and shows the switch error", async () => {
    const settled = await settleAfterFailedSwitch(() => Promise.resolve(session));
    expect(settled.state).toEqual({ status: "authenticated", session });
    expect(settled.switchError).toBe("Không đổi được vai trò. Hãy thử lại.");
  });

  it("returns to the login screen with a session-ended notice when the server rejects the session", async () => {
    const settled = await settleAfterFailedSwitch(() => Promise.reject(new ApiError(401, "unauthenticated", "x")));
    expect(settled.state).toEqual({ status: "anonymous", notice: "Phiên đã kết thúc. Hãy đăng nhập lại." });
    expect(settled.switchError).toBeNull();
  });

  it("never leaves the previous role's data in place when the re-read fails for another reason", async () => {
    const settled = await settleAfterFailedSwitch(() => Promise.reject(new ApiError(503, "unavailable", "Máy chủ bận.")));
    expect(settled.state).toEqual({ status: "anonymous", notice: "Máy chủ bận." });
    expect(settled.switchError).toBeNull();
  });

  it("falls back to the generic message when the re-read fails without an API error", async () => {
    const settled = await settleAfterFailedSwitch(() => Promise.reject(new TypeError("network")));
    expect(settled.state).toEqual({
      status: "anonymous",
      notice: "Không đổi được vai trò. Hãy thử lại.",
    });
  });
});
