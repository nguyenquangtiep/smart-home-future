import { describe, expect, it } from "vitest";
import { readErrorDetail } from "./client";

describe("readErrorDetail", () => {
  it("reads the backend error envelope", () => {
    expect(readErrorDetail({ detail: { code: "CSRF_FAILED", message: "Thiếu mã" } })).toEqual({
      code: "CSRF_FAILED",
      message: "Thiếu mã",
    });
  });

  it("returns null for bodies that are not the error envelope", () => {
    expect(readErrorDetail(null)).toBeNull();
    expect(readErrorDetail({ status: "rejected" })).toBeNull();
    expect(readErrorDetail({ detail: "plain text" })).toBeNull();
    expect(readErrorDetail({ detail: { code: "X" } })).toBeNull();
  });
});
