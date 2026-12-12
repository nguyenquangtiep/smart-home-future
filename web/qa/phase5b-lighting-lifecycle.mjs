// Phase 5B renderer lifecycle with lights: invalidation after a confirmed light change, time changes, quality, floor
// views, repeated house switching, GLB failure, camera interaction and idle rendering. Counters come from the ?stats=1
// probe (LivingStats3D.tsx). Results are written as JSON; the file is never overwritten unless OUT_FILE names it.
//
// Prerequisites as in phase5b-lighting-shots.mjs. Run from web/:
//   PHASE_PREFIX=phase5b-02 OUT_FILE=<file> node qa/phase5b-lighting-lifecycle.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-lighting-lifecycle.json";
mkdirSync(dirname(OUT_FILE), { recursive: true });
const STATS_URL = `${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`;
const LIVING_CEILING = "Đèn trần phòng khách";
const MASTER_A = "Đèn đầu giường A phòng ngủ chính";

const result = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader (software WebGL); not a physical GPU", checks: {}, errors: [] };
const browser = await launch();
const session = await openSession(browser, "owner", { width: 1440, height: 900 });
const page = session.page;
page.on("pageerror", (e) => result.errors.push(e.message));
page.on("console", (m) => {
  if (m.type() === "error") result.errors.push(`console: ${m.text()}`);
});
await session.context.route("**/api/v1/auth/session", (route) =>
  route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
      homes: [{ id: "home-living", name: "Nhà Living (giả lập)", role: "owner" }],
      csrf_token: "dev-csrf",
    }),
  }),
);

const snapshot = () =>
  page.evaluate(() => {
    const s = window.__livingStats;
    if (!s) return null;
    return { frames: s.frames, drawCalls: s.drawCalls, triangles: s.triangles, textures: s.textures, geometries: s.geometries, sceneGeometries: s.sceneGeometries, programs: s.programs, activeLights: s.activeLights, activeSpotLights: s.activeSpotLights, shadowPasses: s.shadowPasses };
  });
const wait = (ms) => page.waitForTimeout(ms);
const markerOf = (name) => page.locator(`[aria-label^="${name}:"]`).first();
const confirmedOn = async (name) => ((await markerOf(name).getAttribute("aria-label")) ?? "").endsWith("Bật");

async function switchView(target) {
  const wanted = target === "2d" ? "Sơ đồ 2D" : "Mô hình 3D";
  const toggle = page.locator(`button.button:has-text('${wanted}')`).first();
  if (await toggle.count()) {
    await toggle.click();
    await wait(1200);
  }
  if (target === "2d") await markerOf(LIVING_CEILING).waitFor({ timeout: 15000 });
  else await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
  // The 3D scene takes seconds to rebuild on a software renderer. Wait until the page responds before the next click.
  await waitForResponsivePage(page);
}

/** Sets a light through the 2D marker and the device drawer. Returns the time between the label change and the next frame that shows the change. */
async function setLightMeasured(name, wantOn, key) {
  // The confirmed state is read from the 2D marker, so the 2D plan must be shown first. A read made while the 3D view
  // is shown waits for a marker that is not in the page and fails by timeout.
  await switchView("2d");
  if ((await confirmedOn(name)) === wantOn) return null;
  // The 2D plan shows only the floors selected in 3D, so the whole house is selected before switching.
  await switchView("3d");
  await page.getByRole("button", { name: "Đặt lại", exact: true }).click();
  await page.getByRole("button", { name: "Toàn nhà", exact: true }).click();
  await waitForResponsivePage(page);
  await page.waitForTimeout(1500);
  await switchView("2d");
  await page.evaluate((label) => {
    window.__labelChangedAt = null;
    const marker = document.querySelector(`[aria-label^="${label}:"]`);
    if (marker === null) return;
    new MutationObserver(() => {
      if (window.__labelChangedAt === null) window.__labelChangedAt = performance.now();
    }).observe(marker, { attributes: true, attributeFilter: ["aria-label"] });
  }, name);
  await markerOf(name).click();
  await page.waitForSelector(".drawer", { timeout: 10000 });
  await page.locator(".drawer").getByRole("button", { name: wantOn ? "Bật" : "Tắt", exact: true }).click();
  await page.waitForFunction(
    ({ label, wanted }) => {
      const marker = document.querySelector(`[aria-label^="${label}:"]`);
      return marker !== null && marker.getAttribute("aria-label").endsWith(wanted ? "Bật" : "Tắt");
    },
    { label: name, wanted: wantOn },
    { timeout: 30000 },
  );
  await page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click();
  const latency = await page.evaluate(async () => {
    const before = window.__livingStats?.activeLights ?? null;
    for (let i = 0; i < 400; i++) {
      const s = window.__livingStats;
      if (s !== undefined && s.activeLights !== before && window.__labelChangedAt !== null) {
        return { ms: Math.round(performance.now() - window.__labelChangedAt), activeLightsBefore: before, activeLightsAfter: s.activeLights };
      }
      await new Promise((r) => setTimeout(r, 10));
    }
    return null;
  });
  result.checks[key] = result.checks[key] ?? {};
  result.checks[key].latency = latency;
  return latency;
}

async function show3D(time, quality = "medium", room = "Phòng khách · ngang mắt") {
  await switchView("3d");
  const details = page.locator("details", { has: page.locator("summary", { hasText: "Kiểm tra chi tiết" }) });
  if ((await details.getAttribute("open")) === null) await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  await page.locator("label", { hasText: "Chất lượng" }).locator("select").selectOption(quality);
  await page.getByRole("button", { name: room }).click();
  await page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: time, exact: true }).click();
  await waitForResponsivePage(page);
  await wait(2500);
}

try {
  await page.goto(STATS_URL, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await wait(1500);

  // Start: night, living ceiling light off, and the frame counter settles.
  await switchView("2d");
  await page.getByRole("button", { name: "Toàn nhà", exact: true }).click().catch(() => {});
  if (await confirmedOn(LIVING_CEILING)) await setLightMeasured(LIVING_CEILING, false, "lightOff");
  await show3D("Đêm");

  // 1. Idle rendering when nothing changes.
  const idle0 = await snapshot();
  await wait(3000);
  const idle1 = await snapshot();
  result.checks.idleRendering = { framesIn3s: idle1.frames - idle0.frames };

  // 2. Confirmed light change: invalidation, latency and shader program count.
  const beforeOn = await snapshot();
  const latencyOn = await setLightMeasured(LIVING_CEILING, true, "lightOn");
  await show3D("Đêm");
  const afterOn = await snapshot();
  result.checks.lightOn = { latency: latencyOn, framesFromCommandToSettled: afterOn.frames - beforeOn.frames, activeLights: [beforeOn.activeLights, afterOn.activeLights], programs: [beforeOn.programs, afterOn.programs], drawCalls: [beforeOn.drawCalls, afterOn.drawCalls], shadowPasses: afterOn.shadowPasses };
  const beforeOff = await snapshot();
  await setLightMeasured(LIVING_CEILING, false, "lightOff2");
  await show3D("Đêm");
  const afterOff = await snapshot();
  result.checks.lightOff = { activeLights: [beforeOff.activeLights, afterOff.activeLights], programs: [beforeOff.programs, afterOff.programs] };

  // 3. Simulation time change: invalidation without a device change.
  const beforeTime = await snapshot();
  await show3D("Trưa");
  const afterTime = await snapshot();
  result.checks.timeChange = { framesDuringTransition: afterTime.frames - beforeTime.frames, activeLights: [beforeTime.activeLights, afterTime.activeLights] };

  // 4. Quality presets: lights, shadow passes and resource counts for each level, then back to medium.
  result.checks.quality = [];
  for (const quality of ["low", "medium", "high", "medium"]) {
    await show3D("Đêm", quality);
    await wait(1500);
    const s = await snapshot();
    result.checks.quality.push({ quality, ...s });
  }

  // 5. Floor views.
  result.checks.floorViews = [];
  for (const floor of ["Tầng trệt", "Tầng lầu", "Toàn nhà"]) {
    await page.getByRole("button", { name: floor, exact: true }).click();
    await wait(2000);
    result.checks.floorViews.push({ floor, ...(await snapshot()) });
  }

  // 6. Repeated house switching: leave the model page for the dashboard and come back.
  result.checks.houseSwitching = [];
  for (let cycle = 1; cycle <= 3; cycle++) {
    await page.locator("nav button, nav a").filter({ hasText: "Tổng quan" }).first().click();
    await wait(1200);
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await wait(2000);
    result.checks.houseSwitching.push({ cycle, ...(await snapshot()) });
  }

  // 7. Camera interaction: frames during a drag and after release.
  const box = await page.locator(".stage__canvas canvas:visible").first().boundingBox();
  const dragStart = await snapshot();
  if (box) {
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    for (let i = 0; i < 30; i++) await page.mouse.move(box.x + box.width / 2 + i * 6, box.y + box.height / 2, { steps: 1 });
    await page.mouse.up();
  }
  const dragEnd = await snapshot();
  await wait(2000);
  const dragSettled = await snapshot();
  result.checks.cameraDrag = { framesDuringAndRelease: dragEnd.frames - dragStart.frames, framesAfter2s: dragSettled.frames - dragEnd.frames };
} catch (error) {
  result.failures = [String(error.message).slice(0, 400)];
  result.diagnostics = await writeFailureDiagnostics(page, dirname(OUT_FILE), `${process.env.PHASE_PREFIX ?? "phase5b-lifecycle"}-failure`, '[aria-label^="Đèn trần phòng khách:"]').catch((e) => ({ error: e.message }));
  throw error;
} finally {
  result.errors = result.errors.slice(0, 20);
  writeFileSync(OUT_FILE, JSON.stringify(result, null, 2), "utf-8");
  await browser.close();
}
console.log("written:", OUT_FILE, "errors:", result.errors.length);
