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

  it("reads the validation envelope and names the fields without the request source", () => {
    const body = {
      detail: [
        { loc: ["body", "name"], msg: "Quá ngắn.", type: "string_too_short" },
        { loc: ["body", "steps", 0, "device_id"], msg: "Thiếu giá trị bắt buộc.", type: "missing" },
      ],
      code: "VALIDATION_ERROR",
      message: "Dữ liệu gửi lên chưa hợp lệ.",
    };
    expect(readErrorDetail(body)).toEqual({
      code: "VALIDATION_ERROR",
      message: "Dữ liệu gửi lên chưa hợp lệ. Trường cần sửa: name, steps.0.device_id.",
    });
  });

  it("keeps the bare message when the validation items name no field", () => {
    const body = { detail: [{ msg: "Quá ngắn.", type: "string_too_short" }], code: "VALIDATION_ERROR", message: "Dữ liệu." };
    expect(readErrorDetail(body)).toEqual({ code: "VALIDATION_ERROR", message: "Dữ liệu." });
  });

  it("does not read a list detail that lacks the top-level code and message", () => {
    expect(readErrorDetail({ detail: [{ loc: ["body", "name"], msg: "x", type: "missing" }] })).toBeNull();
  });

  it("keeps the field name when the location is a single part", () => {
    const body = { detail: [{ loc: ["query"], msg: "x", type: "missing" }], code: "VALIDATION_ERROR", message: "Dữ liệu." };
    expect(readErrorDetail(body)?.message).toBe("Dữ liệu. Trường cần sửa: query.");
  });
});
