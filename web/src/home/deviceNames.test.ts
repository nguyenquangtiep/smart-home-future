import { describe, expect, it } from "vitest";
import { shortDeviceName } from "./deviceNames";

describe("shortDeviceName", () => {
  it("drops the room name that the group heading already shows", () => {
    expect(shortDeviceName("Đèn trần phòng khách", "Phòng khách")).toBe("Đèn trần");
    expect(shortDeviceName("Cảm biến nhiệt ẩm phòng khách", "Phòng khách")).toBe("Cảm biến nhiệt ẩm");
  });

  it("matches the room name regardless of case", () => {
    expect(shortDeviceName("Đèn phòng NGỦ", "Phòng ngủ")).toBe("Đèn");
  });

  it("keeps the name when it does not end with the room, so nothing is hidden by mistake", () => {
    expect(shortDeviceName("Khóa cửa chính", "Phòng khách")).toBe("Khóa cửa chính");
    expect(shortDeviceName("Đèn phòng khách phụ", "Phòng khách")).toBe("Đèn phòng khách phụ");
  });

  it("keeps the full name when the room name is the whole name", () => {
    expect(shortDeviceName("Phòng khách", "Phòng khách")).toBe("Phòng khách");
  });
});
