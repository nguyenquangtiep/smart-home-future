// Phase 5B final renderer lifecycle check on the real application (CP1 of the resume brief).
// Covers: scroll zoom, pan, room switching, floor switching, quality switching, Living/Legacy home switching
// (10 cycles), 2D/3D switching (10 cycles), a confirmed device-state change while the 3D view is open,
// GLB failure and recovery, and resource counters after every cycle.
// Counters come from the ?stats=1 probe (src/twin/LivingStats3D.tsx). The probe is removed when the canvas
// unmounts, so counters are read while the 3D view is shown and each cycle restarts them.
// Run from web/ with the API (Living home enabled) on 8000 and Vite on BASE_URL:
//   RUN_ID=run1 node qa/phase5b-final-lifecycle.mjs
// Outputs go to ../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-final-<RUN_ID>-*.{json,png}.
import { mkdirSync, writeFileSync } from "node:fs";
import { BASE, launch, openSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID ?? "run1";
const OUT_DIR = process.env.OUT_DIR ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living";
const PREFIX = `phase5b-final-${RUN_ID}`;
const HOME_CYCLES = Number(process.env.HOME_CYCLES ?? 10);
const VIEW_CYCLES = Number(process.env.VIEW_CYCLES ?? 10);
const LIGHT = { id: "lh-light-living-ceiling", name: "Đèn trần phòng khách" };
const VIEWPORT = { width: 1440, height: 900 };

mkdirSync(OUT_DIR, { recursive: true });
const result = { runId: RUN_ID, measuredAt: new Date().toISOString(), checks: {}, cycles: {}, errors: [], failures: [] };
const log = (name, value) => {
  result.checks[name] = value;
  console.log(name, JSON.stringify(value));
};
const save = () => writeFileSync(`${OUT_DIR}/${PREFIX}.json`, JSON.stringify(result, null, 2), "utf-8");

/** Both homes listed in the session stub, so the page can switch between them. Data stays real. */
async function openBothHomes(browser) {
  const session = await openSession(browser, "owner", VIEWPORT);
  await session.context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
        homes: [
          { id: "home-living", name: "Nhà Living (giả lập)", role: "owner" },
          { id: "home-demo", name: "Nhà mẫu (giả lập)", role: "owner" },
        ],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  session.page.on("pageerror", (e) => result.errors.push(`pageerror: ${e.message}`));
  session.page.on("console", (m) => {
    if (m.type() === "error") result.errors.push(`console: ${m.text().slice(0, 200)}`);
  });
  return session;
}

const counters = (page) =>
  page.evaluate(() => {
    const s = window.__livingStats;
    if (s === undefined) return null;
    return { frames: s.frames, drawCalls: s.drawCalls, triangles: s.triangles, textures: s.textures, geometries: s.geometries, programs: s.programs, activeLights: s.activeLights, shadowPasses: s.shadowPasses };
  });
const framesNow = async (page) => (await counters(page))?.frames ?? -1;

/** Frames delivered in a window; after the scene is static this should be 0 (idle rendering). */
async function framesOver(page, ms) {
  const a = await framesNow(page);
  await page.waitForTimeout(ms);
  return (await framesNow(page)) - a;
}

async function step(name, fn, page, label = name) {
  try {
    return await fn();
  } catch (error) {
    result.failures.push({ step: name, error: error.message.slice(0, 400) });
    result.checks[`${name}__failed`] = true;
    await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-${label}`).catch(() => {});
    save();
    return undefined;
  }
}

const viewToggle = (page) => page.locator(".stage button").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ }).first();
const floorButton = (page, name) => page.getByRole("button", { name, exact: true });

async function open3D(page) {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "Nhà Living", exact: true }).click().catch(() => {});
  await waitForResponsivePage(page, { timeoutMs: 150000 });
}

// ---- main run --------------------------------------------------------------------------------------

const browser = await launch();
try {
  const session = await openBothHomes(browser);
  const page = session.page;
  await step("open_living_3d", () => open3D(page), page);
  result.checks.baseline = await counters(page);

  // 1. Idle: the static scene must not keep rendering.
  result.checks.idle_frames_3s = await framesOver(page, 3000);
  save();

  // 2. Scroll zoom: wheel in, wheel out. Frames render during the zoom and stop afterwards.
  await step("scroll_zoom", async () => {
    const box = await page.locator(".stage__canvas canvas:visible").first().boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    const before = await framesNow(page);
    for (let i = 0; i < 5; i += 1) {
      await page.mouse.wheel(0, -160);
      await page.waitForTimeout(120);
    }
    for (let i = 0; i < 5; i += 1) {
      await page.mouse.wheel(0, 160);
      await page.waitForTimeout(120);
    }
    const during = (await framesNow(page)) - before;
    await page.waitForTimeout(1500);
    result.checks.scroll_zoom = { framesDuringZoom: during, framesAfterSettle: await framesOver(page, 3000), counters: await counters(page) };
  }, page);
  save();

  // 3. Pan: right-button drag moves the orbit target (OrbitControls pans with the right button).
  await step("pan", async () => {
    const box = await page.locator(".stage__canvas canvas:visible").first().boundingBox();
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    const before = await framesNow(page);
    await page.mouse.move(cx, cy);
    await page.mouse.down({ button: "right" });
    for (let i = 0; i < 30; i += 1) {
      await page.mouse.move(cx + i * 5, cy + i * 2);
      await page.waitForTimeout(16);
    }
    await page.mouse.up({ button: "right" });
    const during = (await framesNow(page)) - before;
    await page.waitForTimeout(1500);
    result.checks.pan = { framesDuringPan: during, framesAfterRelease: await framesOver(page, 3000) };
  }, page);
  save();

  // 4. Room switching through the inspection select. Each room is a separate camera target.
  await step("room_switching", async () => {
    await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
    const rooms = ["lh-living", "lh-kitchen", "lh-dining", "lh-guest", "lh-living"];
    const select = page.locator("label.inspect__room").first().locator("select");
    const rows = [];
    for (const roomId of rooms) {
      await select.selectOption(roomId);
      await waitForResponsivePage(page, { timeoutMs: 120000 });
      rows.push({ room: roomId, counters: await counters(page) });
    }
    result.checks.room_switching = rows;
  }, page);
  save();

  // 5. Floor switching.
  await step("floor_switching", async () => {
    const rows = [];
    for (const name of ["Tầng lầu", "Tầng trệt", "Toàn nhà"]) {
      await floorButton(page, name).click();
      await waitForResponsivePage(page, { timeoutMs: 120000 });
      rows.push({ floor: name, counters: await counters(page) });
    }
    result.checks.floor_switching = rows;
  }, page);
  save();

  // 6. Quality switching: presets return to the same visible scene; counters must not accumulate.
  await step("quality_switching", async () => {
    const select = page.locator("label", { hasText: "Chất lượng" }).locator("select");
    const rows = [];
    for (const level of ["low", "medium", "high", "auto", "low", "medium", "high", "auto"]) {
      await select.selectOption(level);
      await waitForResponsivePage(page, { timeoutMs: 120000 });
      rows.push({ quality: level, counters: await counters(page) });
    }
    result.checks.quality_switching = rows;
  }, page);
  save();

  // 7. Repeated 2D/3D switching, ten cycles. The 3D counters are read after each return.
  result.cycles.view = [];
  for (let cycle = 1; cycle <= VIEW_CYCLES; cycle += 1) {
    await step(`view_cycle_${cycle}`, async () => {
      await viewToggle(page).click();
      await page.waitForTimeout(800);
      await viewToggle(page).click();
      await waitForResponsivePage(page, { timeoutMs: 150000 });
      result.cycles.view.push({ cycle, counters: await counters(page) });
    }, page, `view-${cycle}`);
    save();
  }

  // 8. Repeated home switching, Living -> Legacy -> Living. Each switch rebuilds the 3D scene.
  result.cycles.home = [];
  for (let cycle = 1; cycle <= HOME_CYCLES; cycle += 1) {
    await step(`home_cycle_${cycle}`, async () => {
      await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).click();
      await waitForResponsivePage(page, { timeoutMs: 150000 });
      const legacy = await counters(page);
      await page.getByRole("button", { name: "Nhà Living", exact: true }).click();
      await waitForResponsivePage(page, { timeoutMs: 150000 });
      result.cycles.home.push({ cycle, legacy, living: await counters(page) });
    }, page, `home-${cycle}`);
    save();
  }

  // 9. Confirmed device-state change while the 3D view is open: the command goes through the normal API
  // path, the realtime stream delivers the confirmed state, and the scene must render again.
  await step("confirmed_change_while_3d", async () => {
    const before = await page.evaluate(async (id) => {
      const res = await fetch(`/api/v1/homes/home-living/devices/${id}`);
      return (await res.json()).capabilities.find((c) => c.kind === "on_off").value;
    }, LIGHT.id);
    const target = !before;
    const command = await page.evaluate(
      async ({ id, value }) => {
        const res = await fetch("/api/v1/homes/home-living/commands", {
          method: "POST",
          headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({ device_id: id, capability: "on_off", value }),
        });
        return { status: res.status, body: await res.json() };
      },
      { id: LIGHT.id, value: target },
    );
    const deadline = Date.now() + 20000;
    let confirmed = null;
    while (Date.now() < deadline) {
      confirmed = await page.evaluate(async (id) => {
        const res = await fetch(`/api/v1/homes/home-living/devices/${id}`);
        return (await res.json()).capabilities.find((c) => c.kind === "on_off").value;
      }, LIGHT.id);
      if (confirmed === target) break;
      await page.waitForTimeout(200);
    }
    const framesDuringChange = await framesOver(page, 1500);
    result.checks.confirmed_change_while_3d = {
      from: before,
      to: target,
      commandStatus: command.status,
      commandState: command.body.status,
      confirmedValue: confirmed,
      framesAfterConfirmation: framesDuringChange,
      idleAfter: await framesOver(page, 3000),
    };
    if (confirmed !== target) throw new Error(`light did not reach confirmed state ${target}; got ${confirmed}`);
  }, page);
  save();

  await session.context.close();

  // 10. GLB failure, then recovery in a fresh session (models aborted, then available again).
  await step("glb_failure_and_recovery", async () => {
    const failing = await openBothHomes(browser);
    const warnings = [];
    failing.page.on("console", (m) => {
      if (m.type() === "warning" && m.text().includes("living-assets")) warnings.push(m.text().slice(0, 160));
    });
    await failing.context.route("**/models/**", (route) => route.abort());
    await open3D(failing.page);
    result.checks.glb_failure = { livingAssetWarnings: warnings.length, sample: warnings.slice(0, 2), framesIdle: await framesOver(failing.page, 1500), counters: await counters(failing.page) };
    await failing.context.close();

    const recovered = await openBothHomes(browser);
    const recoveryWarnings = [];
    recovered.page.on("console", (m) => {
      if (m.type() === "warning" && m.text().includes("living-assets")) recoveryWarnings.push(m.text().slice(0, 160));
    });
    await open3D(recovered.page);
    result.checks.glb_recovery = { livingAssetWarnings: recoveryWarnings.length, counters: await counters(recovered.page) };
    await recovered.context.close();
  }, page, "glb");
  save();
} finally {
  await browser.close();
}

// Resource stability: after the first cycle, counters must stop growing across repeated cycles.
const stable = (rows, key) => {
  const values = rows.map((r) => r.counters?.[key]).filter((v) => typeof v === "number");
  if (values.length < 3) return { values, stable: null };
  const tail = values.slice(2);
  return { values, stable: Math.max(...tail) - Math.min(...tail) <= 0, firstAfterWarmup: tail[0], lastValue: tail.at(-1) };
};
result.stability = {
  viewProgramsAfterWarmup: stable(result.cycles.view, "programs"),
  viewGeometriesAfterWarmup: stable(result.cycles.view, "geometries"),
  viewTexturesAfterWarmup: stable(result.cycles.view, "textures"),
  homeProgramsLiving: stable(result.cycles.home.map((r) => ({ counters: r.living })), "programs"),
  homeGeometriesLiving: stable(result.cycles.home.map((r) => ({ counters: r.living })), "geometries"),
  homeTexturesLiving: stable(result.cycles.home.map((r) => ({ counters: r.living })), "textures"),
};
result.finishedAt = new Date().toISOString();
save();
console.log("DONE", result.failures.length, "failed steps,", result.errors.length, "page errors");
