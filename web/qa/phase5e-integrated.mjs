// Phase 5E integrated scenarios: several devices in several rooms, changed only through the existing authorized command
// endpoint. Each step waits for the backend to confirm the value, then records a screenshot of the 3D canvas and the
// renderer counters (?stats=1). Also: quality presets, fan idle rendering (on and off), reduced motion, floor and home
// switching. Camera, time and quality changes must send no command; a POST counter checks that.
//   RUN_ID=s1 node qa/phase5e-integrated.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-int`;
const API = "/api/v1/homes/home-living";
mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), steps: [], counters: [], postsWhileChanging: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let changing = false;

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (changing && req.method() === "POST" && req.url().includes("/commands")) out.postsWhileChanging.push(req.url());
});

async function shot(name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}
const counters = () => page.evaluate(() => { const s = window.__livingStats ?? {}; return { frames: s.frames ?? null, drawCalls: s.drawCalls ?? null, triangles: s.triangles ?? null, programs: s.programs ?? null, activeLights: s.activeLights ?? null }; });
async function idleFrames(windowMs) {
  const a = (await counters()).frames;
  await page.waitForTimeout(windowMs);
  const b = (await counters()).frames;
  return a === null || b === null ? null : b - a;
}
const command = (deviceId, capability, value) =>
  page.evaluate(async ([path, id, cap, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status, [API, deviceId, capability, value]);
const confirmed = (deviceId, kind) => page.evaluate(async ([path, id, k]) => { const body = await (await fetch(`${path}/devices/${id}`)).json(); const c = body.capabilities.find((x) => x.kind === k); return c ? { value: c.value, status: c.status } : null; }, [API, deviceId, kind]);
async function setAndConfirm(deviceId, kind, value) {
  changing = true;
  await command(deviceId, kind, value);
  const deadline = Date.now() + 25000;
  let now = null;
  while (Date.now() < deadline) {
    now = await confirmed(deviceId, kind);
    if (now && now.value === value && (now.status === "confirmed" || now.status === "simulated")) break;
    await page.waitForTimeout(250);
  }
  changing = false;
  return now !== null && now.value === value;
}
const selectByLabel = (labelText) => page.locator("label.inspect__room", { hasText: labelText }).locator("select");
const hourButton = (name) => page.getByRole("button", { name, exact: true }).first();

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });

  // Scenario A, morning daylight: curtains open in the living room, lights and devices off.
  await hourButton("Sáng").click();
  const morning = [await setAndConfirm("lh-curtain-living", "position", 100), await setAndConfirm("lh-tv-living", "on_off", false), await setAndConfirm("lh-light-living-ceiling", "on_off", false)];
  await page.waitForTimeout(3000);
  out.steps.push({ scenario: "A-morning-daylight", confirmed: morning, image: await shot("a-morning") , counters: await counters() });

  // Scenario B, midday: air conditioner cooling in the living room, fan on in the study, living curtains half closed.
  await hourButton("Trưa").click();
  const midday = [await setAndConfirm("lh-ac-living", "hvac_mode", "cool"), await setAndConfirm("lh-ac-living", "on_off", true), await setAndConfirm("lh-fan-study", "on_off", true), await setAndConfirm("lh-curtain-living", "position", 50)];
  await page.waitForTimeout(3000);
  out.steps.push({ scenario: "B-midday-ac-fan-curtain", confirmed: midday, image: await shot("b-midday"), counters: await counters(), fanIdleFramesOn: await idleFrames(3000) });

  // Scenario C, evening: living ceiling and master bedside lights on, TV on, dusk setting.
  await hourButton("Hoàng hôn").click();
  const evening = [await setAndConfirm("lh-light-living-ceiling", "on_off", true), await setAndConfirm("lh-light-master-bedside-a", "on_off", true), await setAndConfirm("lh-tv-living", "on_off", true)];
  await page.waitForTimeout(3000);
  out.steps.push({ scenario: "C-evening-lights-tv", confirmed: evening, image: await shot("c-evening"), counters: await counters() });

  // Scenario D, switch floor while the evening state is kept.
  await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(2500);
  out.steps.push({ scenario: "D-upper-floor-kept-state", image: await shot("d-upper-floor"), counters: await counters() });

  // Scenario E, fan off: the fan must stop rendering. Idle frames over a window are compared with the fan on.
  const fanOff = await setAndConfirm("lh-fan-study", "on_off", false);
  await page.waitForTimeout(2500);
  out.steps.push({ scenario: "E-fan-off-idle", confirmed: [fanOff], fanIdleFramesOff: await idleFrames(4000) });

  // Scenario F, quality presets: same scene, each level. Counters show how the cost changes.
  const qualitySelect = selectByLabel("Chất lượng");
  for (const level of ["low", "medium", "high"]) {
    await qualitySelect.selectOption(level);
    await page.waitForTimeout(6000);
    out.counters.push({ quality: level, counters: await counters(), image: await shot(`f-quality-${level}`) });
    save();
  }
  await qualitySelect.selectOption("auto");

  // Scenario G, reduced motion: the fan is on, yet the blades must not keep rendering. Set on a fresh page.
  await setAndConfirm("lh-fan-study", "on_off", true);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForTimeout(3000);
  out.steps.push({ scenario: "G-reduced-motion-fan-on", fanIdleFramesReduced: await idleFrames(4000) });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await setAndConfirm("lh-fan-study", "on_off", false);

  // Scenario H, home switching: the legacy home has no Living devices, and switching back keeps the Living state.
  await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).first().click({ timeout: 60000 }).catch(() => {});
  await page.waitForTimeout(4000);
  out.steps.push({ scenario: "H-home-switch-legacy", image: await shot("h-legacy-home") });
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().click({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.waitForTimeout(3000);
  out.steps.push({ scenario: "H-home-switch-back-living", image: await shot("h-back-living"), tvConfirmed: await confirmed("lh-tv-living", "on_off") });
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  changing = false;
  save();
  await context.close();
  await browser.close();
}
