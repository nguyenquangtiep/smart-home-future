// Phase 5E: fan render activity. On the upper floor (where the study fan is drawn), counts rendered frames over a fixed
// window in three conditions: fan on with normal motion, fan on with reduced motion, fan off. Also records any command.
//   RUN_ID=p1 node qa/phase5e-fan-render.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-fan`;
mkdirSync(OUT_DIR, { recursive: true });
const WINDOW_MS = 4000;
const API = "/api/v1/homes/home-living";
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), windowMs: WINDOW_MS, rows: [], postsDuringMeasure: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
let counting = false;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => { if (counting && req.method() === "POST" && req.url().includes("/commands")) out.postsDuringMeasure.push(req.url()); });
const frames = () => page.evaluate(() => window.__livingStats?.frames ?? null);
const setFan = (value) => page.evaluate(async ([path, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: "lh-fan-study", capability: "on_off", value: v }) })).status, [API, value]);
const confirmedFan = () => page.evaluate(async (path) => { const b = await (await fetch(`${path}/devices/lh-fan-study`)).json(); return b.capabilities.find((c) => c.kind === "on_off")?.value; }, API);
async function measure(label) {
  const a = await frames();
  await page.waitForTimeout(WINDOW_MS);
  const b = await frames();
  out.rows.push({ condition: label, frames: a === null || b === null ? null : b - a, windowMs: WINDOW_MS, confirmedOn: await confirmedFan() });
  save();
}

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(2500);
  counting = true;
  await setFan(true);
  await page.waitForTimeout(2000);
  await measure("fan-on-normal-motion");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForTimeout(1000);
  await measure("fan-on-reduced-motion");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await setFan(false);
  await page.waitForTimeout(2000);
  await measure("fan-off-normal-motion");
  counting = false;
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  counting = false;
  await context.close();
  await browser.close();
}
