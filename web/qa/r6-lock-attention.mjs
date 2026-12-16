// Retest 5 follow-up: the dashboard "Cần chú ý" list warns about a door lock whose fresh reported state is unlocked.
// Owner and member see one warning for the lock, next to the existing items; the warning opens the existing device
// drawer, whose standard "Khóa" control locks it again, and the warning disappears once the lock reports locked.
// A guest never sees it, also when a fixture hands the guest an unredacted lock reading.
// The lock is unlocked through the local API's simulator (owner command plus the owner's own confirmation) and locked
// again through the dashboard drawer. Only the auth routes are answered in the browser; for the unredacted guest
// fixture the home snapshot is rewritten in the browser and the realtime socket is held silent. Local API state is
// in memory only. No credentials and no real device.
// Needs a local API (SMARTHOME_DEV_IDENTITY_ENABLED=true) and the Vite dev server.
// Safety: BASE_URL and API_URL must be plain http:// URLs on a literal loopback address without credentials, checked
// before any browser starts or request is sent. API requests refuse redirects. Before any lock command the runner
// checks that the home is simulated and the lock is served by the simulator with a simulator-reported reading; any
// other answer stops the run. Requests of the browser context to any other origin are aborted. Every wait is
// bounded, and RUN_TIMEOUT_MS (default 15 min) ends a stuck run.
// Example: BASE_URL=http://127.0.0.1:5199/ API_URL=http://127.0.0.1:8765 OUT=./r6-out node r6-lock-attention.mjs
import { mkdirSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { launch } from "./lib.mjs";
import { confineContextToOrigin, guardLoopbackUrlsOrExit, startRunWatchdog, withTimeout } from "./loopbackGuard.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const urls = guardLoopbackUrlsOrExit({ BASE_URL: BASE, API_URL: process.env.API_URL ?? "http://127.0.0.1:8765" });
const ORIGIN = urls.BASE_URL.origin;
const API_ORIGIN = urls.API_URL.origin;
startRunWatchdog(Number(process.env.RUN_TIMEOUT_MS ?? 15 * 60 * 1000));
/** Upper bounds of the harness's own waits; the functional assertions keep their own timeouts. */
const API_TIMEOUT_MS = 10000;
const ACTION_TIMEOUT_MS = 30000;
const CLOSE_TIMEOUT_MS = 30000;

const OUT = process.env.OUT ?? "r6-out";
mkdirSync(OUT, { recursive: true });

const HOME = "home-demo";
const LOCK = "dev-front-lock";
const LOCK_NAME = "Khóa cửa chính";
const DEV_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };

const VIEWPORTS = [
  { label: "desktop", width: 1440, height: 900, mobile: false },
  { label: "narrow", width: 360, height: 740, mobile: true },
];

const results = [];
function expect(label, name, ok, detail = "") {
  results.push({ viewport: label, name, ok: Boolean(ok), detail });
}

/** Local API call as the owner. Only the validated loopback origin; a redirect is an error; bounded in time. */
async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(new URL(path, API_ORIGIN), {
    method,
    redirect: "error",
    signal: AbortSignal.timeout(API_TIMEOUT_MS),
    headers: { "X-Dev-User": DEV_USER.owner, "Content-Type": "application/json", "Idempotency-Key": randomUUID() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: response.status, payload: await response.json().catch(() => null) };
}

/**
 * The lock's capability, after checking that it is the simulator fixture: the home is simulated, the lock is served by
 * the simulator gateway and its reading is simulator-reported. Anything else throws, so no command is ever sent to a
 * lock that might be real.
 */
async function lockCapability() {
  const { status, payload } = await api(`/api/v1/homes/${HOME}`);
  if (status !== 200 || payload === null) throw new Error(`home read failed with HTTP ${status}`);
  if (payload.home?.simulated !== true) throw new Error("home is not marked simulated");
  const device = payload.devices?.find((d) => d.id === LOCK);
  if (device === undefined || device.gateway !== "simulator") throw new Error(`${LOCK} is not served by the simulator`);
  const cap = device.capabilities.find((c) => c.kind === "lock");
  if (cap === undefined || cap.source !== "simulated") throw new Error(`${LOCK} reading is not simulator-reported`);
  return cap;
}

async function waitForLock(value, timeoutMs = 15000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const cap = await lockCapability();
    if (cap.value === value && cap.status !== "pending") return cap;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`lock did not report ${value} within ${timeoutMs} ms`);
}

/** Sets the simulated lock through the normal command path (an unlock needs the owner's own confirmation). */
async function setLock(value) {
  // Checked right before every command, not only once at start.
  const current = await lockCapability();
  if (current.value === value && current.status !== "pending") return current;
  const { payload } = await api(`/api/v1/homes/${HOME}/commands`, {
    method: "POST",
    body: { device_id: LOCK, capability: "lock", value },
  });
  if (payload?.status === "awaiting_confirmation") {
    await api(`/api/v1/homes/${HOME}/commands/${payload.id}/confirmation`, { method: "POST", body: { approve: true } });
  }
  return waitForLock(value);
}

async function openAs(browser, viewport, role, { unredactedGuestFixture = false } = {}) {
  const context = await browser.newContext({
    viewport: { width: viewport.width, height: viewport.height },
    isMobile: viewport.mobile,
    hasTouch: viewport.mobile,
    // Also sent on the realtime socket's handshake, which context.route() does not see.
    extraHTTPHeaders: { "X-Dev-User": DEV_USER[role] },
  });
  context.setDefaultTimeout(ACTION_TIMEOUT_MS);
  context.setDefaultNavigationTimeout(ACTION_TIMEOUT_MS);
  await confineContextToOrigin(context, ORIGIN);
  const session = {
    user: { id: DEV_USER[role], email: `${DEV_USER[role]}@dev.invalid`, display_name: role },
    homes: [{ id: HOME, name: "Nhà mẫu (giả lập)", role }],
    csrf_token: `dev-csrf-${role}`,
  };
  if (unredactedGuestFixture) {
    // Without a snapshot from the socket the page keeps the REST home, which this fixture rewrites.
    await context.routeWebSocket("**/api/**", () => undefined);
  }
  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== ORIGIN) return route.abort("blockedbyclient");
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/v1/auth/session") return json(session);
    if (url.pathname === "/api/v1/auth/demo-options") return json({ roles: [] });
    const headers = { ...request.headers(), "x-dev-user": DEV_USER[role] };
    if (unredactedGuestFixture && url.pathname === `/api/v1/homes/${HOME}` && request.method() === "GET") {
      const response = await route.fetch({ headers, maxRedirects: 0, timeout: API_TIMEOUT_MS });
      const body = await response.json();
      const lock = body.devices.find((d) => d.id === LOCK);
      lock.capabilities = [
        { kind: "lock", status: "simulated", value: "unlocked", source: "simulated", observed_at: new Date().toISOString(), pending_value: null, pending_command_id: null, quality_reason: null },
      ];
      return route.fulfill({ response, json: body });
    }
    return route.continue({ headers });
  });
  const page = await context.newPage();
  await page.goto(BASE);
  await page.waitForFunction(() => document.querySelectorAll(".dashboard .device-card").length > 0, null, { timeout: 20000 });
  return { context, page };
}

/** The attention list as rendered: every row's text and whether it is the unlocked-lock warning. */
async function attention(page) {
  return page.evaluate(() => {
    const items = [...document.querySelectorAll(".attention .attention__item")];
    return {
      heading: document.querySelector("#attention-title")?.textContent ?? null,
      rows: items.map((el) => el.textContent.trim()),
      unlocked: items.filter((el) => el.classList.contains("attention__item--unlocked")).map((el) => el.textContent.trim()),
    };
  });
}

async function waitForUnlockedWarning(page, present, timeoutMs = 10000) {
  await page
    .waitForFunction((want) => (document.querySelector(".attention__item--unlocked") !== null) === want, present, { timeout: timeoutMs })
    .catch(() => undefined);
}

// Pre-flight, before the browser starts: the lock must be the simulator fixture.
try {
  await lockCapability();
} catch (error) {
  const cause = error.cause?.message ? ` (${error.cause.message})` : "";
  console.error(`REFUSED: ${error.message}${cause}. No browser was started and no command was sent.`);
  process.exit(2);
}

const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    // Owner: locked → no warning; unlocked → one warning; warning → drawer → "Khóa" → warning gone.
    {
      await setLock("locked");
      const { context, page } = await openAs(browser, vp, "owner");
      try {
        const locked = await attention(page);
        expect(vp.label, "owner, lock locked: no unlocked-lock warning", locked.unlocked.length === 0, JSON.stringify(locked.rows));
        const baselineRows = locked.rows.length;

        await setLock("unlocked");
        await waitForUnlockedWarning(page, true);
        const open = await attention(page);
        expect(vp.label, "owner, lock confirmed unlocked: exactly one warning for the lock", open.unlocked.length === 1 && open.unlocked[0].includes(LOCK_NAME), JSON.stringify(open.unlocked));
        expect(vp.label, "owner: warning names the unlocked state in Vietnamese", open.unlocked.some((text) => text.includes("Đã mở khóa")), JSON.stringify(open.unlocked));
        expect(vp.label, "owner: lock listed once (no duplicate row)", open.rows.filter((text) => text.includes(LOCK_NAME)).length === 1, JSON.stringify(open.rows));
        expect(vp.label, "owner: existing attention items retained", open.rows.length === baselineRows + 1, `${baselineRows} → ${open.rows.length}`);
        await page.screenshot({ path: `${OUT}/${vp.label}-owner-unlocked-warning.png` });

        await page.locator(".attention__item--unlocked").click();
        const drawer = page.locator(".drawer");
        await drawer.waitFor();
        const title = await drawer.locator("#drawer-title").textContent();
        expect(vp.label, "owner: warning opens the lock's existing drawer", title === LOCK_NAME, title ?? "");
        const lockButton = drawer.getByRole("button", { name: "Khóa", exact: true });
        expect(vp.label, "owner: drawer offers the standard Khóa control", (await lockButton.count()) === 1);
        await page.screenshot({ path: `${OUT}/${vp.label}-owner-drawer.png` });

        // The intentional local re-lock goes through the app's own drawer control, still only on the simulator fixture.
        await lockCapability();
        await lockButton.click();
        await waitForLock("locked");
        await waitForUnlockedWarning(page, false);
        const relocked = await attention(page);
        expect(vp.label, "owner: warning disappears after the confirmed re-lock", relocked.unlocked.length === 0 && !relocked.rows.some((t) => t.includes(LOCK_NAME)), JSON.stringify(relocked.rows));
        expect(vp.label, "owner: drawer shows the lock as locked", (await drawer.locator(".capability__value").first().textContent())?.includes("Đã khóa"));
      } catch (error) {
        expect(vp.label, "owner scenario completed", false, error.message.split("\n")[0]);
        await page.screenshot({ path: `${OUT}/${vp.label}-owner-error.png` }).catch(() => undefined);
      } finally {
        await withTimeout(context.close(), CLOSE_TIMEOUT_MS, "context close").catch(() => undefined);
      }
    }

    // Member: sees the warning and the drawer with the standard control (an unlock would still need the owner).
    {
      await setLock("unlocked");
      const { context, page } = await openAs(browser, vp, "member");
      try {
        await waitForUnlockedWarning(page, true);
        const open = await attention(page);
        expect(vp.label, "member, lock confirmed unlocked: one warning", open.unlocked.length === 1, JSON.stringify(open.unlocked));
        await page.locator(".attention__item--unlocked").click();
        await page.locator(".drawer").waitFor();
        expect(vp.label, "member: drawer offers the standard Khóa control", (await page.locator(".drawer").getByRole("button", { name: "Khóa", exact: true }).count()) === 1);
        await page.screenshot({ path: `${OUT}/${vp.label}-member-drawer.png` });
      } catch (error) {
        expect(vp.label, "member scenario completed", false, error.message.split("\n")[0]);
      } finally {
        await withTimeout(context.close(), CLOSE_TIMEOUT_MS, "context close").catch(() => undefined);
      }
    }

    // Guest: no warning from the redacted server data, and none from an unredacted fixture either.
    for (const fixture of [false, true]) {
      const name = fixture ? "guest with unredacted fixture" : "guest";
      const { context, page } = await openAs(browser, vp, "guest", { unredactedGuestFixture: fixture });
      try {
        await page.waitForTimeout(1000);
        const view = await attention(page);
        const bodyText = await page.evaluate(() => document.body.innerText);
        expect(vp.label, `${name}, lock unlocked: no unlocked-lock warning`, view.unlocked.length === 0, JSON.stringify(view.rows));
        expect(vp.label, `${name}: lock not listed in Cần chú ý`, !view.rows.some((t) => t.includes(LOCK_NAME)), JSON.stringify(view.rows));
        if (!fixture) expect(vp.label, `${name}: no lock state anywhere on the dashboard`, !bodyText.includes("Đã mở khóa"));
        await page.screenshot({ path: `${OUT}/${vp.label}-${fixture ? "guest-fixture" : "guest"}.png` });
      } catch (error) {
        expect(vp.label, `${name} scenario completed`, false, error.message.split("\n")[0]);
      } finally {
        await withTimeout(context.close(), CLOSE_TIMEOUT_MS, "context close").catch(() => undefined);
      }
    }
    await setLock("locked");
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
