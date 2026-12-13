// Phase 5E: marker display modes (all, smart, hidden) on both floors and in a room inspection.
// Counts POST requests the page sends while the display mode and the camera change; the count must be zero.
//   RUN_ID=k1 node qa/phase5e-marker-modes.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-markers`;
mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), steps: [], postsWhileChanging: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let changing = false;

async function shot(page, name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}
const displaySelect = (page) => page.locator("label.inspect__room", { hasText: "Điểm đánh dấu" }).locator("select");

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (changing && req.method() === "POST" && req.url().includes("/commands")) out.postsWhileChanging.push(req.url());
});

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.waitForTimeout(1500);
  out.steps.push({ state: "overview-smart-default", image: await shot(page, "1-overview-smart"), attentionNotice: (await page.getByRole("status").count()) > 0 });

  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  changing = true;
  await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(2000);
  await displaySelect(page).selectOption("all");
  await page.waitForTimeout(2000);
  out.steps.push({ state: "upper-all", image: await shot(page, "2-upper-all") });
  await displaySelect(page).selectOption("smart");
  await page.waitForTimeout(2000);
  out.steps.push({ state: "upper-smart", image: await shot(page, "3-upper-smart") });
  await displaySelect(page).selectOption("hidden");
  await page.waitForTimeout(2000);
  out.steps.push({ state: "upper-hidden", image: await shot(page, "4-upper-hidden") });
  changing = false;

  // Room inspection of the living room in smart mode: its confirmed markers are hidden so the devices stay unobstructed.
  changing = true;
  await displaySelect(page).selectOption("smart");
  const roomSelect = page.locator("label.inspect__room", { hasText: "Phòng" }).first().locator("select");
  const labels = await roomSelect.locator("option").allTextContents();
  await roomSelect.selectOption({ index: labels.findIndex((label) => label.includes("Phòng khách")) });
  await page.waitForTimeout(2500);
  changing = false;
  out.steps.push({ state: "living-inspection-smart", image: await shot(page, "5-living-inspection-smart") });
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
