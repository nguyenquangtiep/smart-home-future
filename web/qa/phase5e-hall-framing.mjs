// Phase 5E P5E-6: hall and staircase inspection framing. Captures the narrow rooms that have an open side (upper hall,
// ground WC) and the upper and ground floor views, at midday. Before-images are the committed r1 audit frames
// (taken before the open-side rule). Nothing here sends a device command; a POST counter checks that.
//   RUN_ID=h1 node qa/phase5e-hall-framing.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-hall`;
mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), rooms: [], postsDuringCapture: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let counting = true;

async function shot(page, name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => { if (counting && req.method() === "POST" && req.url().includes("/commands")) out.postsDuringCapture.push(req.url()); });

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  await page.getByRole("button", { name: "Trưa", exact: true }).click({ timeout: 60000 });
  await page.waitForTimeout(3000);
  const roomSelect = page.locator("label.inspect__room", { hasText: "Phòng" }).first().locator("select");
  for (const [label, key] of [["Phòng ngủ thứ hai", "bedroom2"], ["Hành lang", "hall"], ["WC tầng trệt", "wc-ground"]]) {
    if (label === "Phòng ngủ thứ hai") continue;
    const labels = await roomSelect.locator("option").allTextContents();
    await roomSelect.selectOption({ index: labels.findIndex((l) => l.trim() === label) });
    await page.waitForTimeout(2500);
    out.rooms.push({ room: label, image: await shot(page, `${key}-after`) });
    save();
  }
  await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(2500);
  out.rooms.push({ room: "Tầng lầu", image: await shot(page, "upper-floor-after") });
  save();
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
