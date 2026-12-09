import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AppNav } from "./AppNav";

const noop = () => undefined;

describe("governance navigation is owner-only", () => {
  it("hides the governance tab unless the caller is an owner", () => {
    const html = renderToStaticMarkup(<AppNav tab="home" onChange={noop} variant="side" />);
    expect(html).not.toContain("Quản trị AI");
  });

  it("shows the governance tab to owners on both navigation copies", () => {
    for (const variant of ["side", "bottom"] as const) {
      const html = renderToStaticMarkup(
        <AppNav tab="home" onChange={noop} variant={variant} showGovernance={true} />,
      );
      expect(html).toContain("Quản trị AI");
    }
  });
});
