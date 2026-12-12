// Phase 5B final renderer scenarios, one scenario per execution (SCENARIO env). Each execution opens one browser,
// runs one scenario, closes the browser and writes its own JSON. A blocked check records diagnostics and the
// scenario continues with the next independent check; nothing waits on an unbounded condition.
// Readiness uses waitForSceneReady (lib.mjs): canvas, completed rendered frame, required controls, and stable
// renderer counters. Frame rate under SwiftShader is recorded, not required.
//   RUN_ID=run2 SCENARIO=zoom-pan node qa/phase5b-final-scenario.mjs
// Scenarios: zoom-pan | rooms-floors | quality-low | quality-medium | quality-high | quality-auto | views | homes | change | glb
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID ?? "run2";
const SCENARIO = process.env.SCENARIO ?? "zoom-pan";
const OUT_DIR = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const PREFIX = `phase5b-final-${RUN_ID}-${SCENARIO}`;
const LIGHT = "lh-light-living-ceiling";
const READY_TIMEOUT = Number(process.env.READY_TIMEOUT_MS ?? 150000);
const CYCLES = Number(process.env.CYCLES ?? 10);
const VIEWPORT = { width: 1440, height: 900 };
const STACK_SELECTOR = ".device-card";

mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), checks: {}, blocked: [], pageErrors: [] };
const save = () => writeFileSync(`${OUT_DIR}/${PREFIX}.json`, JSON.stringify(out, null, 2), "utf-8");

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
  session.page.on("pageerror", (e) => out.pageErrors.push(`pageerror: ${e.message.slice(0, 200)}`));
  return session;
}

const counters = (page) =>
  page.evaluate(() => {
    const s = window.__livingStats;
    if (s === undefined) return null;
    return { frames: s.frames, drawCalls: s.drawCalls, triangles: s.triangles, textures: s.textures, geometries: s.geometries, programs: s.programs, activeLights: s.activeLights, shadowPasses: s.shadowPasses };
  });
const framesNow = async (page) => (await counters(page))?.frames ?? -1;
async function framesOver(page, ms) {
  const a = await framesNow(page);
  await page.waitForTimeout(ms);
  return (await framesNow(page)) - a;
}
const viewToggle = (page) => page.locator(".stage button").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ }).first();
const ready = (page, selector = null) => waitForSceneReady(page, { timeoutMs: READY_TIMEOUT, requiredSelector: selector });

/** Runs one independent check. On failure: diagnostics, record as blocked, and return undefined. */
async function check(page, name, fn) {
  const started = Date.now();
  try {
    out.checks[name] = await fn();
    out.checks[name] = { ...out.checks[name], durationMs: Date.now() - started };
  } catch (error) {
    out.blocked.push({ check: name, error: error.message.slice(0, 500) });
    await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-${name}`).catch(() => {});
  }
  save();
}

async function open3D(page) {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "Nhà Living", exact: true }).click().catch(() => {});
  return ready(page);
}

const browser = await launch();
try {
  if (SCENARIO === "glb") {
    // GLB failure: every model request is aborted. Expect the procedural fallback to render and warnings to be
    // reported. Recovery: a fresh session with models available must render without the fallback warning.
    const failing = await openBothHomes(browser);
    await failing.context.addInitScript(() => window.localStorage.setItem("smarthome.twin.house", "living"));
    const warnings = [];
    failing.page.on("console", (m) => {
      if (m.type() === "warning" && m.text().includes("living-assets")) warnings.push(m.text().slice(0, 160));
    });
    await failing.context.route("**/models/**", (route) => route.abort());
    await check(failing.page, "glb_failure_fallback_renders", async () => {
      const r = await open3D(failing.page);
      return { ready: r, livingAssetWarnings: warnings.length, sample: warnings.slice(0, 2), counters: await counters(failing.page), idleFramesAfter3s: await framesOver(failing.page, 3000) };
    });
    await failing.context.close();

    const recovered = await openBothHomes(browser);
    await recovered.context.addInitScript(() => window.localStorage.setItem("smarthome.twin.house", "living"));
    const recoveryWarnings = [];
    recovered.page.on("console", (m) => {
      if (m.type() === "warning" && m.text().includes("living-assets")) recoveryWarnings.push(m.text().slice(0, 160));
    });
    await check(recovered.page, "glb_recovery", async () => {
      const r = await open3D(recovered.page);
      return { ready: r, livingAssetWarnings: recoveryWarnings.length, counters: await counters(recovered.page) };
    });
    await recovered.context.close();
  } else {
    const session = await openBothHomes(browser);
    const page = session.page;
    const ok = await check(page, "open_living_3d", async () => ({ ready: await open3D(page), counters: await counters(page) }));

    if (ok !== undefined || out.checks.open_living_3d) {
      if (SCENARIO === "zoom-pan") {
        await check(page, "idle_before_interaction", async () => ({ framesIn3s: await framesOver(page, 3000) }));
        await check(page, "scroll_zoom", async () => {
          const box = await page.locator(".stage__canvas canvas:visible").first().boundingBox();
          await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
          const before = await framesNow(page);
          for (let i = 0; i < 5; i += 1) {
            await page.mouse.wheel(0, -160);
            await page.waitForTimeout(150);
          }
          for (let i = 0; i < 5; i += 1) {
            await page.mouse.wheel(0, 160);
            await page.waitForTimeout(150);
          }
          const framesDuringZoom = (await framesNow(page)) - before;
          await ready(page);
          return { framesDuringZoom, framesIn3sAfterSettle: await framesOver(page, 3000), counters: await counters(page) };
        });
        await check(page, "pan_right_drag", async () => {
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
          const framesDuringPan = (await framesNow(page)) - before;
          await ready(page);
          return { framesDuringPan, framesIn3sAfterRelease: await framesOver(page, 3000) };
        });
      }

      if (SCENARIO === "rooms-floors") {
        await check(page, "room_switching", async () => {
          await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
          const select = page.locator("label.inspect__room").first().locator("select");
          const rows = [];
          for (const roomId of ["lh-living", "lh-kitchen", "lh-dining", "lh-guest", "lh-living"]) {
            await select.selectOption(roomId);
            await ready(page);
            rows.push({ room: roomId, counters: await counters(page) });
          }
          return rows;
        });
        await check(page, "floor_switching", async () => {
          const rows = [];
          for (const name of ["Tầng lầu", "Tầng trệt", "Toàn nhà"]) {
            await page.getByRole("button", { name, exact: true }).click();
            await ready(page);
            rows.push({ floor: name, counters: await counters(page) });
          }
          return rows;
        });
      }

      if (SCENARIO.startsWith("quality-")) {
        const level = SCENARIO.slice("quality-".length);
        await check(page, `quality_${level}`, async () => {
          const summary = page.locator("summary", { hasText: "Kiểm tra chi tiết" });
          const details = page.locator("details", { has: summary });
          if ((await details.getAttribute("open")) === null) await summary.click();
          const select = page.locator("label", { hasText: "Chất lượng" }).locator("select");
          await select.selectOption(level);
          const r = await ready(page);
          return { quality: level, ready: r, counters: await counters(page), idleFramesIn3s: await framesOver(page, 3000) };
        });
        await check(page, "confirmed_state_at_this_quality", async () => {
          return await changeLight(page);
        });
      }

      if (SCENARIO === "views") {
        out.cycles = [];
        for (let cycle = 1; cycle <= CYCLES; cycle += 1) {
          await check(page, `view_cycle_${cycle}`, async () => {
            await viewToggle(page).click();
            await page.waitForTimeout(800);
            await viewToggle(page).click();
            await ready(page);
            return { counters: await counters(page) };
          });
        }
      }

      if (SCENARIO === "homes") {
        for (let cycle = 1; cycle <= CYCLES; cycle += 1) {
          await check(page, `home_cycle_${cycle}`, async () => {
            await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).click();
            await ready(page, null);
            const legacy = await counters(page);
            await page.getByRole("button", { name: "Nhà Living", exact: true }).click();
            await ready(page);
            return { legacy, living: await counters(page) };
          });
        }
      }

      if (SCENARIO === "change") {
        await check(page, "confirmed_change_while_3d", async () => changeLight(page));
      }
    }
    await session.context.close();
  }
} finally {
  await browser.close();
}
out.finishedAt = new Date().toISOString();
save();
console.log("DONE", SCENARIO, "blocked:", out.blocked.length, "page errors:", out.pageErrors.length);

/** Sends one on/off command through the real command API from the page, then waits for the confirmed value. */
async function changeLight(page) {
  const read = () =>
    page.evaluate(async (id) => {
      const res = await fetch(`/api/v1/homes/home-living/devices/${id}`);
      return (await res.json()).capabilities.find((c) => c.kind === "on_off").value;
    }, LIGHT);
  const before = await read();
  const target = !before;
  const command = await page.evaluate(
    async ({ id, value }) => {
      const res = await fetch("/api/v1/homes/home-living/commands", {
        method: "POST",
        headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ device_id: id, capability: "on_off", value }),
      });
      return { status: res.status, state: (await res.json()).status };
    },
    { id: LIGHT, value: target },
  );
  const deadline = Date.now() + 20000;
  let confirmed = before;
  while (Date.now() < deadline && confirmed !== target) {
    await page.waitForTimeout(250);
    confirmed = await read();
  }
  if (confirmed !== target) throw new Error(`light did not reach confirmed state ${target} (still ${confirmed})`);
  return { from: before, to: target, commandHttp: command.status, commandState: command.state, confirmed, framesIn2s: await framesOver(page, 2000), idleFramesIn3s: await framesOver(page, 3000) };
}
