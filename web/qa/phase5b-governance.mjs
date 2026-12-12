// Phase 5B governance checks on the lighting path: policy denial, unauthorized access, cross-home isolation,
// confirmed-state preservation, and no device-command side effects from simulation-time changes.
//
// Browser checks use the real page. API checks call the backend with the same dev identity header the browser uses
// (X-Dev-User) and need no screenshot, because they are not visual behaviour.
// Prerequisites as in phase5b-lighting-shots.mjs. Run from web/:
//   OUT_FILE=<file> node qa/phase5b-governance.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-governance.json";
const OUT_DIR = process.env.OUT_DIR ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5b-governance";
const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const LIVING_CEILING = "Đèn trần phòng khách";
const DEMO_LIGHT_ID = "dev-living-light";
mkdirSync(dirname(OUT_FILE), { recursive: true });
mkdirSync(OUT_DIR, { recursive: true });

const result = { measuredAt: new Date().toISOString(), browser: {}, api: {}, errors: [] };
const browser = await launch();

/** A browser session for one role, with the Living home as the only home in its session stub. */
async function livingSession(role, viewport = { width: 1440, height: 900 }) {
  const session = await openSession(browser, role, viewport);
  const roleName = role;
  await session.context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: `user-${roleName}`, email: `user-${roleName}@dev.invalid`, display_name: roleName },
        homes: [{ id: "home-living", name: "Nhà Living (giả lập)", role: roleName }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  session.page.on("pageerror", (e) => result.errors.push(`${role}: ${e.message}`));
  return session;
}

const markerOf = (page, name) => page.locator(`[aria-label^="${name}:"]`).first();
const apiGet = (session, path) => session.context.request.get(`${API}${path}`, { headers: { "X-Dev-User": session.userId } });

async function openPlan(page) {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.waitForTimeout(1500);
  const toggle = page.locator("button.button:has-text('Sơ đồ 2D')").first();
  if (await toggle.count()) await toggle.click();
  await markerOf(page, LIVING_CEILING).waitFor({ timeout: 20000 });
}

try {
  // A. Owner turns the living ceiling light on (confirmed state, the baseline for the denial below).
  const owner = await livingSession("owner");
  owner.userId = "user-owner";
  await openPlan(owner.page);
  const ownerMarker = markerOf(owner.page, LIVING_CEILING);
  if (!((await ownerMarker.getAttribute("aria-label")) ?? "").endsWith("Bật")) {
    await ownerMarker.click();
    await owner.page.locator(".drawer").getByRole("button", { name: "Bật", exact: true }).click();
    await owner.page.waitForFunction(() => document.querySelector("[aria-label^='Đèn trần phòng khách:']")?.getAttribute("aria-label")?.endsWith("Bật"), null, { timeout: 30000 });
    await owner.page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click();
  }
  result.browser.ownerBaseline = await markerOf(owner.page, LIVING_CEILING).getAttribute("aria-label");

  // B. Policy denial: a guest (lights need the member role) asks to turn the same light off.
  const guest = await livingSession("guest");
  guest.userId = "user-guest";
  await openPlan(guest.page);
  const guestBefore = await markerOf(guest.page, LIVING_CEILING).getAttribute("aria-label");
  await markerOf(guest.page, LIVING_CEILING).click();
  await guest.page.locator(".drawer").getByRole("button", { name: "Tắt", exact: true }).click();
  await guest.page.waitForFunction(() => document.querySelector("[aria-label^='Đèn trần phòng khách:']")?.getAttribute("aria-label")?.includes("Không được phép"), null, { timeout: 30000 }).catch(() => {});
  await guest.page.waitForTimeout(1500);
  const guestAfter = await markerOf(guest.page, LIVING_CEILING).getAttribute("aria-label");
  result.browser.guestDenial = { before: guestBefore, after: guestAfter, denied: (guestAfter ?? "").includes("Không được phép") };
  await guest.page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click().catch(() => {});

  // The confirmed state is unchanged: a fresh owner page still reads "Bật" and the 3D light stays on.
  await owner.page.reload({ waitUntil: "networkidle" });
  await owner.page.waitForSelector(".device-card", { timeout: 30000 });
  await owner.page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await owner.page.waitForTimeout(1500);
  const ownerAfterDenial = await owner.page.locator("[aria-label^='Đèn trần phòng khách:']").count();
  result.browser.ownerAfterDenial = ownerAfterDenial > 0 ? await owner.page.locator("[aria-label^='Đèn trần phòng khách:']").first().getAttribute("aria-label") : "marker not shown (3D view)";
  await guest.page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await guest.page.waitForTimeout(3000);
  await guest.page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT_DIR}/${PREFIX}-guest-after-denied-off-command.png` });

  // C. Simulation-time changes send no device command: count POST requests while the time changes.
  const posts = [];
  owner.page.on("request", (req) => {
    if (req.method() === "POST") posts.push(req.url());
  });
  const before = await apiGet(owner, "/api/v1/homes/home-living/devices").then((r) => r.json());
  await owner.page.getByRole("button", { name: /Mô hình 3D/ }).first().click().catch(() => {});
  await owner.page.locator("button.button:has-text('Mô hình 3D')").first().click().catch(() => {});
  await owner.page.locator("button.button:has-text('Sơ đồ 2D')").first().click().catch(() => {});
  await owner.page.locator("button.button:has-text('Mô hình 3D')").first().click().catch(() => {});
  await owner.page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
  const details = owner.page.locator("details", { has: owner.page.locator("summary", { hasText: "Kiểm tra chi tiết" }) });
  if ((await details.getAttribute("open")) === null) await owner.page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  for (const time of ["Sáng", "Trưa", "Hoàng hôn", "Đêm", "Sáng"]) {
    await owner.page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: time, exact: true }).click();
    await owner.page.waitForTimeout(800);
  }
  await owner.page.locator("input[aria-label='Chỉnh giờ mô phỏng']").fill("17.5");
  await owner.page.waitForTimeout(1200);
  const after = await apiGet(owner, "/api/v1/homes/home-living/devices").then((r) => r.json());
  const stateOf = (list) => JSON.stringify(list.map((d) => [d.id, d.capabilities.map((c) => [c.kind, c.value, c.status])]));
  result.browser.timeChangeSideEffects = { postRequests: posts.length, postUrls: posts.slice(0, 5), deviceStatesUnchanged: stateOf(before) === stateOf(after) };

  // D. API checks: unauthorized access, cross-home isolation, and the Legacy home view.
  const outsider = await openSession(browser, "owner", { width: 800, height: 600 });
  const strangerRes = await outsider.context.request.get(`${API}/api/v1/homes/home-living/devices`, { headers: { "X-Dev-User": "user-stranger" } });
  result.api.unauthorizedRead = { status: strangerRes.status() };
  const guestLivingRes = await apiGet(guest, "/api/v1/homes/home-living/devices");
  result.api.guestReadsLiving = { status: guestLivingRes.status() };
  const crossHome = await owner.context.request.post(`${API}/api/v1/homes/home-living/commands`, {
    headers: { "X-Dev-User": "user-owner", "x-csrf-token": "dev-csrf", "Content-Type": "application/json", "Idempotency-Key": `phase5b-cross-${Date.now()}` },
    data: { device_id: DEMO_LIGHT_ID, capability: "on_off", value: true },
  });
  result.api.crossHomeCommand = { status: crossHome.status(), body: (await crossHome.text()).slice(0, 300) };
  const legacyDevices = await apiGet(owner, "/api/v1/homes/home-demo/devices").then((r) => r.json());
  result.api.legacyDeviceIdsInLiving = legacyDevices.some((d) => String(d.id).startsWith("lh-"));
  result.api.livingDeviceCount = after.length;
  await outsider.context.close();
} finally {
  result.errors = result.errors.slice(0, 20);
  writeFileSync(OUT_FILE, JSON.stringify(result, null, 2), "utf-8");
  await browser.close();
}
console.log(JSON.stringify({ browser: result.browser, api: result.api }, null, 1));
console.log("errors:", result.errors.length);
