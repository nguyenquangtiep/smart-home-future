// Retest 5 follow-up: the open page after a demo role switch. A switch to a role that may not open the current page
// lands on the dashboard ("Tổng quan") at once, never on an empty main area, and a later switch back to a stronger role
// does not bring the forbidden page back. A page the new role may open stays open. Covers the six forbidden
// transitions (owner → guest from Trợ lý, Phê duyệt, Hoạt động AI, Lịch sử; owner → member from Phê duyệt and
// Hoạt động AI), the allowed ones (owner → member on Lịch sử and Trợ lý), the later upgrade, the pending placeholder
// and the guest's absence of protected pages, on a desktop and a narrow phone viewport.
// Only the auth routes are answered in the browser; data goes to the local API with the dev identity of the current
// role. The script writes nothing outside the local API's in-memory state (it sends no command). No credentials.
// Needs a local API (SMARTHOME_DEV_IDENTITY_ENABLED=true) and the Vite dev server.
// BASE_URL must be a plain http:// URL on a literal loopback address (the browser context sends dev identity
// headers); anything else is refused before a browser starts. Requests of the context to any other origin are aborted.
// Every wait is bounded, and RUN_TIMEOUT_MS (default 20 min) ends a stuck run.
// Example: BASE_URL=http://127.0.0.1:5199/ OUT=./r6-out node r6-role-tab-fallback.mjs
import { mkdirSync } from "node:fs";
import { launch } from "./lib.mjs";
import { confineContextToOrigin, guardLoopbackUrlsOrExit, startRunWatchdog, withTimeout } from "./loopbackGuard.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const ORIGIN = guardLoopbackUrlsOrExit({ BASE_URL: BASE }).BASE_URL.origin;
startRunWatchdog(Number(process.env.RUN_TIMEOUT_MS ?? 20 * 60 * 1000));
/** Upper bounds of the harness's own waits; the functional assertions keep their own timeouts. */
const ACTION_TIMEOUT_MS = 30000;
const SWITCH_HOLD_MS = 30000;
const SWITCH_REQUEST_MS = 10000;
const CLOSE_TIMEOUT_MS = 30000;

const OUT = process.env.OUT ?? "r6-out";
mkdirSync(OUT, { recursive: true });

const VIEWPORTS = [
  { label: "desktop", width: 1440, height: 900, mobile: false },
  { label: "narrow", width: 360, height: 740, mobile: true },
];

const DEV_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };
const ROLE_LABEL_VI = { owner: "Chủ nhà", member: "Thành viên", guest: "Khách" };
/** Navigation labels; the secondary ones sit behind "Thêm" on phones. */
const TAB = {
  home: { label: "Tổng quan", secondary: false },
  assistant: { label: "Trợ lý", secondary: false },
  approvals: { label: "Phê duyệt", secondary: false },
  commands: { label: "Lịch sử", secondary: true },
  governance: { label: "Hoạt động AI", secondary: true },
};
/** Root element of each page that holds role-protected content. None may exist in a guest's DOM, hidden or not. */
const PROTECTED_PAGE = {
  assistant: ".assistant-page",
  approvals: ".approvals-page",
  governance: ".gov-page",
  commands: ".history-head",
};

function sessionFor(role) {
  return {
    user: { id: DEV_USER[role], email: `${DEV_USER[role]}@demo.invalid`, display_name: role },
    homes: [{ id: "home-demo", name: "Nhà mẫu (giả lập)", role }],
    csrf_token: `dev-csrf-${role}-${Date.now()}`,
  };
}

const results = [];
function expect(label, name, ok, detail = "") {
  results.push({ viewport: label, name, ok: Boolean(ok), detail });
}

async function openContext(browser, viewport) {
  const context = await browser.newContext({
    viewport: { width: viewport.width, height: viewport.height },
    isMobile: viewport.mobile,
    hasTouch: viewport.mobile,
    // Also sent on the realtime socket's handshake, which context.route() does not see; updated on every switch.
    extraHTTPHeaders: { "X-Dev-User": DEV_USER.owner },
  });
  context.setDefaultTimeout(ACTION_TIMEOUT_MS);
  context.setDefaultNavigationTimeout(ACTION_TIMEOUT_MS);
  await confineContextToOrigin(context, ORIGIN);
  const state = { role: "owner", release: null };
  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== ORIGIN) return route.abort("blockedbyclient");
    const json = (status, body) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/v1/auth/demo-options") return json(200, { roles: ["owner", "member", "guest"] });
    if (url.pathname === "/api/v1/auth/session") return json(200, sessionFor(state.role));
    if (url.pathname === "/api/v1/auth/demo-login") {
      const { role } = JSON.parse(request.postData() ?? "{}");
      // Held until the script has checked the pending placeholder; a hold that is never released ends with a 504.
      const released = await withTimeout(
        new Promise((resolve) => {
          state.release = () => resolve(true);
        }),
        SWITCH_HOLD_MS,
        "demo switch hold",
      ).catch(() => false);
      if (!released) {
        state.release = null;
        return json(504, { detail: "QA hold not released" });
      }
      state.role = role;
      await context.setExtraHTTPHeaders({ "X-Dev-User": DEV_USER[role] });
      return json(200, sessionFor(role));
    }
    return route.continue({ headers: { ...request.headers(), "x-dev-user": DEV_USER[state.role] } });
  });
  const page = await context.newPage();
  return { context, page, state };
}

async function waitForDashboard(page) {
  await page.waitForFunction(() => document.querySelectorAll(".dashboard .device-card").length > 0, null, { timeout: 20000 });
}

/** Opens a page through the visible navigation of this viewport, as a person would. */
async function openTab(page, vp, tab) {
  const { label, secondary } = TAB[tab];
  if (vp.mobile) {
    const nav = page.locator(".nav--bottom");
    if (secondary) await nav.getByRole("button", { name: "Thêm" }).click();
    await nav.locator(".nav__item", { hasText: label }).first().click();
  } else {
    await page.locator(".nav--side .nav__item", { hasText: label }).first().click();
  }
  await page.waitForFunction((text) => document.querySelector(".topbar__page")?.textContent === text, label);
}

async function switchRole(page, state, role) {
  await page.locator(".demo-switch select").selectOption(role);
  await page.getByText(`Đang chuyển sang vai trò ${ROLE_LABEL_VI[role]}`).waitFor();
  const pending = await page.evaluate(() => ({
    placeholder: document.querySelector(".content[aria-busy='true']") !== null,
    shellGone: document.querySelector(".demo-switch select") === null && document.querySelector(".nav") === null,
    cards: document.querySelectorAll(".device-card").length,
  }));
  const deadline = Date.now() + SWITCH_REQUEST_MS;
  while (state.release === null) {
    if (Date.now() > deadline) throw new Error(`demo switch request not received within ${SWITCH_REQUEST_MS} ms`);
    await page.waitForTimeout(20);
  }
  state.release();
  state.release = null;
  await page.waitForFunction((r) => document.querySelector(".demo-switch select")?.value === r, role, { timeout: 20000 });
  return pending;
}

/** What the settled shell shows: page title, highlighted nav entry, main-area content and protected pages present. */
async function shellState(page, vp, protectedPages) {
  return page.evaluate(
    ({ mobile, protectedPages: selectors }) => {
      const main = document.querySelector("main.content");
      const contentChildren = main === null ? [] : [...main.children].filter((el) => !el.classList.contains("safety"));
      const visibleContent = contentChildren.filter((el) => !el.hidden && el.getBoundingClientRect().height > 0);
      const nav = document.querySelector(mobile ? ".nav--bottom" : ".nav--side");
      const navLabels = nav === null ? [] : [...nav.querySelectorAll(".nav__item")].map((el) => el.textContent.trim());
      return {
        title: document.querySelector(".topbar__page")?.textContent ?? null,
        current: nav?.querySelector(".nav__item[aria-current='page']")?.textContent.trim() ?? null,
        visibleContent: visibleContent.length,
        mainText: (main?.innerText ?? "").trim().length,
        deviceCards: document.querySelectorAll(".dashboard .device-card").length,
        protectedPresent: Object.entries(selectors)
          .filter(([, selector]) => document.querySelector(selector) !== null)
          .map(([tab]) => tab),
        navLabels,
        hasAlert: document.querySelector('[role="alert"]')?.textContent ?? null,
      };
    },
    { mobile: vp.mobile, protectedPages },
  );
}

/** Pages a role may open, as listed in the navigation (the "Thêm" button only groups the secondary ones). */
const FORBIDDEN_NAV = {
  guest: ["Trợ lý", "Phê duyệt", "Lịch sử", "Hoạt động AI"],
  member: ["Phê duyệt", "Hoạt động AI"],
};

const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    const transitions = [
      { from: "assistant", to: "guest", expected: "home" },
      { from: "approvals", to: "guest", expected: "home" },
      { from: "governance", to: "guest", expected: "home" },
      { from: "commands", to: "guest", expected: "home" },
      { from: "approvals", to: "member", expected: "home" },
      { from: "governance", to: "member", expected: "home" },
      { from: "commands", to: "member", expected: "commands" },
      { from: "assistant", to: "member", expected: "assistant" },
    ];
    for (const t of transitions) {
      const name = `owner on ${TAB[t.from].label} → ${ROLE_LABEL_VI[t.to]}`;
      const { context, page, state } = await openContext(browser, vp);
      try {
        await page.goto(BASE);
        await waitForDashboard(page);
        await openTab(page, vp, t.from);
        const pending = await switchRole(page, state, t.to);
        expect(vp.label, `${name}: pending placeholder replaces the shell`, pending.placeholder && pending.shellGone && pending.cards === 0, JSON.stringify(pending));
        if (t.expected === "home") await waitForDashboard(page).catch(() => undefined);
        else await page.waitForFunction((text) => document.querySelector(".topbar__page")?.textContent === text, TAB[t.expected].label, { timeout: 10000 }).catch(() => undefined);
        await page.waitForTimeout(300);
        const after = await shellState(page, vp, PROTECTED_PAGE);
        const expectedLabel = TAB[t.expected].label;
        expect(vp.label, `${name}: lands on ${expectedLabel}`, after.title === expectedLabel && after.current === (vp.mobile && TAB[t.expected].secondary ? "Thêm" : expectedLabel), JSON.stringify({ title: after.title, current: after.current }));
        expect(vp.label, `${name}: main area is not blank`, after.visibleContent > 0 && after.mainText > 0, JSON.stringify({ visible: after.visibleContent, text: after.mainText }));
        if (t.expected === "home") expect(vp.label, `${name}: dashboard is populated`, after.deviceCards > 0, `cards ${after.deviceCards}`);
        const forbiddenShown = after.navLabels.filter((label) => FORBIDDEN_NAV[t.to].includes(label));
        expect(vp.label, `${name}: navigation offers only permitted pages`, forbiddenShown.length === 0, forbiddenShown.join(", "));
        if (t.to === "guest") {
          expect(vp.label, `${name}: no protected page in the guest's DOM`, after.protectedPresent.length === 0, after.protectedPresent.join(", "));
        } else {
          const leaked = after.protectedPresent.filter((tab) => tab === "approvals" || tab === "governance");
          expect(vp.label, `${name}: no owner-only page in the member's DOM`, leaked.length === 0, leaked.join(", "));
        }
        expect(vp.label, `${name}: no switch error`, after.hasAlert === null, after.hasAlert ?? "");
        await page.screenshot({ path: `${OUT}/${vp.label}-${t.from}-to-${t.to}.png` });

        // Later upgrade back to owner: the forbidden page must not come back; an allowed page stays.
        if (t.to === "guest" || t.expected === "home") {
          await switchRole(page, state, "owner");
          await waitForDashboard(page).catch(() => undefined);
          await page.waitForTimeout(300);
          const upgraded = await shellState(page, vp, PROTECTED_PAGE);
          expect(vp.label, `${name} → ${ROLE_LABEL_VI.owner}: stays on Tổng quan, forbidden page not resurrected`, upgraded.title === "Tổng quan" && upgraded.deviceCards > 0, JSON.stringify({ title: upgraded.title, cards: upgraded.deviceCards }));
          // The owner can still open the page normally afterwards.
          await openTab(page, vp, t.from);
          const reopened = await shellState(page, vp, PROTECTED_PAGE);
          expect(vp.label, `${name} → ${ROLE_LABEL_VI.owner}: ${TAB[t.from].label} opens again on request`, reopened.title === TAB[t.from].label && reopened.visibleContent > 0, JSON.stringify({ title: reopened.title, visible: reopened.visibleContent }));
        }
      } catch (error) {
        expect(vp.label, `${name}: scenario completed`, false, error.message.split("\n")[0]);
        await page.screenshot({ path: `${OUT}/${vp.label}-${t.from}-to-${t.to}-error.png` }).catch(() => undefined);
      } finally {
        await withTimeout(context.close(), CLOSE_TIMEOUT_MS, "context close").catch(() => undefined);
      }
    }

    // Guest → member upgrade after a fallback from History lands on the dashboard, not on History.
    {
      const { context, page, state } = await openContext(browser, vp);
      const name = "owner on Lịch sử → Khách → Thành viên";
      try {
        await page.goto(BASE);
        await waitForDashboard(page);
        await openTab(page, vp, "commands");
        await switchRole(page, state, "guest");
        await waitForDashboard(page);
        await switchRole(page, state, "member");
        await waitForDashboard(page).catch(() => undefined);
        await page.waitForTimeout(300);
        const after = await shellState(page, vp, PROTECTED_PAGE);
        expect(vp.label, `${name}: member lands on Tổng quan`, after.title === "Tổng quan" && after.deviceCards > 0, JSON.stringify({ title: after.title, cards: after.deviceCards }));
      } catch (error) {
        expect(vp.label, `${name}: scenario completed`, false, error.message.split("\n")[0]);
      } finally {
        await withTimeout(context.close(), CLOSE_TIMEOUT_MS, "context close").catch(() => undefined);
      }
    }
  }
} finally {
  await withTimeout(browser.close(), CLOSE_TIMEOUT_MS, "browser close").catch(() => undefined);
}

const failed = results.filter((r) => !r.ok);
for (const r of results) {
  console.log(`${r.ok ? "PASS" : "FAIL"} [${r.viewport}] ${r.name}${r.detail ? ` (${r.detail})` : ""}`);
}
console.log(`${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
