// Phase 5A renderer lifecycle check on the real Living 3D page. Measures frame activity and renderer counters with
// the ?stats=1 probe (src/twin/LivingStats3D.tsx). It repeats quality switching, time switching, 2D/3D switching and
// camera drags, and checks that the canvas stops rendering once the scene is static (idle rendering).
// It also aborts the GLB model requests to check that the procedural fallback keeps the scene rendering.
// Prerequisites: same as phase5a-day-night-shots.mjs (API with Living home, Vite on BASE_URL).
// Run from web/:  OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5a-renderer-lifecycle.json node qa/phase5a-renderer-lifecycle.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5a-renderer-lifecycle.json";
const IDLE_MS = 3000;
const WARMUP_WAIT_MS = 5000;
const SETTLE_MS = 3000;
const TIME_LABELS = ["Sáng", "Trưa", "Hoàng hôn", "Đêm"];
const QUALITY_CYCLE = ["low", "medium", "high", "medium", "low", "medium"];
const VIEW_CYCLES = 5;

const results = { measuredAt: new Date().toISOString().slice(0, 10), checks: {}, errors: [] };
const record = (name, value) => {
  results.checks[name] = value;
  console.log(name, JSON.stringify(value));
};

mkdirSync(dirname(OUT_FILE), { recursive: true });
const browser = await launch();
try {
  const session = await openSession(browser, "owner", { width: 1440, height: 900 });
  const page = session.page;
  // Browser-side session stub: only the Living home is listed, so the page opens it directly.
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
  page.on("pageerror", (e) => results.errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") results.errors.push(`console: ${m.text()}`);
  });

  const stats = () => page.evaluate(() => {
    const s = window.__livingStats;
    if (s === undefined) return null;
    return { frames: s.frames, drawCalls: s.drawCalls, triangles: s.triangles, textures: s.textures, geometries: s.geometries, sceneGeometries: s.sceneGeometries, sceneMeshes: s.sceneMeshes, programs: s.programs };
  });
  const frames = async () => (await stats())?.frames ?? -1;
  const timeButton = (label) => page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: label, exact: true });
  // The inspection details are opened once: the summary toggles, so clicking it again would close them.
  const inspectionDetails = page.locator("details", { has: page.locator("summary", { hasText: "Kiểm tra chi tiết" }) });
  const qualitySelect = () => page.locator("label", { hasText: "Chất lượng" }).locator("select");
  const viewToggle = () => page.locator(".stage button").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ }).first();

  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 30000 });
  await page.getByRole("button", { name: "Phòng khách · ngang mắt" }).click();
  if ((await inspectionDetails.getAttribute("open")) === null) await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  // The warm-up after mounting lasts about 4 seconds (RenderWarmup in LivingHouse3D.tsx); wait it out before the idle window.
  await page.waitForTimeout(WARMUP_WAIT_MS);

  // 1. Idle rendering: once static, the canvas must not keep rendering.
  const idleA = await frames();
  await page.waitForTimeout(IDLE_MS);
  const idleB = await frames();
  record("idle_frames_while_static", { windowMs: IDLE_MS, frames: idleB - idleA });

  // 2. Time switching: frames are requested only for the transition, then stop.
  const timeChecks = [];
  for (const label of TIME_LABELS) {
    const before = await frames();
    await timeButton(label).click();
    await page.waitForTimeout(250);
    const during = await frames();
    await page.waitForTimeout(SETTLE_MS);
    const settled = await frames();
    await page.waitForTimeout(IDLE_MS);
    const idle = await frames();
    timeChecks.push({ time: label, framesDuringTransition: during - before, framesUntilSettled: settled - before, framesAfterSettled: idle - settled, counters: await stats() });
  }
  record("time_switching", timeChecks);

  // 3. Quality switching: renderer counters must stay bounded over repeated cycles.
  const qualityChecks = [];
  for (const [index, level] of QUALITY_CYCLE.entries()) {
    const select = qualitySelect();
    await select.selectOption(level);
    await page.waitForTimeout(SETTLE_MS);
    qualityChecks.push({ cycle: index + 1, quality: level, counters: await stats() });
  }
  record("quality_switching", qualityChecks);

  // 4. 2D/3D switching: the canvas is unmounted from the view, not left rendering.
  const viewChecks = [];
  for (let cycle = 1; cycle <= VIEW_CYCLES; cycle += 1) {
    await viewToggle().click();
    await page.waitForTimeout(1200);
    const plan = await frames();
    await page.waitForTimeout(IDLE_MS);
    const planIdle = await frames();
    await viewToggle().click();
    await page.waitForTimeout(SETTLE_MS);
    viewChecks.push({ cycle, framesWhileIn2D: planIdle - plan, counters: await stats() });
  }
  record("view_switching_2d_3d", viewChecks);

  // 5. Continuous camera interaction: a drag renders frames; releasing it stops them.
  const canvas = page.locator(".stage__canvas canvas:visible").first();
  const box = await canvas.boundingBox();
  const dragStart = await frames();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  for (let step = 0; step < 40; step += 1) {
    await page.mouse.move(box.x + box.width / 2 + step * 4, box.y + box.height / 2 + step * 1.5);
    await page.waitForTimeout(16);
  }
  await page.mouse.up();
  await page.waitForTimeout(1500);
  const dragEnd = await frames();
  await page.waitForTimeout(IDLE_MS);
  record("camera_drag", { framesDuringDrag: dragEnd - dragStart, framesAfterRelease: (await frames()) - dragEnd });

  await session.context.close();

  // 6. GLB failure: the model files are unavailable; the procedural twin must still render without page errors.
  const failing = await openSession(browser, "owner", { width: 1440, height: 900 });
  const failPage = failing.page;
  const warnings = [];
  failPage.on("console", (m) => {
    if (m.type() === "warning" && m.text().includes("living-assets")) warnings.push(m.text());
  });
  failPage.on("pageerror", (e) => results.errors.push(`glb-failure pageerror: ${e.message}`));
  await failing.context.route("**/models/**", (route) => route.abort());
  await failing.context.route("**/api/v1/auth/session", (route) =>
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
  await failPage.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await failPage.waitForSelector(".device-card", { timeout: 30000 });
  await failPage.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await failPage.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 30000 });
  await failPage.getByRole("button", { name: "Phòng khách · ngang mắt" }).click();
  await failPage.waitForTimeout(SETTLE_MS);
  const failFrames = await failPage.evaluate(() => window.__livingStats?.frames ?? -1);
  record("glb_failure_fallback", { framesRendered: failFrames, assetWarnings: warnings.length, sample: warnings.slice(0, 2) });
  await failing.context.close();
} finally {
  await browser.close();
}

const pageErrors = results.errors.filter((e) => e.startsWith("pageerror"));
results.pageErrorCount = pageErrors.length;
writeFileSync(OUT_FILE, JSON.stringify(results, null, 2), "utf-8");
console.log(`page errors: ${pageErrors.length}; console errors: ${results.errors.length - pageErrors.length}`);
console.log(`written: ${OUT_FILE}`);
