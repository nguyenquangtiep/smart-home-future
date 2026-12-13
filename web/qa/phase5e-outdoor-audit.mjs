// Phase 5E: full-size floor and overview frames for the outdoor spaces (garden and balcony). Recaptured after the floor
// choice fix, because the earlier audit floor frames (r1-audit-ground-floor, r1-audit-upper-floor) were taken while the
// camera was still inside a room and are kept as invalid evidence. Read-only: a POST counter checks that no command is sent.
//   RUN_ID=o1 node qa/phase5e-outdoor-audit.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-outdoor`;
mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), frames: [], postsDuringCapture: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let counting = true;

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => { if (counting && req.method() === "POST" && req.url().includes("/commands")) out.postsDuringCapture.push(req.url()); });
async function frame(name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  out.frames.push(name);
  save();
}

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.getByRole("button", { name: "Trưa", exact: true }).click({ timeout: 60000 });
  await page.waitForTimeout(2500);
  await page.getByRole("button", { name: "Tầng trệt", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(3000);
  await frame("ground-floor-garden");
  await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(3000);
  await frame("upper-floor-balcony");
  await page.getByRole("button", { name: "Toàn nhà", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(3000);
  await frame("overview");
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  counting = false;
  save();
  await context.close();
  await browser.close();
}
