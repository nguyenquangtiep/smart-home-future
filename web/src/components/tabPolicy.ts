import type { Role } from "../api/types";

export type Tab = "home" | "model" | "rooms" | "scenes" | "commands" | "approvals" | "assistant" | "governance";

export const ALL_TABS: readonly Tab[] = ["home", "model", "rooms", "scenes", "commands", "approvals", "assistant", "governance"];

/**
 * The pages each role may open. The navigation, the page rendering and every in-page link read this one table, so a
 * page is never listed, shown or linked for a role that may not open it. The server stays the authority for the data:
 * this only decides which page the shell shows. Guests cannot read history or plan; approvals and AI activity are
 * owner-only reads.
 */
const ROLE_TABS: Record<Role, ReadonlySet<Tab>> = {
  owner: new Set<Tab>(ALL_TABS),
  member: new Set<Tab>(["home", "model", "rooms", "scenes", "commands", "assistant"]),
  guest: new Set<Tab>(["home", "model", "rooms", "scenes"]),
};

/** Page shown when the requested one is not allowed. Every role may open it. */
export const FALLBACK_TAB: Tab = "home";

export function canOpenTab(role: Role, tab: Tab): boolean {
  return ROLE_TABS[role].has(tab);
}

/** The page to show for a role: the requested page when the role may open it, otherwise the dashboard. */
export function effectiveTab(role: Role, requested: Tab): Tab {
  return canOpenTab(role, requested) ? requested : FALLBACK_TAB;
}
