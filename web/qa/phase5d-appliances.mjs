// Phase 5D browser checks for the television, ceiling fan and air conditioner in the Living Home.
// State changes go through the real command endpoint (the same path as the device drawer). Screenshots show the drawn
// state; the renderer frame counter (window.__livingStats, ?stats=1) shows whether the fan spins and whether rendering
// returns to idle. One scenario per execution (SCENARIO env), run sequentially.
//   RUN_ID=ap1 SCENARIO=states node qa/phase5d-appliances.mjs
// Scenarios: states | fan | reduced | master | resources
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const SCENARIO = process.env.SCENARIO;
if (!RUN_ID || !SCENARIO) throw new Error("RUN_ID and SCENARIO are required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5d-${RUN_ID}-${SCENARIO}`;
const API = "/api/v1/homes/home-living";
const TV = "lh-tv-living";
const AC = "lh-ac-living";
const FAN = "lh-fan-study";
const AC_MASTER = "lh-ac-master";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), steps: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const readDevice = (page, id) => page.evaluate(async ([path, deviceId]) => (await (await fetch(`${path}/devices/${deviceId}`)).json()), [API, id]);
const capabilityOf = (device, kind) => device.capabilities.find((c) => c.kind === kind);
const sendCommand = (page, deviceId, capability, value) =>
  page.evaluate(
    async ([path, id, cap, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status,
    [API, deviceId, capability, value],
  );
async function waitForConfirmed(page, deviceId, kind, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const cap = capabilityOf(await readDevice(page, deviceId), kind);
    if (cap && cap.value === value && cap.status === "confirmed") return true;
    await page.waitForTimeout(250);
  }
  return false;
}
const frames = (page) => page.evaluate(() => window.__livingStats?.frames ?? null);
const renderCounts = (page) => page.evaluate(() => { const s = window.__livingStats ?? {}; return { frames: s.frames ?? null, drawCalls: s.drawCalls ?? null, triangles: s.triangles ?? null, geometries: s.geometries ?? null, textures: s.textures ?? null, programs: s.programs ?? null, activeLights: s.activeLights ?? null, shadowPasses: s.shadowPasses ?? null }; });
async function sampleFrames(page, windowMs) {
  const first = await frames(page);
  await page.waitForTimeout(windowMs);
  const last = await frames(page);
  return { first, last, delta: first === null || last === null ? null : last - first, windowMs };
}
async function openLivingRoom(page, roomLabel, presetLabel = null) {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  const select = page.locator("details.inspect select").first();
  const labels = await select.locator("option").allTextContents();
  const index = labels.findIndex((label) => label.includes(roomLabel));
  if (index < 0) throw new Error(`room option not found: ${roomLabel}`);
  await select.selectOption({ index });
  if (presetLabel !== null) await page.getByRole("button", { name: presetLabel, exact: true }).click({ timeout: 60000 });
  await page.waitForTimeout(1500);
  return { labels };
}
async function shot(page, name) {
  await page.screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), fullPage: false, timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));

try {
  if (SCENARIO === "states") {
    // Living room: television and air conditioner states.
    await openLivingRoom(page, "Phòng khách", "Tường tivi và điều hòa");
    await sendCommand(page, TV, "on_off", false);
    await sendCommand(page, AC, "on_off", false);
    await waitForConfirmed(page, TV, "on_off", false);
    await waitForConfirmed(page, AC, "on_off", false);
    await page.waitForTimeout(2000);
    out.steps.push({ state: "tv-off ac-off", image: await shot(page, "1-living-tv-off-ac-off"), idle: await sampleFrames(page, 2500) });

    await sendCommand(page, TV, "on_off", true);
    await waitForConfirmed(page, TV, "on_off", true);
    await page.waitForTimeout(2500);
    out.steps.push({ state: "tv-on ac-off", image: await shot(page, "2-living-tv-on"), tvConfirmed: capabilityOf(await readDevice(page, TV), "on_off").value });

    await sendCommand(page, AC, "hvac_mode", "cool");
    await sendCommand(page, AC, "on_off", true);
    await waitForConfirmed(page, AC, "on_off", true);
    await page.waitForTimeout(2500);
    out.steps.push({ state: "tv-on ac-on cool", image: await shot(page, "3-living-ac-cool"), acMode: capabilityOf(await readDevice(page, AC), "hvac_mode").value });

    await sendCommand(page, AC, "hvac_mode", "dry");
    await waitForConfirmed(page, AC, "hvac_mode", "dry");
    await page.waitForTimeout(2000);
    out.steps.push({ state: "ac-on dry", image: await shot(page, "4-living-ac-dry"), acMode: capabilityOf(await readDevice(page, AC), "hvac_mode").value });

    // Restore the simulated start values for the other scenarios.
    await sendCommand(page, TV, "on_off", false);
    await sendCommand(page, AC, "on_off", false);
    await sendCommand(page, AC, "hvac_mode", "cool");
  }

  if (SCENARIO === "fan") {
    // Study (upper floor): ceiling fan. Idle with the fan off, spinning on, idle again after off.
    await openLivingRoom(page, "Phòng làm việc");
    // The fan hangs under the upper-floor ceiling: show the upper floor and look down from above to see the blades.
    await page.getByRole("button", { name: "Tầng lầu", exact: true }).click();
    await page.getByRole("button", { name: "Từ trên", exact: true }).click();
    await page.waitForTimeout(2000);
    await sendCommand(page, FAN, "on_off", false);
    await waitForConfirmed(page, FAN, "on_off", false);
    await page.waitForTimeout(2000);
    out.steps.push({ state: "fan-off", image: await shot(page, "1-study-fan-off"), idleBefore: await sampleFrames(page, 3000) });

    await sendCommand(page, FAN, "on_off", true);
    await waitForConfirmed(page, FAN, "on_off", true);
    await page.waitForTimeout(1000);
    const spinning = await sampleFrames(page, 3000);
    out.steps.push({ state: "fan-on", spinningFrames: spinning, imageA: await shot(page, "2-study-fan-on-a") });
    await page.waitForTimeout(700);
    out.steps.push({ state: "fan-on", imageB: await shot(page, "3-study-fan-on-b") });

    await sendCommand(page, FAN, "on_off", false);
    await waitForConfirmed(page, FAN, "on_off", false);
    await page.waitForTimeout(2000);
    out.steps.push({ state: "fan-off-again", image: await shot(page, "4-study-fan-off-again"), idleAfter: await sampleFrames(page, 3000) });
  }

  if (SCENARIO === "reduced") {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openLivingRoom(page, "Phòng làm việc");
    await page.getByRole("button", { name: "Tầng lầu", exact: true }).click();
    await page.getByRole("button", { name: "Từ trên", exact: true }).click();
    await page.waitForTimeout(2000);
    await sendCommand(page, FAN, "on_off", true);
    await waitForConfirmed(page, FAN, "on_off", true);
    await page.waitForTimeout(1500);
    out.steps.push({ reducedMotionActive: await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), state: "fan-on reduced", image: await shot(page, "1-study-fan-on-reduced-a"), idle: await sampleFrames(page, 3000) });
    await page.waitForTimeout(700);
    out.steps.push({ state: "fan-on reduced", image: await shot(page, "2-study-fan-on-reduced-b") });
    await sendCommand(page, FAN, "on_off", false);
    await waitForConfirmed(page, FAN, "on_off", false);
  }
  if (SCENARIO === "master") {
    // Master bedroom (upper floor): the air conditioner has no drawn body in the approved furniture, so the scene draws one.
    // Eye level inside the room: the unit's status strip faces into the room, so a top view cannot show its colour.
    await openLivingRoom(page, "Phòng ngủ chính");
    await page.waitForTimeout(2000);
    await sendCommand(page, AC_MASTER, "on_off", false);
    await waitForConfirmed(page, AC_MASTER, "on_off", false);
    await page.waitForTimeout(2000);
    out.steps.push({ state: "master-ac-off", image: await shot(page, "1-master-ac-off") });
    await sendCommand(page, AC_MASTER, "hvac_mode", "auto");
    await sendCommand(page, AC_MASTER, "on_off", true);
    await waitForConfirmed(page, AC_MASTER, "on_off", true);
    await page.waitForTimeout(2500);
    out.steps.push({ state: "master-ac-on-auto", image: await shot(page, "2-master-ac-on-auto"), acMode: capabilityOf(await readDevice(page, AC_MASTER), "hvac_mode").value });
    await sendCommand(page, AC_MASTER, "on_off", false);
    await waitForConfirmed(page, AC_MASTER, "on_off", false);
  }

  if (SCENARIO === "resources") {
    // Repeated TV and air-conditioner toggles: the renderer counts must stay flat (no shader or geometry growth).
    await openLivingRoom(page, "Phòng khách", "Tường tivi và điều hòa");
    const cycles = [];
    cycles.push({ cycle: 0, counts: await renderCounts(page) });
    for (let cycle = 1; cycle <= 5; cycle += 1) {
      await sendCommand(page, TV, "on_off", cycle % 2 === 1);
      await waitForConfirmed(page, TV, "on_off", cycle % 2 === 1);
      await sendCommand(page, AC, "on_off", cycle % 2 === 1);
      await waitForConfirmed(page, AC, "on_off", cycle % 2 === 1);
      await page.waitForTimeout(3000);
      cycles.push({ cycle, tvOn: cycle % 2 === 1, counts: await renderCounts(page) });
    }
    await sendCommand(page, TV, "on_off", false);
    await sendCommand(page, AC, "on_off", false);
    out.steps.push({ cycles });
  }

} catch (error) {
  out.blocked = String(error.message ?? error).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-blocked`).catch(() => {});
} finally {
  save();
  console.log(`DONE ${SCENARIO} blocked=${out.blocked ? "yes" : "no"} pageErrors=${out.pageErrors.length} steps=${out.steps.length}`);
  await context.close();
  await browser.close();
}
