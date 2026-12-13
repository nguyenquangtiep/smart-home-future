// Phase 5E browser check: device marker height on the upper floor.
// The contract stores marker heights relative to the floor. The scene must add the floor elevation of the marker's room
// (canonical floor metadata in houseModel.ts), so a marker on the upper floor sits at the same height as its device.
// Screenshots are taken from the same camera path before and after the fix, so the two runs can be compared pixel by pixel.
//   RUN_ID=m1 SCENARIO=upper node qa/phase5e-markers.mjs
// Scenarios: upper (upper-floor overview), study (study room, eye level, marker and fan together).
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const SCENARIO = process.env.SCENARIO;
if (!RUN_ID || !SCENARIO) throw new Error("RUN_ID and SCENARIO are required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-${SCENARIO}`;
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), steps: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

async function shot(page, name) {
  // The 3D canvas itself, so the whole scene is in frame (the viewport cuts the canvas at 900 px).
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}

async function openLiving(page) {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));

try {
  await openLiving(page);
  if (SCENARIO === "upper") {
    await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
    await page.waitForTimeout(2500);
    out.steps.push({ state: "upper-overview", image: await shot(page, "1-upper-overview") });
  }
  if (SCENARIO === "study") {
    await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
    const select = page.locator("details.inspect select").first();
    const labels = await select.locator("option").allTextContents();
    const index = labels.findIndex((label) => label.includes("Phòng làm việc"));
    if (index < 0) throw new Error("room option not found: Phòng làm việc");
    await select.selectOption({ index });
    await page.waitForTimeout(2500);
    out.steps.push({ state: "study-room", image: await shot(page, "1-study-room") });
  }
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  await context.close();
  await browser.close();
}
