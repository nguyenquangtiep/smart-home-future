import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RoleSwitchPending } from "./RoleSwitchPending";

describe("RoleSwitchPending (M-09)", () => {
  it("names the target role and renders no navigation or action of the previous role", () => {
    const html = renderToStaticMarkup(<RoleSwitchPending role="guest" />);
    expect(html).toContain("Đang chuyển sang vai trò Khách");
    expect(html).toContain('role="status"');
    expect(html).not.toContain("<nav");
    expect(html).not.toContain("<button");
    expect(html).not.toContain("<select");
    expect(html).not.toContain("Phê duyệt");
    expect(html).not.toContain("Chủ nhà");
  });
});
