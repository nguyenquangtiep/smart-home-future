// M-09 check: while a demo role switch is pending, the previous role's shell is not shown; on success the new role's
// page is populated; a failed switch never leaves a blank page, and a revoked session returns to the login screen.
// Only the auth routes are answered in the browser (route.fulfill) and the held demo-login request is released by the
// script. Data requests go to the local API with the dev identity header for the current role. No credentials are used.
// Needs a local API (SMARTHOME_DEV_IDENTITY_ENABLED=true) and the Vite dev server.
// Example: BASE_URL=http://localhost:5187/ OUT=./m09-out node m09-role-switch.mjs
import { mkdirSync } from "node:fs";
import { BASE, launch } from "./lib.mjs";

const OUT = process.env.OUT ?? "m09-out";
mkdirSync(OUT, { recursive: true });

const VIEWPORTS = [
  { label: "desktop", width: 1440, height: 900, mobile: false },
  { label: "narrow", width: 360, height: 740, mobile: true },
];

const DEV_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };
const ROLE_NAME = { owner: "owner", member: "member", guest: "guest" };
const ROLE_LABEL_VI = { owner: "Chủ nhà", member: "Thành viên", guest: "Khách" };

function sessionFor(role) {
  return {
    user: { id: DEV_USER[role], email: `${DEV_USER[role]}@demo.invalid`, display_name: ROLE_NAME[role] },
    homes: [{ id: "home-demo", name: "Nhà mẫu (giả lập)", role: ROLE_NAME[role] }],
    csrf_token: `dev-csrf-${role}`,
  };
}

const results = [];
function expect(label, name, ok, detail = "") {
  results.push({ viewport: label, name, ok: Boolean(ok), detail });
}

/** One browser context whose auth answers are controlled by `scenario`; all other API calls reach the local API. */
async function openScenario(browser, viewport, scenario) {
  const context = await browser.newContext({
    viewport: { width: viewport.width, height: viewport.height },
    isMobile: viewport.mobile,
    hasTouch: viewport.mobile,
  });
  const state = { role: "owner", revoked: false, release: null };
  const held = new Promise((resolve) => {
    state.release = resolve;
  });
  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const json = (status, body) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/v1/auth/demo-options") return json(200, { roles: ["owner", "member", "guest"] });
    if (url.pathname === "/api/v1/auth/session") {
      if (state.revoked) return json(401, { detail: "Phiên không còn hợp lệ." });
      return json(200, sessionFor(state.role));
    }
    if (url.pathname === "/api/v1/auth/demo-login") {
      if (scenario.failSwitch) {
        await held;
        // The server may revoke the previous session as part of a switch; the scenario models that case.
        if (scenario.revoked) state.revoked = true;
        return json(500, { detail: "Máy chủ chưa đổi được phiên demo." });
      }
      await held;
      state.role = "guest";
      return json(200, sessionFor("guest"));
    }
    const headers = { ...request.headers(), "x-dev-user": DEV_USER[state.role] };
    return route.continue({ headers });
  });
  const page = await context.newPage();
  return { context, page, state, releaseSwitch: () => state.release() };
}

async function shellText(page) {
  return page.evaluate(() => ({
    hasSwitchSelect: document.querySelector(".demo-switch select") !== null,
    hasPhePhuyet: document.body.innerText.includes("Phê duyệt"),
    deviceCards: document.querySelectorAll(".device-card").length,
    hasAlert: document.querySelector('[role="alert"]')?.textContent ?? null,
    placeholder: document.querySelector(".content[aria-busy='true']") !== null,
    loginForm: document.body.innerText.includes("Đăng nhập"),
    bodyLength: document.body.innerText.trim().length,
  }));
}

const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    // Scenario 1: switch to guest succeeds.
    {
      const { context, page, releaseSwitch } = await openScenario(browser, vp, { revoked: false, failSwitch: false });
      await page.goto(BASE);
      await page.locator(".demo-switch select").waitFor();
      await page.waitForFunction(() => document.querySelectorAll(".device-card").length > 0);
      const beforeSwitch = await shellText(page);
      expect(vp.label, "owner shell shows the approvals entry before the switch", beforeSwitch.hasPhePhuyet);

      await page.locator(".demo-switch select").selectOption("guest");
      await page.getByText(`Đang chuyển sang vai trò ${ROLE_LABEL_VI.guest}`).waitFor();
      const pending = await shellText(page);
      expect(vp.label, "pending: placeholder replaces the shell", pending.placeholder && pending.deviceCards === 0);
      expect(vp.label, "pending: no old-role switch, approvals entry or device card rendered", !pending.hasSwitchSelect && !pending.hasPhePhuyet && pending.deviceCards === 0, JSON.stringify(pending));
      await page.screenshot({ path: `${OUT}/${vp.label}-pending.png` });

      releaseSwitch();
      await page.waitForFunction(() => document.querySelector(".demo-switch select")?.value === "guest");
      await page.waitForFunction(() => document.querySelectorAll(".device-card").length > 0, null, { timeout: 15000 });
      const after = await shellText(page);
      expect(vp.label, "success: guest page is populated", after.deviceCards > 0 && !after.placeholder, `cards ${after.deviceCards}`);
      expect(vp.label, "success: no approvals entry for the guest", !after.hasPhePhuyet);
      expect(vp.label, "success: no switch error shown", after.hasAlert === null);
      await page.screenshot({ path: `${OUT}/${vp.label}-guest.png` });
      await context.close();
    }

    // Scenario 2: the switch fails but the session is still valid; the owner's page returns with an error.
    {
      const { context, page, releaseSwitch } = await openScenario(browser, vp, { revoked: false, failSwitch: true });
      await page.goto(BASE);
      await page.locator(".demo-switch select").waitFor();
      await page.waitForFunction(() => document.querySelectorAll(".device-card").length > 0);
      await page.locator(".demo-switch select").selectOption("guest");
      await page.getByText(`Đang chuyển sang vai trò ${ROLE_LABEL_VI.guest}`).waitFor();
      releaseSwitch();
      await page.getByRole("alert").filter({ hasText: "Không đổi được vai trò" }).waitFor({ timeout: 15000 });
      await page.waitForFunction(() => document.querySelectorAll(".device-card").length > 0, null, { timeout: 15000 });
      const failed = await shellText(page);
      expect(vp.label, "failed switch, valid session: owner page is back and populated", failed.deviceCards > 0 && !failed.placeholder && failed.hasSwitchSelect);
      expect(vp.label, "failed switch, valid session: error is shown once at page level", failed.hasAlert !== null && failed.hasAlert.includes("Không đổi được vai trò"));
      await context.close();
    }

    // Scenario 3: the switch fails and the session was revoked; the person returns to the login screen with a notice.
    {
      const { context, page, releaseSwitch } = await openScenario(browser, vp, { revoked: true, failSwitch: true });
      await page.goto(BASE);
      await page.locator(".demo-switch select").waitFor();
      await page.waitForFunction(() => document.querySelectorAll(".device-card").length > 0);
      await page.locator(".demo-switch select").selectOption("guest");
      await page.getByText(`Đang chuyển sang vai trò ${ROLE_LABEL_VI.guest}`).waitFor();
      releaseSwitch();
      await page.getByText("Phiên đã kết thúc. Hãy đăng nhập lại.").waitFor({ timeout: 15000 });
      const revoked = await shellText(page);
      expect(vp.label, "failed switch, revoked session: login screen with notice, no stale shell", revoked.loginForm && !revoked.hasSwitchSelect && revoked.deviceCards === 0 && revoked.bodyLength > 0);
      await context.close();
    }
  }
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
for (const r of results) {
  console.log(`${r.ok ? "PASS" : "FAIL"} [${r.viewport}] ${r.name}${r.detail ? ` (${r.detail})` : ""}`);
}
console.log(`${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
