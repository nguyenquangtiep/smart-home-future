import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { QuotaDetail } from "./QuotaDetail";

const LINES = ["Hôm nay: còn 3 trên 10 lượt.", "Phút này: còn 2 trên 3 lượt."];

describe("quota details are a popover, not an in-flow expansion (N-05)", () => {
  it("renders only the toggle while closed, so the composer layout is unchanged", () => {
    const html = renderToStaticMarkup(<QuotaDetail lines={LINES} />);
    expect(html).toContain("quota-detail__toggle");
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('aria-controls="');
    expect(html).not.toContain("quota-detail__panel");
    expect(html).not.toContain(LINES[0]);
  });

  it("is a real button, so Enter and Space open it from the keyboard", () => {
    const html = renderToStaticMarkup(<QuotaDetail lines={LINES} />);
    expect(html).toMatch(/<button[^>]*type="button"[^>]*quota-detail__toggle/);
  });
});
