// Retest 5: after a demo role switch the open page must be one the new role may open. The navigation, the page
// rendering and every in-page link read the same table, and a page the role may not open falls back to the dashboard.
import { describe, expect, it } from "vitest";
import type { Role } from "../api/types";
import { ALL_TABS, canOpenTab, effectiveTab } from "./tabPolicy";

const ROLES: Role[] = ["owner", "member", "guest"];

describe("which pages each role may open", () => {
  it("lets the owner open every page", () => {
    for (const tab of ALL_TABS) expect(canOpenTab("owner", tab)).toBe(true);
  });

  it("keeps approvals and AI activity owner-only, and lets a member use history and the assistant", () => {
    expect(canOpenTab("member", "approvals")).toBe(false);
    expect(canOpenTab("member", "governance")).toBe(false);
    expect(canOpenTab("member", "commands")).toBe(true);
    expect(canOpenTab("member", "assistant")).toBe(true);
  });

  it("gives a guest the read-only household pages only", () => {
    const allowed = ALL_TABS.filter((tab) => canOpenTab("guest", tab));
    expect(allowed).toEqual(["home", "model", "rooms", "scenes"]);
  });

  it("always allows the dashboard, so a fallback exists for every role", () => {
    for (const role of ROLES) expect(canOpenTab(role, "home")).toBe(true);
  });
});

describe("the page shown after a role change", () => {
  // The six transitions found in the retest, each from a populated owner page.
  const forbidden: { from: (typeof ALL_TABS)[number]; to: Role }[] = [
    { from: "assistant", to: "guest" },
    { from: "approvals", to: "guest" },
    { from: "governance", to: "guest" },
    { from: "commands", to: "guest" },
    { from: "approvals", to: "member" },
    { from: "governance", to: "member" },
  ];

  it.each(forbidden)("falls back from $from to the dashboard for a $to", ({ from, to }) => {
    expect(effectiveTab(to, from)).toBe("home");
  });

  it("keeps a page the new role may open", () => {
    expect(effectiveTab("member", "commands")).toBe("commands");
    expect(effectiveTab("member", "assistant")).toBe("assistant");
    expect(effectiveTab("guest", "rooms")).toBe("rooms");
    expect(effectiveTab("guest", "model")).toBe("model");
  });

  it("does not bring a forbidden page back on a later upgrade once the fallback is stored", () => {
    // Root stores the effective page, so the next role starts from the dashboard, not from the forbidden page.
    const stored = effectiveTab("guest", "approvals");
    expect(effectiveTab("owner", stored)).toBe("home");
  });
});
