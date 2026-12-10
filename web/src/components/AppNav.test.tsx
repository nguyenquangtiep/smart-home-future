import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AppNav } from "./AppNav";

const noop = () => undefined;

describe("AI activity navigation is owner-only", () => {
  it("hides the AI activity entry unless the caller is an owner", () => {
    const html = renderToStaticMarkup(<AppNav tab="home" onChange={noop} variant="side" />);
    expect(html).not.toContain("Hoạt động AI");
  });

  it("shows the AI activity entry to owners on the desktop navigation", () => {
    const html = renderToStaticMarkup(
      <AppNav tab="home" onChange={noop} variant="side" showGovernance={true} />,
    );
    expect(html).toContain("Hoạt động AI");
  });

  it("keeps AI activity behind 'Thêm' on phones, still reachable for owners", () => {
    const html = renderToStaticMarkup(
      <AppNav tab="home" onChange={noop} variant="bottom" showGovernance={true} />,
    );
    expect(html).toContain("Thêm");
    expect(html).not.toContain("Hoạt động AI");
  });
});

describe("everyday navigation", () => {
  it("lists the everyday tabs first on desktop, with history and AI activity after a divider", () => {
    const html = renderToStaticMarkup(
      <AppNav tab="home" onChange={noop} variant="side" showGovernance={true} />,
    );
    expect(html.indexOf("Trợ lý")).toBeLessThan(html.indexOf("nav__divider"));
    expect(html.indexOf("nav__divider")).toBeLessThan(html.indexOf("Lịch sử"));
    expect(html.indexOf("nav__divider")).toBeLessThan(html.indexOf("Hoạt động AI"));
  });

  it("does not show history to guests on either copy", () => {
    for (const variant of ["side", "bottom"] as const) {
      const html = renderToStaticMarkup(
        <AppNav tab="home" onChange={noop} variant={variant} showHistory={false} />,
      );
      expect(html).not.toContain("Lịch sử");
    }
  });
});
